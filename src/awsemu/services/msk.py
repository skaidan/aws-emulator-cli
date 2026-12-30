"""AWS MSK (Kafka) and MSK Connect (v0.16, placeholder).

The emulator's control-plane score is modest (MSK 80.3%, MSK Connect 100%), so
only clusters and connectors are listed here. The roadmap asks to first find out
whether brokers really run (bootstrap brokers you can connect to) before adding
``awsemu kafka produce/consume``.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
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


SERVICE = Service(
    name="kafka",
    alias="msk",
    label="MSK clusters and MSK Connect connectors",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("cluster", names),
    completions={"cluster": lambda c, i: names(c)[:COMPLETE_MAX]},
    missing={
        "seed_section": "not yet: MSK clusters and connectors planned for v0.16 seeds",
        "apply": "not yet",
        "export": "not yet",
        "seed_import": "not yet",
        "cost": "not yet",
    },
)
