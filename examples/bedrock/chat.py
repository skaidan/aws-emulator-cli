"""A tiny Bedrock chat helper: Converse, with a retry for the errors Bedrock answers when it is busy."""

import time

from botocore.exceptions import ClientError

RETRYABLE = {"ThrottlingException", "ModelNotReadyException", "ServiceUnavailableException"}


class Busy(Exception):
    """Bedrock stayed throttled or unavailable for every attempt."""


def ask(client, model_id, question, attempts=3, sleep=time.sleep):
    """Return the model's reply text; retry busy errors with a growing pause, raise Busy at the end."""
    for attempt in range(1, attempts + 1):
        try:
            reply = client.converse(modelId=model_id, messages=[{"role": "user", "content": [{"text": question}]}])
            return reply["output"]["message"]["content"][0]["text"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in RETRYABLE:
                raise
            if attempt == attempts:
                raise Busy(f"still busy after {attempts} attempts") from exc
            sleep(0.1 * 2**attempt)
