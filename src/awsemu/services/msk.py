"""AWS MSK (Kafka) and MSK Connect (v0.16, placeholder).

The emulator's control-plane score is modest (MSK 80.3%, MSK Connect 100%), so
only clusters and connectors are listed here. The roadmap asks to first find out
whether brokers really run (bootstrap brokers you can connect to) before adding
``awsemu kafka produce/consume``.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names

if TYPE_CHECKING:
    from ..seeding import Report


def _clusters(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_clusters", "ClusterInfoList")


def _connectors(c: Any) -> list[dict[str, Any]]:
    try:
        return pages(c, "list_connectors", "connectors")
    except Exception:
        # MSK Connect may not exist in this emulator build.
        return []


def names(c: Any) -> list[str]:
    """MSK clusters and MSK Connect connectors."""
    pairs: list[tuple[str, str]] = [
        (cl.get("ClusterName", ""), str(cl.get("ClusterArn", cl.get("ClusterName", ""))))
        for cl in _clusters(c)
    ]
    pairs += [
        (co.get("ConnectorName", ""), str(co.get("ConnectorArn", co.get("ConnectorName", ""))))
        for co in _connectors(c)
    ]
    return unique_names(pairs)


def details(port: int, name: str) -> Any:
    """The cluster or connector by name/ARN."""
    c = clients.client("kafka", port)
    for cl in _clusters(c):
        if cl.get("ClusterName") == name or cl.get("ClusterArn") == name:
            try:
                return c.describe_cluster(ClusterArn=cl["ClusterArn"])["ClusterInfo"]
            except Exception:
                return cl
    try:
        for co in _connectors(c):
            if co.get("ConnectorName") == name or co.get("ConnectorArn") == name:
                return c.describe_connector(ConnectorArn=co["ConnectorArn"])
    except Exception:
        pass
    raise RuntimeErrorWithHint(f"no MSK cluster or connector '{name}'", "List them with 'awsemu msk ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:kafka:REGION:ACCOUNT:cluster/NAME/UUID``."""
    if a.kind == "cluster" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no MSK cluster in {full}", "Use arn:aws:kafka:REGION:ACCOUNT:cluster/NAME/UUID.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """MSK clusters by name: created once, never changed or deleted."""
    c = clients.client("kafka", port)
    for entry in seed.section("msk_clusters"):
        name = entry["name"]
        try:
            existing = next((cl for cl in _clusters(c) if cl.get("ClusterName") == name), None)
            if existing:
                report.add("msk cluster", name, "unchanged")
                continue
            args: dict[str, Any] = {"ClusterName": name}
            if entry.get("kafka_version"):
                args["KafkaVersion"] = entry["kafka_version"]
            if entry.get("number_of_broker_nodes"):
                args["NumberOfBrokerNodes"] = entry["number_of_broker_nodes"]
            c.create_cluster(**args)
            report.add("msk cluster", name, "created")
        except Exception as exc:
            report.add("msk cluster", name, "failed", clients.describe_error(exc))


def _entries(c: Any, notes: list[str]) -> list[dict[str, Any]]:
    """``msk_clusters`` from the emulator."""
    out: list[dict[str, Any]] = []
    for cl in _clusters(c):
        entry: dict[str, Any] = {"name": cl.get("ClusterName", "")}
        if cl.get("KafkaVersion"):
            entry["kafka_version"] = cl["KafkaVersion"]
        if cl.get("NumberOfBrokerNodes") is not None:
            entry["number_of_broker_nodes"] = cl["NumberOfBrokerNodes"]
        out.append(entry)
    return out


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    return _entries(clients.client("kafka", port), opts.notes)


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Not yet: MSK clusters are not imported from real accounts."""
    return []


SERVICE = Service(
    name="kafka",
    alias="msk",
    label="MSK clusters and MSK Connect connectors",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="msk_clusters",
    apply=apply,
    export=export,
    seed_import=seed_import,
    missing={"cost": "not yet"},
)
