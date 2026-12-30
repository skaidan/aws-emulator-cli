"""``awsemu coverage``: which AWS operations your tests actually exercise.

Reads the proxy's calls log to see what your tests really called, then compares
with ``awsemu check`` to find operations your code calls that no test exercises.
"""

from __future__ import annotations

from pathlib import Path

import click

from .. import check as chk
from .. import exitcodes
from .. import scan as sc
from .. import ui
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..proxy import ProxyFiles, read_calls


def _called_operations(calls: list[dict]) -> set[str]:
    """The ``service.operation`` strings a proxy log shows were actually called."""
    out: set[str] = set()
    for call in calls:
        svc = call.get("service") or ""
        op = call.get("operation") or ""
        if svc and op:
            out.add(f"{svc}.{op}")
    return out


@click.command()
@click.argument("paths", nargs=-1, type=click.Path(exists=True, path_type=Path))
@click.option(
    "--calls-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    metavar="FILE",
    help="A calls log to read (default: the proxy's, for --port).",
)
@click.option(
    "--port",
    type=int,
    help="Port of the emulator whose proxy wrote the calls log (default: awsemu.toml, else 9297).",
)
@click.option(
    "--strict",
    is_flag=True,
    help="Exit with code 1 when an operation your code calls isn't exercised by any test (for CI).",
)
@click.option("--json", "as_json", is_flag=True, help="Machine-readable JSON output (format: docs/scripting.md).")
@click.option(
    "--release",
    metavar="VERSION",
    help="Emulator release to check against: 1.0.385 or latest "
    "(default: emulator_version in awsemu.toml, else your installed one).",
)
@click.option(
    "--manifest",
    "manifest_ref",
    metavar="FILE|REF",
    help="manifest.jsonl to use: a local file, or a tag/branch of the fidelity tests "
    "repository (default: the version the release names, else the newest one).",
)
@click.option("--refresh", is_flag=True, help="Download scores and manifest again instead of using the cache.")
@pass_ctx
@handle_errors
def coverage(
    c: Ctx,
    paths: tuple,
    calls_file: Path | None,
    port: int | None,
    strict: bool,
    as_json: bool,
    release: str | None,
    manifest_ref: str | None,
    refresh: bool,
):
    """Which AWS operations your tests exercise, and which they miss.

    Reads the proxy's calls log (``~/.aws/emulator-cli/proxy/<port>/calls.jsonl``,
    or --calls-file) to see what your tests really called, then compares with
    ``awsemu check`` to find operations your code calls that no test exercises.

    \b
      awsemu coverage                          # reads the proxy's calls log
      awsemu coverage --calls-file calls.jsonl # a specific calls log
      awsemu coverage --strict                 # exit 1 if any called op is untested
    """
    tag, suite, index, installed = chk.load_index(release, manifest_ref, refresh)

    # 1. Read the calls log to see what was actually called.
    pf = ProxyFiles(port)
    calls_path = calls_file or pf.calls
    if calls_file is not None:
        calls = read_calls(calls_file)
    elif calls_path.exists():
        calls = read_calls(calls_path)
    else:
        calls = []

    called_by_tests = _called_operations(calls)

    # 2. Scan the project to see what operations your code calls.
    result = sc.scan(list(paths) or [Path(".")], index.known_services)
    called_by_code = chk.find_operations(result, index)

    untested = sorted(set(called_by_code) - called_by_tests)
    tested = sorted(set(called_by_code) & called_by_tests)

    if as_json:
        from ..jsontypes import dump

        ui.print_json(
            dump(
                {
                    "tested": tested,
                    "untested": untested,
                    "tested_count": len(tested),
                    "untested_count": len(untested),
                    "called_by_code_count": len(called_by_code),
                    "called_by_tests_count": len(called_by_tests),
                }
            )
        )
        return

    ui.table(
        ["AWS operation", "Tested?"],
        [[op, "✓" if op in tested else "✗"] for op in sorted(set(called_by_code))],
        title=f"{len(tested)} tested / {len(untested)} untested of {len(called_by_code)} operations",
        empty="No operations found. Run some tests through the proxy first.",
    )

    if strict and untested:
        ui.error(f"{len(untested)} operation(s) called by code but not exercised by any test")
        sys.exit(exitcodes.FAILED)


import sys  # noqa: E402  (used in strict mode above)
