"""Run with: pytest examples/bedrock   (the awsemu pytest plugin starts an emulator; Docker or the native binary)

The emulator runs no model: it answers a canned text, so these tests check request shapes and error handling.
"""

import pytest
from botocore.exceptions import ClientError
from chat import Busy, ask

MODEL = "anthropic.claude-haiku-4-5-20251001-v1:0"


def test_reply_has_the_text_shape(aws_faults):
    bedrock = aws_faults.client("bedrock-runtime")
    assert ask(bedrock, MODEL, "Say hi")  # a canned sentence, not the model's answer
    assert aws_faults.operations() == ["bedrock-runtime:Converse"]


def test_retries_a_throttled_call(aws_faults):
    # boto3 retries 3 times by itself (the faults below use them up), then ask() waits and tries again
    aws_faults.add("bedrock-runtime:Converse=ThrottlingException:429 x4")
    bedrock = aws_faults.client("bedrock-runtime")
    pauses = []
    assert ask(bedrock, MODEL, "Say hi", sleep=pauses.append)
    assert len(pauses) == 1
    assert [e["error"] for e in aws_faults.errors()] == ["ThrottlingException"] * 4


def test_gives_up_when_always_throttled(aws_faults):
    aws_faults.add("bedrock-runtime:Converse=ThrottlingException:429")
    bedrock = aws_faults.client("bedrock-runtime")
    with pytest.raises(Busy):
        ask(bedrock, MODEL, "Say hi", attempts=2, sleep=lambda s: None)


def test_other_errors_are_not_retried(aws_faults):
    bedrock = aws_faults.client("bedrock-runtime")
    with pytest.raises(ClientError) as exc:
        ask(bedrock, "no.such-model", "Say hi", sleep=lambda s: pytest.fail("retried"))
    assert exc.value.response["Error"]["Code"] == "ValidationException"
