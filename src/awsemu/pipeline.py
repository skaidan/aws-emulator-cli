"""What the proxy does with one request: steps that can answer it, then observers.

Steps run in order and stop at the first one that sets an answer (``ex.status``);
observers then all run, before the answer goes out. To add a feature, write a
``fn(server, ex)`` and append it to ``ProxyServer.steps`` or ``.observers``.
"""

from __future__ import annotations

import http.client
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from . import awscalls, faults

if TYPE_CHECKING:
    from .proxy import ProxyServer


@dataclass
class Exchange:
    """One request and, as the steps fill it in, its answer."""

    method: str
    path: str
    headers: list[tuple[str, str]]
    body: bytes
    started: float
    ident: awscalls.Identified = field(default_factory=awscalls.Identified)
    decision: faults.Decision | None = None
    status: int | None = None  # the answer; 0 for a reset
    resp_headers: list[tuple[str, str]] = field(default_factory=list)
    resp_body: bytes = b""
    reset: bool = False
    error: str | None = None
    request_id: str | None = None
    upstream: bool = False  # answered by the emulator (what the shadow looks at)
    call: dict[str, Any] | None = None  # the log entry, once recorded

    @property
    def done(self) -> bool:
        return self.status is not None

    @property
    def lower(self) -> dict[str, str]:
        return {k.lower(): v for k, v in self.headers}

    @property
    def label(self) -> str | None:
        return self.decision.label if self.decision else None


def _answer(ex: Exchange, code: str, status: int, message: str) -> None:
    ex.status, headers, ex.resp_body = faults.error_response(
        code, status, ex.ident.protocol, message, ex.lower.get("content-type", "")
    )
    ex.resp_headers = list(headers.items())
    ex.error, ex.request_id = code, headers.get("x-amzn-RequestId")


# -- steps


def identify(server: ProxyServer, ex: Exchange) -> None:
    try:
        ex.ident = awscalls.identify(ex.method, ex.path, ex.lower, ex.body)
    except Exception:  # never break a call because we can't name it
        ex.ident = awscalls.Identified()


def add_latency(server: ProxyServer, ex: Exchange) -> None:
    """Add latency to every call if the proxy was started with --latency."""
    if server.latency_ms:
        time.sleep(server.latency_ms / 1000)


def inject_faults(server: ProxyServer, ex: Exchange) -> None:
    ex.decision = decision = server.faults.decide(ex.ident.service, ex.ident.operation, ex.ident.resource)
    if decision.latency_ms:
        time.sleep(decision.latency_ms / 1000)
    rule = decision.error
    if rule and rule.reset:
        ex.status, ex.reset, ex.error = 0, True, "ConnectionReset"
    elif rule:
        code, status = faults.code_and_status(rule, ex.ident.service, ex.ident.protocol)
        _answer(ex, code, status, f"Injected by awsemu proxy ({rule.spec})")


def forward(server: ProxyServer, ex: Exchange) -> None:
    try:
        ex.status, ex.resp_headers, ex.resp_body = server.forward(ex.method, ex.path, ex.headers, ex.body)
    except (OSError, http.client.HTTPException) as exc:
        ex.status = None
        _answer(
            ex,
            "EmulatorUnreachable",
            502,
            f"awsemu proxy: the emulator on port {server.emulator_port} didn't answer ({exc})",
        )
        ex.request_id = None
        return
    lower = {k.lower(): v for k, v in ex.resp_headers}
    ex.error = awscalls.error_code(ex.status, lower, ex.resp_body)
    ex.request_id = awscalls.request_id(lower)
    ex.upstream = True


# -- observers


def record(server: ProxyServer, ex: Exchange) -> None:
    ex.call = server.record(
        ex.ident,
        ex.method,
        ex.path,
        ex.headers,
        ex.status,  # type: ignore[arg-type]  # set by the earlier steps
        ex.error,
        ex.started,
        ex.request_id,
        ex.label,
        len(ex.body),
        len(ex.resp_body),
        (ex.body, ex.resp_headers, ex.resp_body),
    )


def shadow(server: ProxyServer, ex: Exchange) -> None:
    """Only what the emulator answered: injected errors and resets never reach it."""
    if server.shadow is not None and ex.upstream:
        lower = {k.lower(): v for k, v in ex.resp_headers}
        server.shadow.offer(
            ex.call,  # type: ignore[arg-type]  # set by the record observer, which runs first
            ex.method,
            ex.path,
            ex.headers,
            ex.body,
            (ex.status, lower, ex.resp_body),  # type: ignore[arg-type]  # the emulator answered, so status is set
        )


def run(server: ProxyServer, ex: Exchange) -> None:
    for step in server.steps:
        step(server, ex)
        if ex.done:
            break
    for observe in server.observers:
        observe(server, ex)
