"""AWS Lex v2 (v0.16).

Models score 84.6%, runtime 100%. No real NLU runs locally; the emulator answers
with shaped responses. Use it to test request shapes, error handling and retries,
not real conversation understanding.
"""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from .. import clients
from .. import seed as seedlib
from ..arns import Arn
from ..errors import RuntimeErrorWithHint, UsageError
from . import COMPLETE_MAX, Service, names_snapshot, pages, unique_names
from ..seeding import Report

if TYPE_CHECKING:
    from ..seeding import Report


def cost(call: dict[str, Any]) -> list[tuple[str, float]]:
    """Cost for Lex v2 models and runtime operations."""
    op = call.get("operation", "")
    # Model operations (bot management)
    if op in ("CreateBot", "DescribeBot", "ListBots", "UpdateBot", "DeleteBot",
              "CreateBotVersion", "DescribeBotVersion", "ListBotVersions",
              "CreateBotAlias", "DescribeBotAlias", "ListBotAliases", "UpdateBotAlias", "DeleteBotAlias",
              "CreateIntent", "DescribeIntent", "ListIntents", "UpdateIntent", "DeleteIntent",
              "CreateSlot", "DescribeSlot", "ListSlots", "UpdateSlot", "DeleteSlot",
              "CreateSlotType", "DescribeSlotType", "ListSlotTypes", "UpdateSlotType", "DeleteSlotType",
              "BuildBotLocale", "DescribeBotLocale", "ListBotLocales", "UpdateBotLocale", "DeleteBotLocale",
              "CreateTestSetDiscrepancyReport", "GetTestSetDiscrepancyReport", "ListTestSetDiscrepancyReports",
              "StartTestExecution", "GetTestExecution", "ListTestExecutions",
              "CreateExport", "DescribeExport", "ListExports", "CreateImport", "DescribeImport", "ListImports",
              "CreateResourcePolicy", "DescribeResourcePolicy", "ListResourcePolicies", "DeleteResourcePolicy",
              "TagResource", "UntagResource", "ListTagsForResource"):
        return [("lex.request", 1)]
    # Runtime operations (conversations)
    if op in ("RecognizeText", "RecognizeUtterance", "StartConversation", "GetSession", "PutSession", "DeleteSession"):
        return [("lex.request", 1)]
    return []


def _bots(c: Any) -> list[dict[str, Any]]:
    return pages(c, "list_bots", "botSummaries")


def names(c: Any) -> list[str]:
    """Lex v2 bots."""
    return unique_names([(b.get("botName", ""), str(b.get("botId", b.get("botName", "")))) for b in _bots(c)])


def details(port: int, name: str) -> Any:
    """The bot by name or id."""
    c = clients.client("lexv2-models", port)
    for b in _bots(c):
        if b.get("botName") == name or b.get("botId") == name:
            return c.describe_bot(botId=b["botId"])["bot"]
    raise RuntimeErrorWithHint(f"no Lex bot '{name}'", "List them with 'awsemu lex ls'.")


def describe(a: Arn, port: int, full: str) -> Any:
    """``arn:aws:lex:REGION:ACCOUNT:bot/ID``."""
    if a.kind == "bot" and a.rest:
        return details(port, a.rest)
    raise UsageError(f"no Lex bot in {full}", "Use arn:aws:lex:REGION:ACCOUNT:bot/ID.")


def apply(seed: seedlib.Seed, port: int, report: Report) -> None:
    """Lex v2 bots: created once, never changed or deleted."""
    c = clients.client("lexv2-models", port)
    for entry in seed.section("lex_bots"):
        name = entry["name"]
        try:
            existing = next((b for b in _bots(c) if b.get("botName") == name or b.get("botId") == name), None)
            if existing:
                report.add("lex bot", name, "unchanged")
                continue
            args: dict[str, Any] = {"botName": name}
            if entry.get("description"):
                args["description"] = entry["description"]
            if entry.get("role_arn"):
                args["roleArn"] = entry["role_arn"]
            if entry.get("data_privacy"):
                args["dataPrivacy"] = entry["data_privacy"]
            if entry.get("idle_session_ttl_in_seconds"):
                args["idleSessionTTLInSeconds"] = entry["idle_session_ttl_in_seconds"]
            if entry.get("tags"):
                args["tags"] = entry["tags"]
            c.create_bot(**args)
            report.add("lex bot", name, "created")
        except Exception as exc:
            report.add("lex bot", name, "failed", clients.describe_error(exc))


def export(port: int, opts: seedlib.ExportOptions) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    c = clients.client("lexv2-models", port)
    for b in _bots(c):
        entry: dict[str, Any] = {"name": b.get("botName", ""), "bot_id": b.get("botId", "")}
        if b.get("description"):
            entry["description"] = b["description"]
        if b.get("roleArn"):
            entry["role_arn"] = b["roleArn"]
        if b.get("dataPrivacy"):
            entry["data_privacy"] = b["dataPrivacy"]
        if b.get("idleSessionTTLInSeconds"):
            entry["idle_session_ttl_in_seconds"] = b["idleSessionTTLInSeconds"]
        if b.get("botStatus"):
            entry["bot_status"] = b["botStatus"]
        out.append(entry)
    return out


def seed_import(sess: Any, opts: seedlib.ImportOptions) -> list[dict[str, Any]]:
    """Lex bots are not imported from real accounts."""
    return []


SERVICE = Service(
    name="lexv2-models",
    alias="lex",
    arn="lex",
    label="Lex v2 bots",
    names=names,
    details=details,
    describe=describe,
    watch=names_snapshot("bot", names),
    completions={"bot": lambda c, i: names(c)[:COMPLETE_MAX]},
    seed_section="lex_bots",
    apply=apply,
    export=export,
    seed_import=seed_import,
    cost=cost,
)
