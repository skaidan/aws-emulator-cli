"""``awsemu iot``: IoT things, policies and certificates (v0.16)."""

from __future__ import annotations

import json

import click

from .. import ui
from ..clients import client
from ..completion import complete
from ..context import Ctx, handle_errors, json_option, pass_ctx
from ..jsontypes import dump
from ..services import iot as svc


@click.group()
def iot():
    """IoT Core: things, policies, certificates and the data plane."""


@iot.command(name="ls")
@click.option("--json", "as_json", is_flag=True, help="Print JSON instead of a table.")
@pass_ctx
@handle_errors
def ls(c: Ctx, as_json: bool):
    """List IoT things, policies and certificates.

    Things are the main resource; policies and certificates are shown with a
    ``policy:`` / ``cert:`` prefix so names stay unique.
    """
    found = svc.names(client("iot", c.port))
    if as_json:
        ui.print_json(dump(found))
        return
    ui.table(
        ["Thing / Policy / Certificate"],
        [[n] for n in found],
        empty="No IoT resources. Add some under 'iot:' in a seed.",
    )


@iot.command(name="publish")
@click.argument("topic")
@click.argument("message")
@click.option("--qos", type=click.Choice(["0", "1"]), default="0", help="QoS level.")
@json_option
@pass_ctx
@handle_errors
def publish(c: Ctx, topic: str, message: str, qos: str, as_json: bool):
    """Publish a message to an IoT topic (data plane, via ``iot-data``)."""

    data = client("iot-data", c.port)
    payload = message.encode("utf-8")
    try:
        parsed = json.loads(message)
        payload = json.dumps(parsed).encode("utf-8")
    except (ValueError, TypeError):
        pass
    data.publish(topic=topic, qos=int(qos), payload=payload)
    if as_json:
        ui.print_json(dump({"topic": topic, "qos": int(qos), "message": message}))
    else:
        click.echo(f"Published to {topic} (QoS {qos}).")


@iot.command(name="subscribe")
@click.argument("topic")
@click.option("--follow", is_flag=True, help="Keep following new messages on the topic.")
@pass_ctx
@handle_errors
def subscribe(c: Ctx, topic: str, follow: bool):
    """Subscribe to an IoT topic (data plane).

    Not yet implemented: a persistent MQTT/WebSocket subscription is not part of
    the emulator's current data plane surface. Use ``awsemu call iot-data ...``
    or the proxy to inspect what your code publishes.
    """
    raise NotImplementedError(
        "awsemu iot subscribe needs a persistent MQTT session; see v0.16."
    )
