## Problem
The emulator's Athena implementation only accepts the `json` protocol, but botocore 1.44.18 (and current SDKs) speak `rest-json` to Athena. As a result, every Athena call from current SDKs fails with `missing required header x-amz-target`.

## Impact
- `awsemu athena query` works only because awsemu ships its own `json` botocore model (`awsemu/models`).
- Any user calling Athena through the standard boto3/botocore client against the emulator gets an error.

## Workaround
awsemu ships a `json` protocol model for its own clients and drops the `rest-json` one for Athena. This should be removed once the emulator accepts `rest-json`.

## Related
- aws-emulator-cli roadmap v0.18: "Report upstream: Athena protocol mismatch"
- Checked against emulator up to 1.0.1024
- Reporter: aws-emulator-cli (https://github.com/skaidan/aws-emulator-cli)
