# JSON Schemas of `--json` outputs

Generated from `src/awsemu/schemas.py` by `scripts/gen_schemas.py`; the contract tests validate real
outputs against them. JSON Schema draft 2020-12. Objects allow fields that aren't listed: new fields
can be added without notice (docs/scripting.md), so don't set `additionalProperties: false` on top.

| Output | Schema |
| --- | --- |
| `awsemu api invoke API [STAGE] METHOD PATH --json` | [api-invoke.schema.json](api-invoke.schema.json) |
| `awsemu api ls --json` | [api-ls.schema.json](api-ls.schema.json) |
| `awsemu api routes API --json` | [api-routes.schema.json](api-routes.schema.json) |
| `awsemu appconfig get APP ENV PROFILE --json` | [appconfig-get.schema.json](appconfig-get.schema.json) |
| `awsemu appconfig ls --json` | [appconfig-ls.schema.json](appconfig-ls.schema.json) |
| `awsemu athena query SQL --json` | [athena-query.schema.json](athena-query.schema.json) |
| `lists of AWS resources as AWS returns them (s3 ls, lambda ls, sfn ls, secrets ls, ssm ls…)` | [aws-list.schema.json](aws-list.schema.json) |
| `awsemu check --json` | [check.schema.json](check.schema.json) |
| `awsemu check --iam --json` | [check-iam.schema.json](check-iam.schema.json) |
| `awsemu cognito credentials POOL USER --json` | [cognito-credentials.schema.json](cognito-credentials.schema.json) |
| `awsemu cognito ls --json` | [cognito-ls.schema.json](cognito-ls.schema.json) |
| `awsemu cognito pool create NAME --json` | [cognito-pool-create.schema.json](cognito-pool-create.schema.json) |
| `awsemu cognito token POOL USER --json` | [cognito-token.schema.json](cognito-token.schema.json) |
| `awsemu cognito users POOL --json` | [cognito-users.schema.json](cognito-users.schema.json) |
| `awsemu config explain --json` | [config-explain.schema.json](config-explain.schema.json) |
| `awsemu cwlogs ls --json` | [cwlogs-ls.schema.json](cwlogs-ls.schema.json) |
| `awsemu cwlogs tail --json (each line)` | [cwlogs-tail-line.schema.json](cwlogs-tail-line.schema.json) |
| `awsemu ddb ls --json` | [ddb-ls.schema.json](ddb-ls.schema.json) |
| `awsemu doctor --json` | [doctor.schema.json](doctor.schema.json) |
| `awsemu ecr ls --json` | [ecr-ls.schema.json](ecr-ls.schema.json) |
| `awsemu ecs ls --json` | [ecs-ls.schema.json](ecs-ls.schema.json) |
| `awsemu events pipes --json` | [events-pipes.schema.json](events-pipes.schema.json) |
| `awsemu events schedules --json` | [events-schedules.schema.json](events-schedules.schema.json) |
| `awsemu explain [CALL] --json` | [explain.schema.json](explain.schema.json) |
| `awsemu fidelity --json` | [fidelity.schema.json](fidelity.schema.json) |
| `awsemu fidelity --compare VERSION --json` | [fidelity-compare.schema.json](fidelity-compare.schema.json) |
| `awsemu fidelity run … --json` | [fidelity-run.schema.json](fidelity-run.schema.json) |
| `awsemu firehose ls --json` | [firehose-ls.schema.json](firehose-ls.schema.json) |
| `awsemu firehose put STREAM DATA --json` | [firehose-put.schema.json](firehose-put.schema.json) |
| `awsemu glue ls --json` | [glue-ls.schema.json](glue-ls.schema.json) |
| `awsemu install --list --json` | [install-list.schema.json](install-list.schema.json) |
| `awsemu issues SERVICE --json` | [issues.schema.json](issues.schema.json) |
| `awsemu kinesis read --json (each line)` | [kinesis-read-line.schema.json](kinesis-read-line.schema.json) |
| `awsemu kms ls --json` | [kms-ls.schema.json](kms-ls.schema.json) |
| `awsemu overview --json` | [overview.schema.json](overview.schema.json) |
| `awsemu proxy calls --json` | [proxy-calls.schema.json](proxy-calls.schema.json) |
| `awsemu proxy cost --json` | [proxy-cost.schema.json](proxy-cost.schema.json) |
| `awsemu proxy faults --json` | [proxy-faults.schema.json](proxy-faults.schema.json) |
| `awsemu proxy shadow --json` | [proxy-shadow.schema.json](proxy-shadow.schema.json) |
| `awsemu proxy status --json` | [proxy-status.schema.json](proxy-status.schema.json) |
| `awsemu ses identities --json` | [ses-identities.schema.json](ses-identities.schema.json) |
| `awsemu ses sent --json` | [ses-sent.schema.json](ses-sent.schema.json) |
| `awsemu ses sent --follow --json (each line)` | [ses-sent-line.schema.json](ses-sent-line.schema.json) |
| `awsemu snapshot ls --json` | [snapshot-ls.schema.json](snapshot-ls.schema.json) |
| `awsemu sns ls --json` | [sns-ls.schema.json](sns-ls.schema.json) |
| `awsemu sqs ls --json` | [sqs-ls.schema.json](sqs-ls.schema.json) |
| `awsemu stack deploy TEMPLATE --json` | [stack-deploy.schema.json](stack-deploy.schema.json) |
| `awsemu stack events NAME --json (each line)` | [stack-events-line.schema.json](stack-events-line.schema.json) |
| `awsemu stack ls --json` | [stack-ls.schema.json](stack-ls.schema.json) |
| `awsemu stack outputs NAME --json` | [stack-outputs.schema.json](stack-outputs.schema.json) |
| `awsemu status --json` | [status.schema.json](status.schema.json) |
| `awsemu status --all --json` | [status-all.schema.json](status-all.schema.json) |

Validate in a script, with [check-jsonschema](https://github.com/python-jsonschema/check-jsonschema):

```bash
awsemu status --json > status.json
check-jsonschema --schemafile https://raw.githubusercontent.com/skaidan/aws-emulator-cli/main/docs/schemas/status.schema.json status.json
```
