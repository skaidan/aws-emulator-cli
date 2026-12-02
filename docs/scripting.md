# Scripting: JSON output and exit codes

Everything on this page is a stable interface: scripts can rely on it.

## Stability promise

- From 0.7.0, the exit codes and the `--json` formats below only change in a release whose CHANGELOG lists the change under **Breaking**. Until 1.0, that can happen in a minor release (0.x); from 1.0, only in a major one.
- **Adding** a field to a JSON object, or a new command or option, isn't a breaking change: parse JSON by key and ignore keys you don't know.
- Human-readable output (tables, colours, messages) is **not** part of the interface and may change at any time. Use `--json`, `--raw` or exit codes in scripts, never the tables.
- Each format is pinned by `tests/test_json_contract.py`; a change that breaks it fails CI.
- Renamed options, settings and fields go through a deprecation period with warnings before they stop working: see [deprecations.md](deprecations.md).

## Python API

`awsemu.api` does from Python what the CLI does, as plain functions (`port` defaults to what the CLI uses: `$AWSEMU_PORT`, `awsemu.toml`, 9297; options after it are keyword-only):

```python
import os
from awsemu import api

api.start(9310, seed="tests/seed.yaml")        # waits until healthy, then seeds
os.environ.update(api.env(9310))               # or pass it as env= to subprocess
api.start_proxy(9310)
api.add_faults("dynamodb=throttle@10%", port=9310)
# ... run the code under test ...
print(api.calls(9310, last=5))
api.stop(9310)                                 # also stops the proxy
```

- `start`, `stop`, `restart`, `env` (`proxy=True` for the proxy's endpoint and CA), `seed`
- `save_snapshot`, `restore_snapshot`, `snapshots`
- `start_proxy`, `stop_proxy`, `faults`, `add_faults`, `set_faults`, `clear_faults`, `calls`

Failures raise `awsemu.errors.AwsemuError` subclasses (`.hint` has the next step); `seed` and `restore_snapshot` return a report and don't raise when a resource fails; `start(seed=...)` raises, and the emulator stays running (call `stop()`). Options you leave out come from the environment and `awsemu.toml`, as in the CLI. The names and signatures in `awsemu.api` are covered by the stability promise above: a breaking change needs a CHANGELOG **Breaking** entry. The stability promise also covers the pytest plugin (its fixtures, the objects they return and its options; see [testing.md](testing.md)) and `awsemu.containers.AwsEmulatorContainer`; changes to them go through the [deprecation policy](deprecations.md). Every other module is internal and may change at any time, even if a name is importable from it.

## Exit codes

| Code | Name | Meaning |
| --- | --- | --- |
| `0` | OK | The command did what was asked. |
| `1` | FAILED | It ran, but something failed: an AWS error, a Lambda function or Step Functions execution that failed, a resource not found (`ddb get`, `ssm rm`), a seed resource that couldn't be applied, the emulator not starting, `doctor` finding a problem, `check --strict` finding known differences. |
| `2` | USAGE | Nothing was done: wrong arguments or options, invalid JSON in an argument, an invalid seed or `awsemu.toml`. |
| `3` | NOT_HEALTHY | Only `awsemu status` (the emulator isn't running or isn't healthy) and `awsemu proxy status` (no proxy running). |

Commands that run another program return **that program's** exit code: `exec`, `aws`, `shell`, `start -f` (the emulator in the foreground) and `image build` (Docker).

```bash
awsemu status >/dev/null || awsemu up        # 3 → start it
awsemu lambda invoke fn "$payload" --raw > out.json || echo "the function failed"
awsemu seed validate seed.yaml; [ $? -eq 2 ] && echo "fix the seed"
```

## JSON conventions

Every `--json` output has a **JSON Schema** in [`docs/schemas/`](schemas/README.md), and the tests validate real outputs against them, so scripts can check what they read.

- `--json` prints one JSON document to standard output (`kinesis read --json`, `cwlogs tail --json` and `stack events --json` print one object per line, see below). Warnings and errors go to standard error.
- **awsemu's own summaries** (`status`, `overview`, `doctor`, `fidelity`, `check`, `install --list`, `issues`, `snapshot ls`, `proxy status`, `proxy calls`, `proxy faults`, `events schedules`, `events pipes`, `firehose ls`, `firehose put`, `ecr ls`, `ecs ls`, `glue ls`, `athena query`, `stack ls`, `stack events`, `stack outputs`, `stack deploy`, `sqs ls`, `sns ls`, `ddb ls`, `kinesis read`) use `snake_case` keys; `cwlogs ls`, `cwlogs tail`, `api ls`, `kms ls`, `ses identities`, `appconfig ls`, `appconfig get` and the `cognito` commands keep the AWS camelCase names (`api routes` and `api invoke` use plain lowercase words).
- **AWS resources passed through** keep AWS's own field names (`PascalCase` or `camelCase`, as the AWS API returns them): buckets, objects, messages, functions, state machines, executions, rules, buses, subscriptions, secrets, parameters, streams.
- Dates are ISO 8601 strings (`2026-11-16T12:00:00+00:00`). Numbers stored by DynamoDB come out as JSON numbers; binary data as base64.
- `null` means "not known" or "doesn't apply" (for example `pid` when awsemu didn't start the emulator).

## Formats

### `awsemu status --json`

```json
{
  "port": 9297,
  "status": "healthy",              // healthy | unhealthy | stopped
  "detail": "ok",
  "endpoint": "https://127.0.0.1:9297",
  "mode": "native",                 // native | docker | external | -
  "pid": 12345,                     // null in Docker or when not started by awsemu
  "container": null,                // the container name in Docker
  "uptime_seconds": 42.5,
  "auth": true,                     // null when the emulator isn't running
  "files": "/home/ana/.aws/emulator/9297",
  "log": "/home/ana/.aws/emulator-cli/9297/emulator.log"
}
```

`status --all --json` returns a list of these. Exit code 3 if the instance isn't healthy (without `--all`).

### `awsemu overview --json`

An object keyed by AWS service name (`s3`, `sqs`, `dynamodb`, `sns`, `lambda`, `secretsmanager`, `ssm`, `kinesis`, `events`, `stepfunctions`, `logs`, `iam`):

```json
{
  "s3":  {"label": "S3 buckets", "items": ["photos"], "error": null},
  "sqs": {"label": "SQS queues", "items": [], "error": "InternalFailure: ..."}
}
```

### `awsemu doctor --json`

```json
{
  "ok": false,
  "problems": 1,
  "checks": [
    {"check": "python", "result": "ok", "detail": "3.12.4", "fix": null},
    {"check": "boto3", "result": "fail", "detail": "not installed", "fix": "pip install boto3"}
  ]
}
```

`result` is `ok`, `warn` or `fail`; `problems` counts the `fail` ones, and the exit code is 1 when there's any.

### `awsemu fidelity --json`

```json
{
  "release": "v1.0.385",
  "commit": "813af480bf7f...",
  "scored_at": "2026-11-14T18:34:58.642796+00:00",
  "installed": "1.0.385",           // null if the binary isn't installed here
  "services": {
    "s3": {
      "passed": 3, "total": 4,
      "multi_service_passed": 1, "multi_service_total": 1,
      "failures": [                 // only with --failures
        {"test": "...", "operation": "PutObject", "mismatch": "status",
         "expected": "400 InvalidArgument", "actual": "200", "step": "2/3"}
      ]
    }
  }
}
```

### `awsemu fidelity --compare VERSION --json`

```json
{
  "from": {"release": "v1.0.385", "suite": "v1.0.0"},   // suite: fidelity tests version, null if unknown
  "to": {"release": "v1.0.390", "suite": "v1.0.0"},
  "services": {
    "sqs": {
      "from": {"passed": 284, "total": 335}, "to": {"passed": 285, "total": 336},
      "fixed": ["..."], "regressed": ["sqs-send-1"],       // test ids
      "added_passing": [], "added_failing": ["..."], "removed": []
    }
  }
}
```

### `awsemu check --json`

```json
{
  "release": "v1.0.385",
  "suite": "v1.0.0",                // fidelity tests version, "main", or the --manifest file name
  "scanned_files": 42,
  "sources": ["python", "terraform"],
  "operations": [
    {
      "operation": "dynamodb:TransactWriteItems", "service": "dynamodb",
      "locations": [{"file": "app/orders.py", "line": 41, "source": "python"}],
      "tests": 104, "passed": 94,
      "differences": [              // the first 3, or all with --all
        {"test": "...", "kind": "wire",            // wire | behavioral
         "operation": "TransactWriteItems", "mismatch": "status",
         "expected": "400 ValidationException", "actual": "200", "step": "6/15",
         "at_operation": true, "matches_usage": false,
         "url": null,               // link to the test file, when known
         "issues": [{"title": "…", "severity": "HIGH", "state": "open", "url": "https://github.com/aws/aws-emulator/blob/main/issues/…"}],
         "fixed_in": "v1.0.611"}    // a newer release where the test passes, else null
      ],
      "other_failing": 8
    }
  ],
  "uncovered": ["dynamodb:DescribeTimeToLive"],   // operations with no fidelity tests
  "services": [
    {"service": "dynamodb", "sources": ["python", "terraform"], "tests": 1481, "passed": 1172,
     "resources": [{"type": "aws_dynamodb_table", "file": "main.tf", "line": 1, "source": "terraform"}],
                                    // + "known_gap" (text) on a CloudFormation type the emulator doesn't create
     "cloudformation": null}        // {"tests", "passed", "failing": [ids]} with CloudFormation/SAM/CDK;
                                    // + "note" (text) on rds, rds-data and elasticache: what doesn't work
  ],
  "summary": {"operations": 3, "services": 2, "operations_with_differences": 3,
              "differences": 14,            // distinct failing tests
              "explained_by_issues": 5,     // null with --no-explain
              "fixed_in_latest": 10,        // null when not compared (--no-explain, --release latest)
              "latest": "v1.0.611"}
}
```

With `--strict`, the exit code is 1 when `operations_with_differences` isn't 0.

### `awsemu proxy calls --json`

A list of calls, oldest first (`--follow --json`: one object per line, as they happen):

```json
[
  {"id": 12, "time": "2026-11-25T10:42:01.140+00:00",
   "service": "dynamodb", "operation": "PutItem", "resource": "orders",   // "" when unknown
   "method": "POST", "path": "/", "status": 400,
   "error": "ThrottlingException",          // AWS error code, null when it succeeded
   "latency_ms": 1.1, "request_id": "…",
   "fault": "dynamodb=throttle@10%",        // the fault rule(s) that changed it, else null
   "bytes_in": 52, "bytes_out": 98}
]
```

The same objects are in `~/.aws/emulator-cli/proxy/<port>/calls.jsonl`, and in `.calls` of the pytest fixtures.

### `awsemu proxy status --json`

```json
{"running": true, "emulator_port": 9297, "port": 9298, "endpoint_url": "https://127.0.0.1:9298",
 "pid": 4242, "ca": "/home/me/.aws/emulator-cli/proxy/ca.pem", "calls": 12,
 "faults": ["dynamodb=throttle@10%"], "calls_file": "…/calls.jsonl"}
```

Not running: `{"running": false, "emulator_port": 9297}` and exit code 3.

`awsemu proxy faults --json`: `[{"rule": "dynamodb=throttle@10%", "hits": 3, "active": true, "remaining_s": null}]` (`remaining_s` for rules with `for DURATION`; `active` is false once a rule ran out).

### `awsemu issues SERVICE --json`

```json
[
  {"title": "DynamoDB ValidationException envelope diverges: …", "severity": "HIGH",   // CRITICAL|HIGH|MEDIUM|LOW|null
   "state": "open",                       // open | fixed
   "services": ["dynamodb"], "operations": ["GetItem"], "tests": ["…fidelity test ids…"],
   "kind": "wire", "created": "2026-11-20", "name": "20261120T225636Z-dynamodb-….md",
   "url": "https://github.com/aws/aws-emulator/blob/main/issues/things-that-do-not-work/…"}
]
```

With `--fixed`, each one also has `"fails_in_release": true|false`. `--show NAME --json` returns one object with the whole file in `"text"`.

### `awsemu install --list --json`

```json
{"versions": ["1.0.390", "1.0.385"], "installed": "1.0.385", "pinned": null}
```

### `awsemu sqs ls --json`

```json
[{"name": "jobs", "url": "https://127.0.0.1:9297/000000000000/jobs",
  "visible": 3, "in_flight": 1, "delayed": 0}]
```

### `awsemu sns ls --json`

```json
[{"name": "orders", "arn": "arn:aws:sns:us-east-1:000000000000:orders",
  "subscriptions": [ /* AWS Subscription objects: SubscriptionArn, Protocol, Endpoint, TopicArn, Owner */ ]}]
```

### `awsemu ddb ls --json`

```json
[{"name": "events",
  "partition_key": {"name": "user", "type": "S"},
  "sort_key": {"name": "at", "type": "N"},      // null without a sort key
  "item_count": 2,
  "status": "ACTIVE"}]
```

### `awsemu kinesis read --json`

One JSON object **per line** (JSON Lines), so you can stream it:

```json
{"shard": "shardId-000000000000", "sequence": "4959...", "key": "user-1", "data": "{\"page\": \"/\"}", "arrived": "2026-11-16T12:00:00+00:00"}
```

`data` is the record as text: compact JSON if it was JSON, UTF-8 text, or `0x…` hex for binary data.

### `awsemu cwlogs ls --json`

A list of log groups, with CloudWatch Logs' field names (`retentionInDays` is absent when the group never expires; `creationTime` is in milliseconds):

```json
[{"logGroupName": "/aws/app", "storedBytes": 1024, "creationTime": 1763294400000, "retentionInDays": 14}]
```

### `awsemu cwlogs tail --json`

One JSON object **per line** (JSON Lines), so `--follow` can be streamed:

```json
{"timestamp": 1763294400000, "logStreamName": "web-1", "message": "started", "eventId": "3865..."}
```

`timestamp` is in milliseconds since the epoch.

### `awsemu api ls --json`

A list of APIs; `kind` is `REST`, `HTTP` or `WEBSOCKET`. `invokeUrls` has one URL per stage, as your code would use it in AWS (an HTTP API's `$default` stage has no stage in the path; WebSocket APIs use `wss://`). The keys are camelCase, like the AWS names they come from:

```json
[{"id": "ab12cd", "name": "shop", "kind": "REST", "stages": ["dev"],
  "invokeUrls": ["https://ab12cd.execute-api.us-east-1.amazonaws.com/dev"]}]
```

### `awsemu api routes API --json`

```json
[{"method": "POST", "path": "/orders", "integration": "AWS_PROXY", "target": "orders"}]
```

`method` is the HTTP method or, for HTTP and WebSocket APIs, the first word of the route key (`$default`, `$connect`; `path` is then empty). `integration` is the integration type (`""` if none); `target` is the Lambda function name or the URL (`""` for `MOCK`).

### `awsemu api invoke API [STAGE] METHOD PATH --json`

```json
{"status": 200, "headers": {"content-type": "application/json"}, "body": {"hi": "there"}}
```

`body` is the parsed JSON if the response is JSON, else its text. The exit code is 1 when `status` is 400 or more.

### `awsemu kms ls --json`

```json
[{"keyId": "5696b41c-2200-4bb7-8338-1afeb971f300", "aliases": ["alias/my-app"], "keySpec": "SYMMETRIC_DEFAULT", "keyUsage": "ENCRYPT_DECRYPT", "keyState": "Enabled", "description": "App data key"}]
```

Customer-managed keys only; `aliases` is empty for a key without one.

### `awsemu firehose ls --json`

```json
[{"name": "clicks", "status": "ACTIVE", "source": "", "destination": "s3://analytics/clicks/"}]
```

`source` is the Kinesis stream's ARN (`""` for direct puts); `destination` is `s3://BUCKET/PREFIX`, or the kind of another destination (`redshift`, `httpendpoint`).

### `awsemu firehose put STREAM [DATA] [--file FILE] --json`

```json
{"stream": "clicks", "sent": 2, "failed": 0, "errors": []}
```

`errors` has up to five `record N: CODE: message` lines for the records that failed. The exit code is 1 when `failed` isn't 0.

### `awsemu ecr ls --json`

```json
[{"repository": "shop/api", "uri": "000000000000.dkr.ecr.us-east-1.localhost/shop/api", "images": 2, "tags": ["latest", "v1"]}]
```

`images` counts images (an untagged one too); `tags` has every tag of every image, sorted.

### `awsemu ecs ls [--cluster C] --json`

```json
[{"name": "dev", "status": "ACTIVE", "running_tasks": 0, "pending_tasks": 1,
  "services": [{"name": "web", "status": "ACTIVE", "desired": 1, "running": 0, "pending": 1, "task_definition": "web:1"}],
  "tasks": [{"task": "0123abcd", "task_definition": "web:1", "status": "PENDING", "desired_status": "RUNNING", "group": "service:web"}]}]
```

`tasks` is empty unless `--cluster` names the cluster. `task_definition` is `family:revision`.

### `awsemu glue ls --json`

```json
[{"database": "shop", "table": "orders", "format": "csv", "location": "s3://shop-assets/reports/orders/", "columns": 3, "partitions": 0}]
```

`format` is `csv`, `json` or `parquet`, and `""` for a table made some other way (another SerDe, a view). `partitions` counts partition keys.

### `awsemu athena query SQL --json`

```json
{"query_id": "0d0f...", "state": "SUCCEEDED", "scanned_bytes": 49, "output_location": "s3://awsemu-athena-results/0d0f....csv",
 "columns": [{"name": "customer", "type": "varchar"}, {"name": "spent", "type": "double"}],
 "rows": [{"customer": "ann", "spent": "19.75"}, {"customer": "bob", "spent": "30.0"}]}
```

Every value is text, as Athena returns it; SQL `NULL` is `null`. `rows` are objects by column name (a name that appears twice keeps its last value: give columns distinct aliases); `columns` keeps the order and the Athena types. A statement without a result set (DDL) has empty `columns` and `rows`. A query that fails prints no JSON: the reason goes to stderr and the exit code is 1.

### `awsemu stack ls --json`

```json
[{"name": "app", "status": "CREATE_COMPLETE", "created": "2026-12-02T09:00:00+00:00"}]
```

Deleted stacks are left out.

### `awsemu stack events NAME [--follow] --json`

One object per line, oldest first (the stack's own events have its name as `resource`):

```json
{"id": "e0", "time": "2026-12-02T09:00:00+00:00", "resource": "Jobs", "type": "AWS::SQS::Queue", "status": "CREATE_FAILED", "reason": "..."}
```

`reason` is absent when the event has none. With `--follow` it ends when the stack isn't in progress any more.

### `awsemu stack outputs NAME --json`

```json
[{"key": "JobsArn", "value": "arn:aws:sqs:us-east-1:000000000000:jobs", "description": "the queue"}]
```

### `awsemu stack deploy TEMPLATE [--name NAME] [--param KEY=VALUE] --json`

```json
{"stack": "app", "status": "CREATE_COMPLETE", "changed": true, "ok": false, "missing": 1,
 "resources": [{"logical": "Files", "type": "AWS::S3::Bucket", "physical": "files", "state": "missing"}]}
```

`state` is `exists`, `missing`, `known gap` or `not checked` (`note` says why, when it does). `ok` is true when the stack finished well (`CREATE_COMPLETE` or `UPDATE_COMPLETE`) and `missing` is 0; the exit code is 1 when it isn't. `changed` is false when the template changed nothing. `reason` (the stack's status reason) is absent when there is none, and `resources` is empty when the stack failed. The events aren't printed with `--json`.

### `awsemu events schedules [--group G] --json`

```json
[{"name": "nightly", "group": "default", "expression": "cron(0 2 * * ? *)", "timezone": "Europe/Madrid", "state": "ENABLED", "target": "arn:aws:sqs:us-east-1:000000000000:orders"}]
```

Every schedule of every group (or of `--group`); `target` is the target's ARN.

### `awsemu events pipes --json`

```json
[{"name": "replay-orders", "state": "RUNNING", "source": "arn:aws:sqs:us-east-1:000000000000:orders-dlq", "target": "arn:aws:sns:us-east-1:000000000000:order-events"}]
```

`state` is the pipe's current state (`CREATING`, `RUNNING`, `STOPPED`...).

### `awsemu appconfig ls --json`

```json
[{"name": "shop", "environments": ["dev", "prod"], "profiles": ["features", "motd"]}]
```

### `awsemu appconfig get APP ENV PROFILE --json`

```json
{"application": "shop", "environment": "dev", "profile": "motd", "contentType": "application/json", "content": {"theme": "dark"}}
```

`content` is what the app receives: parsed when `contentType` is JSON, text otherwise. Without `--json` the content is printed as it is (JSON formatted). It fails (exit 1) when nothing is deployed for that environment and profile.

### `awsemu ses identities --json`

```json
[{"identity": "noreply@example.com", "type": "EmailAddress", "status": "Success"}]
```

`type` is `EmailAddress` or `Domain`; `status` is SES's `VerificationStatus` (`Pending`, `Success`, `Failed`…).

### `awsemu ses sent --json`

```json
[{"time": "2026-12-02T10:00:00.000+00:00", "sender": "noreply@example.com", "to": ["ana@example.com"], "cc": [], "bcc": [], "subject": "Welcome", "body": "Hello Ana", "operation": "SendEmail"}]
```

From the proxy's calls log (see [services.md](services.md#ses)); oldest first, `--to` filters. With `--follow`, one object per line. `body` is the text part (or the HTML one when there's no text).

### `awsemu cognito ls --json`

```json
[{"userPoolId": "us-east-1_ab12", "name": "shop", "clients": ["app"], "users": 3}]
```

`clients` are the app clients' names; `users` is the emulator's estimate.

### `awsemu cognito pool create NAME --json`

```json
{"userPoolId": "us-east-1_ab12", "clientId": "7ce61bf67a8f4b0b9911278e26", "name": "shop"}
```

### `awsemu cognito users POOL --json`

```json
[{"username": "me@example.com", "status": "CONFIRMED", "enabled": true, "email": "me@example.com", "created": "2026-12-01T22:34:16+01:00"}]
```

`email` and `created` (ISO 8601) are absent when the user has none.

### `awsemu cognito token POOL USER --json`

```json
{"idToken": "eyJ…", "accessToken": "eyJ…", "expiresIn": 3600, "tokenType": "Bearer", "refreshToken": "eyJ…"}
```

`expiresIn` is in seconds; `refreshToken` is absent if the emulator sends none. These are secrets: don't log them.

### `awsemu cognito credentials POOL USER --json`

```json
{"accessKeyId": "EMULATOR…", "secretKey": "…", "sessionToken": "…", "identityId": "us-east-1:…", "expiration": "2026-12-02T01:00:00+01:00"}
```

Temporary credentials of the pool's identity pool (see [services](services.md#cognito-user-pools)); `expiration` is ISO 8601 and absent if the emulator sends none. These are secrets: don't log them.

### AWS resources, as AWS returns them

| Command | Output |
| --- | --- |
| `s3 ls --json` | List of buckets (`Name`, `CreationDate`) |
| `s3 ls BUCKET[/PREFIX] --json` | `{"prefixes": ["a/"], "objects": [ {Key, Size, LastModified, ETag, …} ]}` |
| `sqs receive --json` | List of messages (`MessageId`, `Body`, `Attributes`, `MessageAttributes`, `ReceiptHandle`, …) |
| `ddb scan --json` | List of items as plain JSON (`{"id": "u1", "age": 30}`) |
| `lambda ls --json` | List of function configurations (`FunctionName`, `Runtime`, `Handler`, …) |
| `sfn ls --json`, `sfn executions NAME --json` | Lists of state machines / executions |
| `kinesis ls --json` | List of stream summaries (`StreamName`, `StreamStatus`, `OpenShardCount`, …) |
| `events rules --json` | List of rules, each with an added `Targets` list |
| `events buses --json` | List of event buses |
| `sns subs --json` | List of subscriptions |
| `secrets ls --json` | List of secret metadata (never values) |
| `ssm ls --json` | List of parameters, with `Value` when available |
| `describe ARN`, `ddb describe` | The AWS description of the resource |

### `--raw`

`lambda invoke --raw`, `sfn start --raw` and `secrets get --raw` print only the result, untouched, and exit with 1 if it's a failure. `logs --raw` prints the emulator's log lines as they are.

### Other machine-readable outputs

- `awsemu env --shell dotenv`: `KEY=value` lines.
- `awsemu seed export`: YAML in the [seed format](seeds.md).
- `awsemu completion SHELL`: the completion script.
