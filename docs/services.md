# Services guide

[Overview](#overview) · [S3](#s3) · [SQS](#sqs) · [DynamoDB](#dynamodb) · [SNS](#sns) · [Lambda](#lambda) · [Secrets Manager](#secrets-manager) · [KMS](#kms) · [SES](#ses) · [AppConfig](#appconfig) · [SSM](#ssm-parameter-store) · [EventBridge](#eventbridge) · [Kinesis](#kinesis) · [Firehose](#firehose) · [CloudWatch Logs](#cloudwatch-logs) · [Step Functions](#step-functions) · [CloudFormation](#cloudformation) · [ECR](#ecr) · [ECS](#ecs) · [Glue](#glue) · [Athena](#athena) · [RDS](#rds-and-the-rds-data-api) · [ElastiCache](#elasticache) · [ACM](#acm) · [Route 53](#route-53) · [CloudWatch alarms](#cloudwatch-alarms) · [X-Ray](#x-ray) · [S3 Tables](#s3-tables) · [S3 Vectors](#s3-vectors) · [AppSync](#appsync) · [OpenSearch](#opensearch) · [MSK](#msk--kafka--msk-connect) · [IoT Core](#iot-core) · [AI services](#ai-services-polly-comprehend-rekognition-textract-translate) · [Bedrock](#bedrock) · [IAM Identity Center](#iam-identity-center-sso-admin) · [EMR](#emr) · [Managed Flink](#managed-flink-kinesisanalyticsv2) · [DocumentDB Elastic](#documentdb-elastic) · [SageMaker Notebooks](#sagemaker-notebooks) · [EFS](#efs-elastic-file-system) · [GuardDuty](#guardduty) · [Security Hub](#security-hub) · [CloudWatch Synthetics](#cloudwatch-synthetics) · [CloudWatch RUM](#cloudwatch-rum-real-user-monitoring) · [Budgets](#budgets) · [Network Firewall](#network-firewall) · [Application Auto Scaling](#application-auto-scaling) · [Transfer Family](#transfer-family-sftpfpts) · [DAX](#dax) · [IAM Access Analyzer](#iam-access-analyzer) · [Price List API](#price-list-api) · [Resource Explorer](#resource-explorer) · [Organizations](#organizations) · [ECR Public](#ecr-public) · [Signer](#signer) · [IAM Roles Anywhere](#iam-roles-anywhere) · [Image Builder](#image-builder) · [Lightsail](#lightsail) · [Amplify](#amplify) · [Serverless Application Repository](#serverless-application-repository) · [SWF](#swf-simple-workflow) · [Location Service](#location-service) · [Transcribe](#transcribe) · [SageMaker Runtime](#sagemaker-runtime) · [Personalize Runtime](#personalize-runtime) · [Bedrock Data Automation](#bedrock-data-automation) · [Bedrock AgentCore](#bedrock-agentcore) · [IoT SiteWise](#iot-sitewise) · [Greengrass v2](#greengrass-v2) · [IoT TwinMaker](#iot-twinmaker) · [EventBridge V2](#eventbridge-v2) · [End User Messaging](#end-user-messaging-sms-and-voice) · [describe](#any-resource-by-its-arn)

Every service command talks to the emulator on the selected port (`--port`, default 9297), with its endpoint, certificate and keys set explicitly. Even if your shell has real AWS credentials, **these commands never call AWS**.

Most accept `--json` for scripts, and the ones that delete ask for confirmation unless you pass `--yes`.

Each section below says what the emulator does and doesn't support yet, checked on the emulator version it names. For the current numbers, every emulator release publishes the results of the [fidelity tests](https://github.com/aws/aws-emulator-evaluation-suite): `awsemu fidelity SERVICE` shows a service's score and failing tests for your version, and `awsemu check` looks up the operations your own code calls (see [Compatibility](compatibility.md)).

For operations `awsemu` doesn't cover, use [`awsemu call`](#any-operation-awsemu-call) (any operation, through boto3, nothing else to install) or the AWS CLI pointed at the emulator: `awsemu aws <service> <operation> ...`.

## Overview

```bash
awsemu overview                 # only services with something in them
awsemu overview --all           # empty ones too
awsemu overview -s s3 -s sqs    # just some
awsemu overview --json
```

It checks every service this guide covers (`awsemu overview --all` lists them; `-s` takes the names shown there). If a service fails, it says so in its row and carries on with the rest.

## S3

```bash
awsemu s3 mb photos                        # create bucket(s)
awsemu s3 put ./cat.jpg photos/            # upload; a trailing / uses the file name
awsemu s3 put ./web photos/site/           # upload a whole folder
awsemu s3 ls                               # buckets
awsemu s3 ls photos                        # one level, with "folders"
awsemu s3 ls photos -r                     # everything, recursively
awsemu s3 cat photos/notes.txt             # to standard output
awsemu s3 get photos/cat.jpg ./downloads/
awsemu s3 presign photos/cat.jpg --expires 600
awsemu s3 rm photos/cat.jpg
awsemu s3 rm -r photos/site/ --yes         # a whole prefix
awsemu s3 rb photos --force --yes          # empty and delete the bucket
```

Buckets can be written as `photos/key` or `s3://photos/key`.

## SQS

```bash
awsemu sqs create jobs-dlq
awsemu sqs create jobs --dlq jobs-dlq --max-receive 3 --visibility-timeout 30
awsemu sqs create orders --fifo --dedup    # adds .fifo if missing

awsemu sqs send jobs '{"id": 1}' -a kind=new
echo '{"id": 2}' | awsemu sqs send jobs --file -
awsemu sqs send orders.fifo '{"id": 3}' --group customer-7

awsemu sqs ls                              # queues with visible / in-flight / delayed messages
awsemu sqs receive jobs                    # messages stay in the queue…
awsemu sqs receive jobs --delete           # …unless --delete
awsemu sqs info jobs                       # all attributes
awsemu sqs purge jobs --yes
awsemu sqs rm jobs --yes
```

Queues can be given by name or URL.

## DynamoDB

Items are written and shown as plain JSON. `awsemu` converts to and from DynamoDB's format (`{"S": ...}`, `{"N": ...}`) for you.

```bash
awsemu ddb create users --pk id                        # partition key of type S
awsemu ddb create events --pk user --sk date:N         # with a numeric sort key

awsemu ddb put users '{"id": "u1", "name": "Ana", "age": 30, "tags": ["admin"]}'
awsemu ddb put users --file users.json                 # one object or a list (batches of 25)

awsemu ddb get users '{"id": "u1"}'
awsemu ddb scan users                                  # readable table
awsemu ddb scan users -n 0 --json                      # everything, as JSON
awsemu ddb delete users '{"id": "u1"}'
awsemu ddb ls
awsemu ddb describe users
awsemu ddb drop users --yes
```

Types: text → `S`, number → `N`, `true/false` → `BOOL`, `null` → `NULL`, list → `L`, object → `M`. Decimal numbers are stored without losing precision.

## SNS

```bash
awsemu sns create orders
awsemu sns create orders.fifo --fifo

# Deliver to an SQS queue: awsemu creates the subscription AND the queue policy.
awsemu sqs create order-events
awsemu sns subscribe orders --to-sqs order-events --raw   # --raw: without the SNS JSON envelope

# Deliver to a Lambda function: adds the invoke permission.
awsemu sns subscribe orders --to-lambda process-order

# With a filter
awsemu sns subscribe orders --to-sqs new-only --filter '{"kind": ["new"]}'

awsemu sns publish orders '{"order": 42}' --subject created -a kind=new
awsemu sns ls                    # topics with their targets
awsemu sns subs orders
awsemu sns unsubscribe arn:aws:sns:us-east-1:000000000000:orders:...
awsemu sns rm orders --yes
```

End to end, SNS → SQS:

```bash
awsemu sns create orders
awsemu sqs create events
awsemu sns subscribe orders --to-sqs events --raw
awsemu sns publish orders '{"order": 42}'
awsemu sqs receive events --delete      # → {"order": 42}
```

## Lambda

```bash
# hello.py
# def handler(event, context):
#     return {"greeting": f"hello {event.get('name', 'world')}"}

awsemu lambda deploy hello ./hello.py                  # creates the function
awsemu lambda invoke hello '{"name": "Ana"}'           # response + log
awsemu lambda invoke hello '{"name": "Ana"}' --raw     # just the response (for scripts)
awsemu lambda deploy hello ./hello.py                  # the second time, updates the code
```

`deploy` accepts a folder (its contents are packaged, without `__pycache__`, `.git`, `.venv`…), a single file or a ready-made `.zip`. If you don't pass `--handler` and `--runtime`, it guesses them:

| Code | Handler | Runtime |
| --- | --- | --- |
| `app.py` with `def handler(...)` | `app.handler` | `python3.12` |
| `lambda_function.py` with `def lambda_handler(...)` | `lambda_function.lambda_handler` | `python3.12` |
| `index.mjs` with `export const handler` | `index.handler` | `nodejs20.x` |
| `index.js` with `exports.handler` | `index.handler` | `nodejs20.x` |

If you don't pass `--role`, it creates (once) the `awsemu-lambda-role` role with Lambda's trust policy.

```bash
awsemu lambda deploy api ./src --handler app.main --runtime python3.13 \
    -e STAGE=local -e TABLE=users --timeout 30 --memory 512
awsemu lambda invoke api --file event.json
awsemu lambda invoke api '{}' --async          # without waiting for the result
awsemu lambda logs api -f                      # CloudWatch logs (/aws/lambda/api), see the note
awsemu lambda info api
awsemu lambda ls
awsemu lambda rm api --yes
```

`invoke` exits with code 1 if the function raises an error, so scripts can detect it.

### The loop: `deploy --watch`

```bash
awsemu lambda deploy ./orders --watch --invoke '{"id": 1}'
```

With only a path, the function is named after it (`./orders` → `orders`). `--watch` keeps running and, each time you save a file of the function, packages it again and updates the code; `--invoke` runs it after every deploy and prints what it returned and what it printed. A deploy that fails (the emulator rejects the code, pip can't install something) is shown, and the watch goes on: the next save tries again. Saving files that aren't packaged (`__pycache__`, `.git`…) or saving without changes doesn't redeploy. Ctrl+C stops it. Settings (`-e`, `--timeout`…) are applied once, at the start.

**Dependencies.** A Python folder with a `requirements.txt` gets its packages installed into the package, with this machine's `pip` (the emulator runs functions on this machine, so packages with compiled parts work too). They're installed once and cached in `~/.aws/emulator-cli/lambda-deps/` until `requirements.txt` changes, so saving your code doesn't reinstall them. If a package and your code have a file with the same name, yours wins. `--no-deps` skips this (for example when you vendor them yourself). For Node, run `npm install` in the folder: `node_modules` is packaged as it is.

> **Where to see what a function prints.** The emulator doesn't send Lambda output to CloudWatch Logs (checked in CI), so `lambda logs` finds nothing. `lambda invoke` does show the log of each invocation: `START`, whatever the function prints and `REPORT` with the duration. `--async` invocations and those triggered by SNS or EventBridge are accepted, but their output isn't visible.

## Secrets Manager

```bash
awsemu secrets put db/password 's3cr3t'                         # creates the secret
awsemu secrets put db/config '{"host": "db", "port": 5432}'     # JSON
awsemu secrets put db/password 'new-value'                      # if it exists, stores a new version
awsemu secrets put tls/key --file key.pem
awsemu secrets get db/config                                    # formatted JSON
awsemu secrets get db/config --raw                              # as-is (for scripts)
awsemu secrets get db/password --stage AWSPREVIOUS              # previous version
awsemu secrets ls                                               # names, never values
awsemu secrets info db/password                                 # metadata and versions
awsemu secrets rm db/password --yes                             # recoverable for 7 days
awsemu secrets rm db/password --now --yes                       # no recovery
```

## KMS

```bash
awsemu kms ls                  # customer-managed keys: aliases, key id, spec, usage, state, description
awsemu kms ls --json           # [{keyId, aliases, keySpec, keyUsage, keyState, description}]
awsemu describe arn:aws:kms:us-east-1:000000000000:key/KEYID     # or …:alias/my-app
```

Only customer-managed keys are listed: AWS-managed keys (`alias/aws/…`) and keys waiting for deletion are left out, and key material is never read. Create keys and aliases with `aws kms` or boto3, or have a [seed](seeds.md) do it (`kms_keys:`), so `alias/my-app` exists before your app starts. Keys show in `overview` (by their first alias, or their id), `ui`, `watch`, `describe` and shell completion. Checked on emulator 1.0.961: `CreateKey`, `CreateAlias`, `ListAliases`, `GetKeyPolicy`, `PutKeyPolicy` and `UpdateKeyDescription` work.

## SES

```bash
awsemu ses identities          # email addresses and domains, with their verification status
awsemu ses identities --json   # [{identity, type, status}]
awsemu ses sent                # the mail your code sent: time, from, to, subject
awsemu ses sent --to ana@example.com --body    # only mail to Ana (To, Cc or Bcc), with the body
awsemu ses sent --follow       # keep showing new mail; --json gives one object per line
awsemu describe arn:aws:ses:us-east-1:000000000000:identity/noreply@example.com
```

Identities are the part of SES the emulator handles well: create them with `aws ses verify-email-identity`, boto3 or a [seed](seeds.md) (`email_identities:`), and the emulator verifies them a few seconds later, with no email or DNS (checked on emulator 1.0.961). Both APIs see the same identities (SES and SES v2), but `ses identities` and the seed use the SES one: a domain made with SES v2's `CreateEmailIdentity` stays `Pending`. `SendEmail` and `SendRawEmail` (both APIs) work, and the emulator is as strict as AWS's sandbox: the sender **and every recipient** must be verified, except `success@simulator.amazonses.com` and the other simulator addresses. So seed the recipients too.

**Reading what was sent:** the emulator keeps no sent mail anywhere readable (no endpoint, no file; `GetSendStatistics` and `GetSendQuota` only count), so `ses sent` reads the proxy's calls log. It only shows mail sent through a proxy that logs bodies: `awsemu proxy start -d --bodies` and `awsemu exec --proxy -- …` (or the pytest plugin's proxy), and only successful `SendEmail` and `SendRawEmail` calls (templated and bulk sends aren't shown). Raw messages are read with Python's `email` module; a body over 64 KB isn't logged, so that message isn't shown. `awsemu proxy cost` counts each send as one email ($0.10 per 1,000).

## AppConfig

```bash
awsemu appconfig ls                          # applications with their environments and profiles
awsemu appconfig get shop dev features       # what the app would read for application, environment and profile
awsemu appconfig get shop dev features --json    # {application, environment, profile, contentType, content}
awsemu describe arn:aws:appconfig:us-east-1:000000000000:application/APPID
```

`get` goes through the data plane (`StartConfigurationSession` and `GetLatestConfiguration`, what the AppConfig agent and the SDKs use), so it shows what an app would receive: only a **deployed** version, and for feature flags the values without their definitions. JSON is printed formatted, other content as it is. When nothing is deployed for that environment and profile, it says so. Create applications, environments, profiles and hosted versions with `aws appconfig` or boto3, or have a [seed](seeds.md) create and deploy them (`appconfig:`).

Checked on emulator 1.0.961: `CreateApplication`, `CreateEnvironment`, `CreateConfigurationProfile` (`hosted`, `AWS.Freeform` and `AWS.AppConfig.FeatureFlags`), `CreateHostedConfigurationVersion` (feature-flag content is validated and gets `_createdAt`/`_updatedAt` stamps; the same content twice gives the same version), `StartDeployment` and both data-plane calls work. The data plane answers `ResourceNotFoundException` until a deployment exists, and it accepts names as well as ids. The predefined `AppConfig.AllAtOnce` strategy exists but bakes for 10 minutes: the environment stays `DEPLOYING` and refuses another deployment until then, so seeds use their own `awsemu-all-at-once`, which completes at once. `awsemu proxy cost` prices `GetLatestConfiguration` calls ($0.20 per million requests, not the charge per configuration received).

## SSM Parameter Store

```bash
awsemu ssm put /app/db/host localhost
awsemu ssm put /app/db/password s3cr3t --secure     # SecureString (shown as ****)
awsemu ssm put /app/hosts a,b,c --list              # StringList
awsemu ssm get /app/db/password                     # decrypted
awsemu ssm ls                                       # all of them
awsemu ssm ls /app --values                         # under a path, with values
awsemu ssm rm /app/db/host /app/db/password
```

`put` overwrites if it exists (and bumps the version). As in AWS, names can't start with `aws` or `ssm`: `/awsapp/x` is rejected too.

## EventBridge

`events rule` creates the rule and its target in one step, with the permissions needed (the SQS queue policy or the Lambda invoke permission):

```bash
awsemu sqs create order-events
awsemu events rule orders-created --source app.orders --to-sqs order-events
awsemu events put app.orders OrderCreated '{"id": 42, "total": 120}'
awsemu sqs receive order-events --delete               # the full event, with "detail"

awsemu events rule big-orders \
    --pattern '{"source": ["app.orders"], "detail": {"total": [{"numeric": [">", 100]}]}}' \
    --to-lambda alert
awsemu events rule every-5-min --schedule 'rate(5 minutes)' --to-sns reminders

awsemu events rules                    # rules on the default bus with pattern and targets
awsemu events buses
awsemu events create-bus orders        # a bus of your own; then --bus orders in rule/put/rules/rm
awsemu events rm orders-created --yes  # removes the targets and deletes the rule
```

### Scheduler and Pipes

```bash
awsemu events schedules                # EventBridge Scheduler: schedule, group, expression, state, target
awsemu events schedules --group ops --json
awsemu events pipes                    # EventBridge Pipes: pipe, state, source, target
awsemu describe arn:aws:scheduler:us-east-1:000000000000:schedule/default/nightly
awsemu describe arn:aws:pipes:us-east-1:000000000000:pipe/orders-to-fn
```

These are listings only: create schedules and pipes with `aws scheduler` / `aws pipes`, boto3, or `schedules:` and `pipes:` in a [seed](seeds.md) (the seed takes care of the role they need). On emulator 1.0.961 schedules and pipes are stored and listed, and a pipe from an SQS queue to an SQS queue does move messages, but a `rate(...)` or `at(...)` schedule did not fire when tried. Scheduler also needs a role that trusts `scheduler.amazonaws.com`; awsemu makes `awsemu-scheduler-role` (and `awsemu-pipes-role` for pipes). A REST API stage named `v1` makes the emulator unable to route Pipes calls (the paths clash); use another stage name.

## Kinesis

```bash
awsemu kinesis create clicks --shards 2        # waits until it's active
awsemu kinesis put clicks '{"page": "/"}' -k user-1
cat event.bin | awsemu kinesis put clicks --file -
awsemu kinesis read clicks                     # from the start, all shards
awsemu kinesis read clicks --from latest -f    # only new records, non-stop (Ctrl+C)
awsemu kinesis read clicks --json -n 0         # one JSON object per record, no limit
awsemu kinesis ls
awsemu kinesis rm clicks --yes
```

`read` shows the data as compact JSON if it is JSON, as text if it's UTF-8, and in hex otherwise.

## Firehose

```bash
awsemu firehose ls                                   # stream, status, source (stream or direct), destination
awsemu firehose ls --json                            # [{name, status, source, destination}]
awsemu firehose put clicks '{"page": "/"}'           # one record
awsemu firehose put clicks --file events.jsonl       # a record per line, sent in batches of 500
cat events.jsonl | awsemu firehose put clicks --file -
awsemu describe arn:aws:firehose:us-east-1:000000000000:deliverystream/clicks
```

Delivery streams are created from a [seed](seeds.md) (`delivery_streams:`: an S3 destination, and optionally a Kinesis stream as the source) or with boto3 and the AWS CLI. Firehose doesn't add a newline between records, so `put --file` ends each line with one and S3 objects keep one record per line; `put DATA` sends `DATA` as is. A delivery stream that reads a Kinesis stream takes no `put` (Firehose refuses it: put records in the Kinesis stream). `put` exits with 1 when some records failed and says which. `awsemu proxy cost` counts the bytes put in 5 KB steps ($0.029 per GB; a batch is counted by its request bytes, so it errs high).

What the emulator does (checked on emulator 1.0.961): `CreateDeliveryStream` needs the bucket to exist and a role that exists and trusts `firehose.amazonaws.com` (a seed creates `awsemu-firehose-role`; for a Kinesis source the role must also be allowed to read the stream, which it does by an inline policy), and the stream is `ACTIVE` after about three seconds. `PutRecord`, `PutRecordBatch`, `UpdateDestination` and `ListDeliveryStreams` work, and HTTP endpoint and Redshift destinations are accepted. The emulator **doesn't deliver records to S3**: nothing had landed in the bucket 200 seconds after putting records in a stream with a 60-second buffer, so use `put` to test that your code sends, not that the objects arrive.

## CloudWatch Logs

```bash
awsemu cwlogs ls                               # log groups: size, retention, creation
awsemu cwlogs ls --prefix /aws/ --json
awsemu cwlogs tail /my/app                     # the last 10 minutes
awsemu cwlogs tail /my/app --since 60 --filter ERROR
awsemu cwlogs tail /my/app -f                  # non-stop (Ctrl+C); waits for the group if it doesn't exist yet
awsemu cwlogs tail /my/app --json              # one JSON object per event
```

The group is `cwlogs`, not `logs`: `awsemu logs` shows the emulator's own log. `--filter` takes a CloudWatch filter pattern. `lambda logs NAME` reads `/aws/lambda/NAME` the same way, but the emulator doesn't write Lambda output to CloudWatch Logs (see the note under [Lambda](#lambda)), so use `lambda invoke` to see it. Log groups also show in `overview` and in `awsemu ui`.

## API Gateway

```bash
awsemu api ls                                  # REST, HTTP and WebSocket APIs: id, kind, stages, invoke URLs
awsemu api routes shop                         # method, path and what it calls (Lambda name, URL, MOCK); API is an id or a name
awsemu api invoke shop GET /items              # the API's only stage
awsemu api invoke shop prod POST /items -d '{"name": "pen"}' -H 'x-key: 1'
awsemu api invoke shop prod PUT /items/1 -d @item.json --json    # {"status", "headers", "body"}
```

`invoke` prints the status line, then the body (as JSON if it is JSON), and exits with code 1 when the status is 400 or more. With two or more stages, say which; HTTP APIs usually have just `$default`.

The emulator serves a deployed stage on its own port and picks the API from the `Host` header, the same name your code uses in AWS: `https://ID.execute-api.us-east-1.amazonaws.com/STAGE/path` (without `/STAGE` for an HTTP API's `$default` stage). `invoke` connects to `127.0.0.1:PORT`, checks TLS with the instance's CA and sends that `Host`. The URLs `ls` prints are the ones your code would use in AWS; to call the emulator from code, do the same (a `Host` override), or use `invoke`. Other forms (`ID.execute-api.localhost`, `/restapis/ID/STAGE/_user_request_/…`) get a 404. A Lambda integration needs `lambda add-permission` for `apigateway.amazonaws.com`, as in AWS, or the call returns 500.

REST APIs score 97.0% and HTTP APIs 75.6% in the fidelity suite. The WebSocket data plane isn't served yet (you can list WebSocket APIs and their routes). The proxy names calls to a deployed API (`execute-api`, `GET /dev/items`). APIs can be in [seeds](seeds.md) (`apis:`). Not there yet: `api ws send` (it waits for the emulator's WebSocket data plane) and the invoke URL in `env` (there is one URL per API and stage, so `api ls` shows them).

## Cognito user pools

```bash
awsemu cognito pool create shop                # a pool and one app client "app" (--client NAME): prints both ids
awsemu cognito ls                              # pools: id, clients, estimated users
awsemu cognito user add shop me@example.com    # a confirmed user; asks for the password (hidden, twice)
awsemu cognito user add shop me@example.com --password 'Pw123456!' --attr name=Me
awsemu cognito users shop                      # username, email, status, enabled, created
awsemu cognito token shop me@example.com       # ID and access tokens and when they expire
eval "$(awsemu cognito token shop me@example.com --password 'Pw123456!' --export)"
curl -H "Authorization: Bearer $COGNITO_ID_TOKEN" https://…
awsemu cognito token shop me@example.com --json    # {idToken, accessToken, refreshToken, expiresIn, tokenType}
eval "$(awsemu cognito credentials shop me@example.com --password 'Pw123456!' --export)"   # AWS_* variables: now you act as that user
awsemu cognito credentials shop me@example.com --json   # {accessKeyId, secretKey, sessionToken, identityId, expiration}
```

A pool is an id (`us-east-1_ab12`) or its name, when only one pool has it; `--client` picks the app client by id or name when a pool has more than one. `user add` creates the user without sending any email (`MessageAction=SUPPRESS`), marks the email verified and sets a permanent password, so the user is `CONFIRMED` and can sign in at once; if the password breaks the pool's policy (AWS's default: 8 or more characters with upper and lower case, a number and a symbol) the user isn't left behind. `--password` ends up in your shell history; leave it out to be asked. `token` uses `ADMIN_USER_PASSWORD_AUTH`; a user that must first answer a challenge (`NEW_PASSWORD_REQUIRED`, for a user made with a temporary password) gets an error that names it. `--export` prints `COGNITO_ID_TOKEN`, `COGNITO_ACCESS_TOKEN` and `COGNITO_REFRESH_TOKEN` for your shell (detected from `$SHELL`).

The emulator signs tokens with the issuer `https://127.0.0.1:PORT/POOLID` and serves the keys at `https://127.0.0.1:PORT/POOLID/.well-known/jwks.json` (and `openid-configuration` next to it; the certificate is the instance's CA), so an API that validates JWTs can point at that issuer. The ID token has `sub`, `email`, `email_verified`, `cognito:username` and `aud` (the client id). User pools score 94.4% in the fidelity suite. Pools, clients and users can be in [seeds](seeds.md) (`user_pools:`), with an identity pool. Pools show in `overview`, `ui`, `describe` (`userpool/ID` ARNs) and shell completion.

**Identity pools and credentials.** `credentials` signs the user in, finds the identity pool that trusts the pool (`identity_pool: true` in the seed creates `POOL-ids` and the role `POOL-authenticated`), calls `GetId` and `GetCredentialsForIdentity` with the ID token, and prints the temporary `AccessKeyId`, `SecretKey` and `SessionToken` (`--export` prints `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_SESSION_TOKEN` for your shell, `--json` the fields above). The credentials act as the role: `sts get-caller-identity` shows `assumed-role/POOL-authenticated/…`, and the role has no permissions until you attach a policy to it (IAM `attach_role_policy`). A pool no identity pool trusts gets the error `no identity pool trusts POOL`. The `--export` variables replace your emulator credentials in that shell: use a subshell, or open a new one, to go back.

**In pytest**, the `aws_cognito_user` fixture is a factory (see [testing](testing.md#cognito-users)):

```python
def test_api(aws_cognito_user):
    user = aws_cognito_user()                       # pool "test", a made-up email and password
    other = aws_cognito_user(pool="shop", email="ana@example.com", password="Passw0rd!x")
    call_api(headers={"Authorization": user.id_token})
```

**Lambda triggers.** Checked on emulator 1.0.961 (2026-12-01) by pointing a pool at a function that raises (a trigger that runs fails the call with `UserLambdaValidationException`) and at one that changes the event. The function needs `lambda add-permission` for `cognito-idp.amazonaws.com`, as in AWS, or the call fails with `UnexpectedLambdaException` (`AccessDeniedException`).

| Trigger | Invoked | Notes |
| --- | --- | --- |
| PreSignUp | yes | on `SignUp` and `AdminCreateUser`; `autoConfirmUser` in the response confirms the user |
| PostConfirmation | yes | on `AdminConfirmSignUp` |
| PreAuthentication | yes | on `InitiateAuth` and `AdminInitiateAuth` |
| PreTokenGeneration (V1) | yes | `claimsOverrideDetails` adds or changes claims in the ID token |
| CustomMessage | partly | on `SignUp` when the pool auto-verifies email; not on `AdminCreateUser` or `AdminConfirmSignUp` |
| UserMigration | yes | on sign-in with a user that doesn't exist |
| PostAuthentication | no | a failing function doesn't fail the sign-in |
| DefineAuthChallenge, CreateAuthChallenge, VerifyAuthChallengeResponse | no | custom auth (`CUSTOM_AUTH`) answers `NotImplemented` |
| PostConfirmation after `ConfirmSignUp` (code), PreTokenGeneration V2, CustomEmailSender, CustomSMSSender | not checked | |

Seeds don't set triggers (create the pool with `aws cognito-idp` or boto3 for that). User pools score 94.4% in the fidelity suite. Not there yet: importing pools from a real account.

## Step Functions

```bash
# flow.asl.json
# {"StartAt": "Greet",
#  "States": {"Greet": {"Type": "Pass",
#                       "Parameters": {"greeting.$": "States.Format('hello {}', $.name)"},
#                       "End": true}}}

awsemu sfn deploy greeter flow.asl.json        # creates it (and the awsemu-sfn-role role) or updates it
awsemu sfn start greeter '{"name": "Ana"}'     # waits and shows the output
awsemu sfn start greeter --raw                 # just the output JSON; exit code 1 if it fails
awsemu sfn start greeter --no-wait
awsemu sfn executions greeter
awsemu sfn ls
awsemu sfn rm greeter --yes
```

If the execution fails, `start` shows the error and its cause (or looks them up in the history) and exits with code 1. The definition can be a file or inline JSON; it's validated before being sent.

## CloudFormation

Seeds are still the recommended way to create state: this is the least complete part of the emulator (18.9% of its single-service tests pass, and its issue list has several "the stack reports completion but provisions nothing" cases). So `stack deploy` doesn't trust the stack's status: when it finishes, it looks for each resource in its own service.

```bash
awsemu stack deploy template.yaml                       # stack "template"; YAML or JSON
awsemu stack deploy template.yaml --name app --param Env=dev --param Size=2
awsemu stack ls                                         # stack, status, created
awsemu stack events app                                 # oldest first
awsemu stack events app --follow                        # waits until the operation in progress ends
awsemu stack outputs app                                # key, value, description
awsemu stack rm app --yes
awsemu describe arn:aws:cloudformation:us-east-1:000000000000:stack/app/ID
```

`deploy` creates a change set (a new stack, or an update of the one that exists), executes it, prints the events as they happen and then a table of the resources: `exists`, `missing` (the stack lists it and its service doesn't have it), `known gap` (a type the emulator is known not to create, see below) or `not checked` (a type awsemu doesn't know how to look up, such as a security group). It exits 1 if the stack fails or a resource is `missing`, and `--json` prints `{stack, status, changed, ok, missing, resources, reason}`.

- Capabilities `CAPABILITY_IAM`, `CAPABILITY_NAMED_IAM` and `CAPABILITY_AUTO_EXPAND` are always on: it's local.
- When nothing changed, it says so and executes nothing (the resources are still checked).
- A stack in `ROLLBACK_COMPLETE` can't be updated, so `deploy` deletes it first (it holds nothing); a stack still in progress is refused.
- Parameters you don't pass with `--param` take the template's defaults, also on an update.
- It waits up to 10 minutes. `rm` waits for the delete.
- Looked up: SQS queues, SNS topics, S3 buckets, DynamoDB tables, Lambda functions, IAM roles, SSM parameters, Secrets Manager secrets, Kinesis streams, EventBridge rules and archives, Step Functions state machines, log groups, KMS keys and CloudTrail trails.

What the emulator does (measured on emulator 1.0.961, about 90 resource types deployed on their own and then asked of their service). A resource that fails (a bad property, a missing role) rolls the stack back with the real reason, so that isn't the problem; the stack that says `CREATE_COMPLETE` without the resource is:

| Types | Stack status | Found in its service |
| --- | --- | --- |
| SQS queue, SNS topic, S3 bucket, DynamoDB table and global table, Lambda function (**inline `ZipFile` code**), IAM role and managed policy, SSM parameter, Secrets Manager secret, Kinesis stream, EventBridge rule and schedule group, Step Functions state machine and activity, log group, KMS key, CloudWatch alarm and dashboard, API Gateway REST and HTTP APIs, Cognito user pool, SES configuration set and email identity, AppConfig application, ECS cluster, ECR repository, Route 53 hosted zone, Glue database, Athena workgroup, EFS file system, ELBv2 target group, X-Ray group and sampling rule, CodePipeline pipeline, MSK configuration, S3 Tables bucket | `CREATE_COMPLETE` | yes |
| `AWS::SES::Template`, `AWS::CloudTrail::Trail`, `AWS::CloudTrail::EventDataStore`, `AWS::Events::Archive`, `AWS::Kinesis::StreamConsumer`, `AWS::Lambda::Url` | `CREATE_COMPLETE` | **no** (the `KNOWN_MISSING` list in `awsemu/services/cloudformation.py`) |
| `AWS::Events::Archive` on emulator 1.0.1031 | `CREATE_FAILED` (`'eventSourceArn' … must not be null`, though the template gives `SourceArn`), so the stack rolls back | no |
| SNS subscription, S3 bucket policy, Lambda permission, event bus, metric filter, SSM document, EC2 VPC, security group and EIP, OpenSearch domain, ElastiCache cluster, WAFv2 web ACL, Batch environment, Backup vault, SAM functions | `CREATE_COMPLETE` | not looked up |

Other behaviour: `CreateChangeSet` with no changes answers `FAILED` with "The submitted information didn't contain changes" (what `deploy` reads as "no changes"); parameters, `Fn::Sub`, `Ref`, `Fn::GetAtt`, conditions, mappings, exports and `Fn::ImportValue` work; the first event of a new stack is `REVIEW_IN_PROGRESS`; `DescribeStacks` by name fails once the stack is deleted. Some types the emulator's issue list says are never provisioned (X-Ray, CodePipeline, MSK configurations, ELBv2 target groups) work on this release, so measure again with yours before trusting the list: `awsemu check` warns about the six types above in your templates.

## ECR

```bash
awsemu ecr ls                                       # repository, uri, images, tags
awsemu ecr ls --json                                # [{repository, uri, images, tags}]
awsemu ecr login                                    # docker login to the emulator's registry
awsemu ecr login --print                            # just the password (like aws ecr get-login-password)
awsemu describe arn:aws:ecr:us-east-1:000000000000:repository/shop/api
```

Repositories are created from a [seed](seeds.md) (`repositories:`: `scan_on_push`, `tag_mutability` and a `lifecycle_policy`; never images) or with boto3 and the AWS CLI. `ecr login` asks the emulator for an authorization token and gives it to `docker login --username AWS --password-stdin ADDRESS` through stdin (never on the command line), with ADDRESS the token's proxy endpoint (`127.0.0.1:PORT`). Then `docker pull 127.0.0.1:PORT/REPOSITORY:TAG` works for images that are in a repository. `--print` writes the password to standard output and the matching `docker login` command to standard error, so `awsemu ecr login --print | docker login -u AWS --password-stdin 127.0.0.1:PORT` does the same by hand.

What the emulator does (checked on emulator 1.0.961): the control plane works (`CreateRepository`, `DescribeRepositories`, `DescribeImages`, `ListImages`, the lifecycle policy, scanning and tag mutability calls, and the image calls `InitiateLayerUpload`, `UploadLayerPart`, `CompleteLayerUpload` and `PutImage`). It also serves a **read-only Docker registry** at the token's proxy endpoint, `https://127.0.0.1:PORT`: `GET /v2/` and the manifest and blob reads answer, with the token as Basic authentication (`401` without it). **Pushing doesn't work**: `docker push` of an image with layers fails with `the operation is unsupported` (the registry answers `405` to `POST` and `PUT`), so to put an image in a repository, use the ECR API (`PutImage`, as the real tests do) and then pull it. The `repositoryUri` the API reports, `ACCOUNT.dkr.ecr.REGION.localhost/NAME`, doesn't name the port, so pull from `127.0.0.1:PORT` instead.

**TLS.** The registry uses the emulator's own CA. Docker trusts `127.0.0.0/8` and `::1` without a certificate (they are insecure registries by default), so `ecr login` and `docker pull` on `127.0.0.1` need no setup. For another address (an emulator in a container reached by name, or from another machine), Docker needs the CA once: `sudo mkdir -p /etc/docker/certs.d/HOST:PORT && sudo cp ~/.aws/emulator/PORT/ca.pem /etc/docker/certs.d/HOST:PORT/ca.crt`, or `HOST:PORT` under `"insecure-registries"` in `/etc/docker/daemon.json` (then restart Docker). When `docker login` fails because of the certificate, `ecr login` prints these steps with your paths. `awsemu` changes no Docker setting itself.

## ECS

```bash
awsemu ecs ls                                       # clusters: running and pending tasks, services
awsemu ecs ls --cluster dev                         # one cluster (name or ARN): its services and its tasks
awsemu ecs ls --json                                # [{name, status, running_tasks, pending_tasks, services, tasks}]
awsemu describe arn:aws:ecs:us-east-1:000000000000:cluster/dev
```

`ecs ls` only reads: clusters, task definitions and services belong in your infrastructure code (Terraform, CDK, CloudFormation with [`awsemu stack deploy`](#cloudformation)), so there is no `clusters:` seed section. Each service shows its status, desired, running and pending counts and its task definition (`family:revision`); `tasks` in the JSON is filled only with `--cluster` (task id, task definition, last status, desired status and group).

What the emulator does (checked on emulator 1.0.961): clusters, task definitions and services are stored and listed (`ListClusters`, `DescribeClusters`, `ListServices`, `DescribeServices`, `ListTasks`, `DescribeTasks`, `ListTaskDefinitions`). It **doesn't run containers**: no task ever reached `RUNNING` (they stay `PROVISIONING` and then `PENDING`, with `runningCount` 0, and `docker ps` shows nothing new); a service with `desiredCount` 1 just shows one pending task. `RunTask` on an EC2 cluster fails with `No Container Instances were found in your cluster`; a Fargate task or service needs a subnet that exists (take one from `ec2 describe-subnets`). Use it to test that your infrastructure code creates the cluster, task definition and service you expect, not that the containers run.

## Glue

```bash
awsemu glue ls                                      # database, table, format, location, columns
awsemu glue ls --json                               # [{database, table, format, location, columns, partitions}]
awsemu describe arn:aws:glue:us-east-1:000000000000:database/shop      # the database with its tables and columns
awsemu describe arn:aws:glue:us-east-1:000000000000:table/shop/orders  # one table
```

Databases and tables come from a [seed](seeds.md) (`glue_databases:`: tables over S3 objects as `csv`, `json` or `parquet`, with columns and partition keys; never data) or from boto3, the AWS CLI and Terraform. `glue ls` shows a table made another way with the format `other`.

What the emulator does (checked on emulator 1.0.961): `CreateDatabase`, `GetDatabases`, `CreateTable` (the storage descriptor with columns, location, input and output format and SerDe), `GetTables`, `UpdateTable` and the partition calls (`CreatePartition`, `BatchCreatePartition`, `GetPartitions`) work and keep what they are given; an existing `default` database is always there; errors are `AlreadyExistsException` and `EntityNotFoundException`. The catalog is what Athena reads.

## Athena

```bash
awsemu athena query "SELECT 1 AS n, 'a' AS s"                                  # a table
awsemu athena query "SELECT customer, sum(total) AS spent FROM orders GROUP BY customer" --database shop
awsemu athena query "SELECT * FROM shop.orders" --csv > orders.csv              # plain CSV on stdout
awsemu athena query "SELECT * FROM shop.orders" --json                          # {query_id, state, scanned_bytes, output_location, columns, rows}
awsemu athena query --file report.sql --database shop                           # SQL from a file ('-' = stdin)
awsemu describe arn:aws:athena:us-east-1:000000000000:workgroup/primary
```

`query` starts the statement, waits for it (`--timeout`, 60 s) and prints the result. A failed query exits 1 with Athena's reason (`TABLE_NOT_FOUND: ...`) and its id. Results are written, as Athena does, to the workgroup's output location, or to `--output s3://...`; when neither is set awsemu uses `s3://awsemu-athena-results/` (the emulator creates the bucket on the first query, so it shows up in `s3 ls`). The tables are the Glue ones: see [`glue_databases:` in seeds](seeds.md).

What the emulator does (checked on emulator 1.0.961): it **really runs the SQL** (Trino syntax, Athena engine version 3) over the S3 objects the tables point at: `SELECT` with `WHERE`, `ORDER BY`, `GROUP BY` and aggregates over CSV (with `skip.header.line.count`) and JSON-lines tables gave the right rows, columns are typed (`integer`, `varchar`, `double`, `bigint`) and `DataScannedInBytes` counts the bytes read. A query takes about half a second (`QUEUED`, `RUNNING`, `SUCCEEDED`). The results are written to the output location as `ID.csv` with a `.metadata` file next to it. `CREATE EXTERNAL TABLE` through Athena creates the table in the Glue catalog. A syntax error is refused at once (`InvalidRequestException`); a missing table or database fails the query (`FAILED`, `TABLE_NOT_FOUND`). `GetQueryResults` returns the column names as the first row of the first page, which `query` removes; pages are followed with `NextToken`. A query without an output location (and a workgroup without one) is refused. Workgroups: `primary` exists; `ListNamedQueries` is empty. Querying Parquet files wasn't tried (the catalog stores Parquet tables; awsemu's tests query CSV and JSON). awsemu has no price for Athena in `proxy cost`: it is billed per TB scanned, which the proxy's log of calls doesn't show.

**botocore 1.44.18 and later.** That release moved Athena from the `json` protocol to `rest-json`, and the emulator (checked up to 1.0.1024) only accepts `json`: every Athena call fails with `SerializationException: missing required header x-amz-target`. awsemu's own commands are not affected: its emulator clients load the `json` model of Athena that awsemu ships. Your own code is: until the emulator accepts `rest-json`, pin `botocore<1.44.18` in the environment that talks to the emulator, or point boto3 at awsemu's copy of the model with `AWS_DATA_PATH="$(python -c 'import awsemu.clients as c; print(c.MODELS)')"`.

## RDS and the RDS Data API

```bash
awsemu overview -s rds                                            # instances, and clusters as cluster:NAME
awsemu describe arn:aws:rds:us-east-1:000000000000:db:orders-db
awsemu describe arn:aws:rds:us-east-1:000000000000:cluster:orders-cluster
```

Listing and `describe` only (also `awsemu ui` and `watch`): there are no commands and no seed section until the emulator's scores for RDS (73.8%) and the RDS Data API (82.2%) improve (ROADMAP v0.15). Create instances with boto3, the AWS CLI or Terraform; `awsemu check` says what doesn't work.

What the emulator does (checked on emulator 1.0.961): `CreateDBInstance` (`postgres` 18.3 and `mysql` 8.4.4 with a `db.t3.micro`) answers `creating` and is `available` about 5 s later; the endpoint is `127.0.0.1` and a random port, and a **real MySQL or PostgreSQL server listens there** (the MySQL one sends its handshake). With `--docker` that port is **not published**, so only code inside the container sees it: an app on your machine can't connect (`--native` wasn't tried). `CreateDBCluster` (`aurora-postgresql` 17.9) is `available` in about 5 s with an endpoint name under `.rds.localhost`; `DeleteDBInstance` answers `deleting` and the instance is gone a moment later. The Data API **really runs SQL** (PostgreSQL dialect): after `ModifyDBCluster` with `EnableHttpEndpoint`, `ExecuteStatement` with the cluster ARN and a Secrets Manager secret ARN created a table, inserted rows and selected them back with typed values (`longValue`, `stringValue`), and a missing table gave `DatabaseErrorException` with the SQLState.

## ElastiCache

```bash
awsemu overview -s elasticache                                    # clusters, replicationgroup:NAME, serverlesscache:NAME
awsemu describe arn:aws:elasticache:us-east-1:000000000000:cluster:sessions
awsemu describe arn:aws:elasticache:us-east-1:000000000000:replicationgroup:sessions-rg
awsemu describe arn:aws:elasticache:us-east-1:000000000000:serverlesscache:sessions-cache
```

Listing and `describe` only, like RDS, until the emulator's score (85.7%) improves (ROADMAP v0.15).

What the emulator does (checked on emulator 1.0.961): `CreateCacheCluster` (`redis` 7.1.0), `CreateReplicationGroup` and `CreateServerlessCache` are `available` in a few seconds, and **a real Redis listens** on the node's endpoint (`127.0.0.1` and a random port): it answered `PING` with `+PONG`, from inside the container's network; with `--docker` that port is **not published** to your machine. The serverless endpoint speaks TLS. A `memcached` cluster is **only a record**: its node's host name (`NAME-0001.000002.us-east-1.cache.amazonaws.com`) doesn't resolve and nothing listens on port 11211.

## ACM

```bash
awsemu overview -s acm                                            # the domains (the certificate id when two share one)
awsemu describe arn:aws:acm:us-east-1:000000000000:certificate/ID
```

Seeds, `overview`, `describe` (also `awsemu ui` and `watch`) and shell completion; no commands. `certificates:` in a [seed](seeds.md) requests a certificate for each domain that has none (`domain`, `alternative_names`, DNS validation); imported certificates and private keys are never part of a seed.

What the emulator does (checked on emulator 1.0.1024, with boto3 1.44.15): `RequestCertificate` with DNS validation answers an ARN (`arn:aws:acm:us-east-1:000000000000:certificate/UUID`) and the certificate is `PENDING_VALIDATION` with a `ResourceRecord` per name (a `_hash.domain.` CNAME to `...acm-validations.aws.`). **It is never issued**: about 3 s later `DescribeCertificate` said `FAILED` with `FailureReason` `ADDITIONAL_VERIFICATION_REQUIRED` (the first name failed; the alternative name was still pending), so code that waits for `ISSUED` (`certificate_validated` waiter, Terraform's `aws_acm_certificate_validation`) can't finish with a requested certificate. `ImportCertificate` with a self-signed RSA-2048 certificate and key is `ISSUED` at once (`Type` `IMPORTED`, the domain taken from the subject), so use that when a listener or distribution needs an issued certificate. `AddTagsToCertificate`, `ListTagsForCertificate`, `ListCertificates` and `DeleteCertificate` work; two requests for the same domain make two certificates.

## Route 53

```bash
awsemu overview -s route53                                        # zone names (the zone id when a public and a private zone share one)
awsemu describe arn:aws:route53:::hostedzone/Z0123456789ABC       # the zone with its record sets
```

Seeds, `overview`, `describe` (also `awsemu ui` and `watch`) and shell completion; no commands. `hosted_zones:` in a [seed](seeds.md) creates zones (public, or private in a VPC) and upserts their records; it never deletes.

What the emulator does (checked on emulator 1.0.1024): `CreateHostedZone` answers `ZONE-ID`, a delegation set of four name servers, and every zone starts with its apex `NS` and `SOA` records. A private zone without a VPC is refused (`InvalidInput`), with a `VPC` it works (the VPC must be named: `VPCId` and `VPCRegion`). The same `CallerReference` twice is `HostedZoneAlreadyExists`, but two zones may share a name (what you get when the reference differs, so seeds match by name first). `ChangeResourceRecordSets` took `UPSERT` of `A` (several values), `CNAME`, `TXT` and an alias `A` (`AliasTarget`), and `ListResourceRecordSets` returns them with names lower case and with a final dot (`*` as `\052`); the change is `PENDING` and `INSYNC` a few seconds later. **Nothing answers DNS queries**: a query for a record to UDP ports 53, 5353 and the emulator's own port got no answer, so the zones are a record of what you created, for code that reads or writes Route 53 (validation records, service discovery lookups through the API), not a name server for your machine.

## CloudWatch alarms

```bash
awsemu overview -s cloudwatch                                     # alarm names (metric and composite)
awsemu describe arn:aws:cloudwatch:us-east-1:000000000000:alarm:slow-checkout
```

Seeds, `overview`, `describe` (also `awsemu ui` and `watch`) and shell completion; no commands. `alarms:` in a [seed](seeds.md) creates metric alarms (and replaces one when it differs); composite alarms and dashboards aren't in seeds. Metric data is yours to put: `awsemu call cloudwatch PutMetricData ...` or boto3.

What the emulator does (checked on emulator 1.0.1024): `PutMetricData` then `ListMetrics`, `GetMetricStatistics` (`Average`, `Sum`, `Maximum` per period) and `GetMetricData` (values, newest first) give the data back. A new alarm is `INSUFFICIENT_DATA` (`Unchecked: Initial alarm creation`), and **the emulator evaluates alarms** against the data: within seconds (under 8 s on 1.0.1024, about 30 s on 1.0.1031) an alarm whose average was above its threshold went to `ALARM` and one below it to `OK`, each with a `StateReason` that names the datapoints, and `DescribeAlarmHistory` records the change and `Successfully executed action arn:aws:sns:...` for each action. `SetAlarmState` also works and executes the actions. Whether the SNS topic delivers is **not confirmed**: a queue subscribed to it received nothing (not even from a direct `Publish`; the queue had no policy allowing SNS, which the emulator may check), so test the delivery yourself. `PutCompositeAlarm` works (the composite was `ALARM` at once), and `DescribeAlarms` lists composite alarms only when you ask for `AlarmTypes` (awsemu does). `PutDashboard`, `ListDashboards` and `GetDashboard` work (`arn:aws:cloudwatch::000000000000:dashboard/NAME`).

## X-Ray

```bash
awsemu overview -s xray                                           # group names, and rule:NAME for sampling rules
awsemu describe arn:aws:xray:us-east-1:000000000000:sampling-rule/shop-checkout
awsemu describe arn:aws:xray:us-east-1:000000000000:group/web/ID
```

Seeds, `overview`, `describe` (also `awsemu ui` and `watch`) and shell completion; no commands. `sampling_rules:` in a [seed](seeds.md) creates sampling rules and updates the ones that differ; groups are listed and described but aren't in seeds (a service has one seed section), and traces are never part of a seed. The `Default` group and rule exist in every account, so `overview` leaves them out (`describe` still shows them), and a seed never touches the `Default` rule unless it names it.

What the emulator does (checked on emulator 1.0.1031, with botocore 1.44.15 and 1.44.18, which use the same protocol, `rest-json`): `PutTraceSegments` took segment documents and `GetTraceSummaries`, `BatchGetTraces` and `GetServiceGraph` gave them back (summary, segments and a graph with the services) within the 3 s I waited. `CreateGroup` needs a `FilterExpression` (empty is `InvalidRequestException`), a second group with the same name is refused, `UpdateGroup` changes the filter and `DeleteGroup` of a missing group is `InvalidRequestException` (not `ResourceNotFound`). `CreateSamplingRule` takes the rule with `Version` 1, a duplicate is `InvalidRequestException` and `UpdateSamplingRule` changes it in place. `PutEncryptionConfig` answers `UPDATING`, and `GetEncryptionConfig` keeps saying `UPDATING`. **There is no X-Ray daemon**: nothing listens on UDP 2000 (the container has no UDP socket at all), so an SDK that sends segments to the daemon loses them; call `PutTraceSegments` (the `aws-xray-sdk` can't reach the emulator over the daemon path).

## S3 Tables

```bash
awsemu overview -s s3tables                                       # the table bucket names
awsemu describe arn:aws:s3tables:us-east-1:000000000000:bucket/shop-lake            # namespaces and tables
awsemu describe arn:aws:s3tables:us-east-1:000000000000:bucket/shop-lake/table/ID   # one table
```

Seeds, `overview`, `describe` (also `awsemu ui` and `watch`) and shell completion; no commands. `table_buckets:` in a [seed](seeds.md) creates table buckets, their namespaces and Iceberg tables when missing; it never changes or deletes them, and **never has table data**.

What the emulator does (checked on emulator 1.0.1031): `CreateTableBucket` answers the ARN (`arn:aws:s3tables:us-east-1:000000000000:bucket/NAME`), a second bucket with the same name is `ConflictException` and a name with capitals or underscores `BadRequestException`. `CreateNamespace` and `CreateTable` (`format` `ICEBERG`) work, `ListTables` works with or without a namespace, and a table's ARN ends in a UUID (`.../bucket/NAME/table/UUID`). `CreateTable` takes `metadata.iceberg.schema`, but nothing gives the schema back (`GetTable` has only `metadataLocation` and `warehouseLocation`, both `s3://UUID--table-s3...`), so seeds don't take columns. **Nothing queries the tables**: Athena says `CATALOG_NOT_FOUND` for `s3tablescatalog/BUCKET`.

## S3 Vectors

```bash
awsemu overview -s s3vectors                                      # the vector bucket names
awsemu describe arn:aws:s3vectors:us-east-1:000000000000:bucket/shop-embeddings                 # with its indexes
awsemu describe arn:aws:s3vectors:us-east-1:000000000000:bucket/shop-embeddings/index/docs      # one index
```

Seeds, `overview`, `describe` (also `awsemu ui` and `watch`) and shell completion; no commands. `vector_buckets:` in a [seed](seeds.md) creates vector buckets and their indexes (`dimension`, `distance` `cosine` or `euclidean`, `data_type` `float32`) when missing. An index can't be changed once made, so an existing one that differs is reported `failed` (give it another name); nothing is deleted, and **vectors are never part of a seed, export or import**. Put them with boto3 (`put_vectors`).

What the emulator does (checked on emulator 1.0.1031): `CreateVectorBucket`, `CreateIndex` (`float32`, `cosine` and `euclidean`), `GetIndex` and `ListIndexes` work; a duplicate is `ConflictException` (also an index with other settings), a missing bucket or index `NotFoundException`, and a vector of another length than the index `ValidationException`. `PutVectors`, `ListVectors`, `GetVectors` (with `returnData` and `returnMetadata`), `QueryVectors` and `DeleteVectors` work, and **the search is real**: with `euclidean` and four points, `QueryVectors` returned the nearest first with the right distances (`returnDistance`), and `topK` and `returnMetadata` were respected. The index reports `indexMode` `ENHANCED` and AES256 encryption.

## Bedrock

No commands, seed sections or `overview` rows: the emulator answers the Bedrock APIs (`bedrock`, `bedrock-runtime`, `bedrock-agent`, `bedrock-agent-runtime`) with **canned responses**, since no model runs locally. Use it to test the code around the model, not what the model says. `awsemu check` says so for `bedrock-runtime`. A runnable example with a retry handler and its throttling tests is in [examples/bedrock](../examples/bedrock) (`pytest examples/bedrock`).

What the emulator answers (checked on emulator 1.0.1031; botocore 1.44.15 and 1.44.18 use the same protocol, `rest-json`, for all four services, so both work unchanged):

| API | Answer |
|---|---|
| `ListFoundationModels`, `GetFoundationModel` | A static catalogue of 123 models from 19 providers (Anthropic, Amazon, Meta, Mistral, Cohere, OpenAI, Stability AI…); `byProvider` filters. A retired model (`anthropic.claude-3-haiku-20240307-v1:0`, `amazon.titan-text-express-v1`) is `ResourceNotFoundException` ("reached the end of its life"); a made-up id `ValidationException`. |
| `ListInferenceProfiles` | 15 system profiles (`us.anthropic.claude-3-haiku-20240307-v1:0`…). Invoking with a `us.` profile id or a model ARN works. |
| `ListProvisionedModelThroughputs`, `ListCustomModels` | Empty. |
| `CreateGuardrail`, `ListGuardrails`, `DeleteGuardrail` | Work (`READY` at once, version `DRAFT`). |
| `ApplyGuardrail` | A word policy is applied: a blocked word gives `action: GUARDRAIL_INTERVENED`, the `blockedInputMessaging` text in `outputs`, and the word in `assessments`; clean text gives `NONE`. Unknown guardrail: `ValidationException`. |
| `Converse` | `output.message` (`role: assistant`, one `text` block), `stopReason: end_turn`, `usage` (`inputTokens` about one per word, `outputTokens`, `totalTokens`) and `metrics.latencyMs` (1 ms). |
| `ConverseStream` | A real event stream boto3 reads: `messageStart`, many `contentBlockDelta`, `contentBlockStop`, `messageStop`, then `metadata` with `usage` and `metrics`. |
| `InvokeModel` | The provider's native body: Claude (`type: message`, `content`, `stop_reason`, `usage`), Nova (`output.message`), Llama (`generation`, `prompt_token_count`), with the header `x-amzn-bedrock-performanceconfig-latency`. |
| `InvokeModelWithResponseStream` | Claude's events (`message_start`, `content_block_delta`, `message_stop` with `amazon-bedrock-invocationMetrics`) as `chunk.bytes`. |
| `CountTokens` | `inputTokens` (about one per word). |
| `Retrieve` / `RetrieveAndGenerate` | `retrievalResults: []`; `RetrieveAndGenerate` a canned `output.text`, no citations. A missing knowledge base is `ResourceNotFoundException`. |
| `InvokeInlineAgent` | A canned `chunk` that names the model and the turn. |
| `Rerank` | A tiny `relevanceScore` per source (8e-07 for one document); not a ranking you can rely on. |
| `CreateKnowledgeBase`, `ListKnowledgeBases` | Work (`CREATING`), with any role and storage configuration; nothing is ingested. |
| `CreateAgent` | **`AccessDeniedException`**: "Amazon Bedrock Agents is in Maintenance Mode. New agent creation is not available for accounts without prior service usage" (what AWS says to new accounts). `ListAgents` is always empty, `GetAgent`/`DeleteAgent` of any id `ResourceNotFoundException`, `CreateAgentAlias` `NotImplemented` (501), and `InvokeAgent` `ResourceNotFoundException`. |

The canned text is the same on every call for the same model and request: `No language model runs in this emulator. MODEL generated no text for this request. The request carried N message(s) and M input token(s).` It doesn't depend on what you asked, so don't assert on it beyond that. `maxTokens` cuts it (`stopReason: max_tokens`, `outputTokens` equal to the limit).

A request with `toolConfig` gets a `toolUse` block (`stopReason: tool_use`) calling the **first tool**, or the one `toolChoice: {"tool": {"name": ...}}` names, with every property filled by its type: a string with its own name (`{"city": "city"}`), a number `0`, a boolean `false`. The next turn, with a `toolResult`, gets text that echoes the result. So your tool loop runs, with arguments that are not meaningful.

A guardrail given to `Converse` (`guardrailConfig`) is applied to the prompt: a blocked word returns `stopReason: guardrail_intervened`, the guardrail's `blockedInputMessaging` as the text and zero usage.

Errors worth testing, which the emulator answers like Bedrock:

| Request | Error |
|---|---|
| unknown model id (`foo.bar`) | `ValidationException` 400 "The provided model identifier is invalid." |
| retired model | `ResourceNotFoundException` 404 |
| embeddings model through `InvokeModel` (`amazon.titan-embed-text-v2:0`) | **`ModelErrorException` 424**: "No model runs in Amazon Bedrock Runtime emulator, so it serves no embedding inference". The emulator never returns an embedding. |
| embeddings model through `Converse` | `ValidationException` "does not support the Converse API" |
| body that isn't JSON, or lacks `messages` | `ValidationException` "Malformed input request…" |
| first message not from the user, or none | `ValidationException` "A conversation must start with a user message" |
| unknown `guardrailConfig` | `ValidationException` |
| a very large prompt (about 400,000 words, or a 5 MB body; the 5 MB one took 2 s) | `ValidationException` "Input Tokens Exceeded" |

### What you can test

- **Request shapes**: model ids and ARNs, the message and content-block structure, `system`, `inferenceConfig`, `toolConfig`, images (any bytes are accepted), the provider's native `InvokeModel` body (Claude, Nova and Llama bodies are checked against the provider's schema: a missing `messages` or `prompt` is `ValidationException`). Record them with [`awsemu proxy start --bodies`](proxy.md) and look at what your code sent.
- **Response parsing**: the `output.message.content[0].text` path, `usage` and `stopReason` handling, `max_tokens` truncation, `toolUse` blocks and the tool loop, the stream events of `ConverseStream` and `InvokeModelWithResponseStream` (boto3's event stream works).
- **Error handling**: the errors in the table above, including a model that is retired and an embeddings call that fails.
- **Throttling, outages and latency**, with the [proxy's faults](proxy.md#fault-rules): the emulator never throttles by itself, so inject it. `throttle` answers Bedrock with its own `ThrottlingException` (429), and an explicit code works too:

  ```bash
  awsemu proxy start -d
  awsemu proxy faults add 'bedrock-runtime:Converse=ThrottlingException:429 x2'          # twice, then it works
  awsemu proxy faults add 'bedrock-runtime:InvokeModel=ModelNotReadyException:429 x1'
  awsemu proxy faults add 'bedrock-runtime:Converse=ServiceUnavailableException:503@20%'
  awsemu proxy faults add 'bedrock-runtime:ConverseStream=ModelTimeoutException:408'
  awsemu proxy faults add 'bedrock-runtime=latency:2s'                                  # a slow model
  awsemu exec --proxy -- python app.py
  awsemu proxy stop
  ```

  Any error code is accepted and written the way Bedrock does (give the status after the code: without one an unknown code is 400). boto3 (standard retry mode, as awsemu's clients use) retried `ThrottlingException`, `TooManyRequestsException`, `ServiceUnavailableException` (503), `InternalServerException` (500), `ModelNotReadyException` and a dropped connection (`reset`) and did not retry `ModelTimeoutException`, `ModelErrorException`, `ValidationException` or `AccessDeniedException`. A fault also works on the stream calls (the error arrives before the stream starts). In pytest, `aws_faults.add(...)` and `aws_faults.client("bedrock-runtime")` do the same (see the example).

### What you can't

- **Model quality**: no real answer, summary, translation, classification or code; the same canned text for every prompt and every model. Prompt engineering and evaluation can't be tried here.
- **Real tool use**: the tool called is always the first one (or the one `toolChoice` names), with placeholder arguments; the model never decides to answer with text instead, or to call two tools. Test your tool functions and loop, not the choice.
- **Embeddings and rerank**: `InvokeModel` on a Titan or Cohere embedding model fails (`ModelErrorException`), so a RAG pipeline needs its own fake embedder in tests; `Rerank` scores are not meaningful. Image, video and speech models were not tried.
- **Knowledge bases and agents**: `Retrieve` never finds anything (nothing is ingested), `RetrieveAndGenerate` has no citations, and agents can't be created, so `InvokeAgent` can't be run. Prompt flows, aliases and agent versions are not there.
- **Guardrail semantics**: only the word policy was tried (it works, in `ApplyGuardrail` and `Converse`); topics, content filters, PII and grounding checks were not and may not be evaluated.
- **Quotas and cost**: no tokens-per-minute quotas, no cross-region profile routing, no provisioned throughput, no billing (`awsemu proxy cost` doesn't price Bedrock). Only what you inject throttles.
- **Token counts** are a word count, not a tokenizer: don't size prompts against a real context window with them.
- `[resource]` fault rules (`bedrock-runtime[MODEL]`) don't match: the proxy's call log has no resource for Bedrock calls, because the model id travels in the URL path. Target the operation instead.

## AppSync

Score 88.4% (emulator v1.0.1024). Only the control plane is there: list GraphQL APIs and run a shaped GraphQL query against one. No real resolver or data plane runs locally.

```bash
awsemu appsync ls                              # GraphQL APIs and their ids
awsemu appsync ls --json
awsemu appsync query orders-api 'query { hello }'   # shaped answer, no real data
awsemu appsync query orders-api 'query { hello }' --vars '{"name": "Ana"}'
```

Seeds: `appsync_apis` creates APIs by name, never changes or deletes them:

```yaml
version: 1
appsync_apis:
  - name: orders-api
    authentication_type: API_KEY   # or AWS_IAM, OPENID_CONNECT
```

Schemas, resolvers and data sources are not in seeds yet; use `awsemu call appsync ...` for them.

**Not yet**: `awsemu appsync query` works (the emulator answers with a shaped response), but there's no real GraphQL engine. `api ws send` (WebSocket) isn't served yet.

## OpenSearch

Score: OpenSearch 83.8%, OpenSearch Serverless 97.6% (emulator v1.0.1024). Only the control plane: list domains and collections. The emulator may not serve the search data plane (index, search) — `awsemu search query` is not added until we know it does.

```bash
awsemu opensearch ls                       # domains and collections
awsemu opensearch ls --json
awsemu opensearch describe arn:aws:es:us-east-1:000000000000:domain/logs-domain
```

Seeds: `opensearch_domains` creates domains by name:

```yaml
version: 1
opensearch_domains:
  - name: logs-domain
    engine_version: '2.11'
```

**Not yet**: `awsemu search query` (waiting on the emulator's data plane).

## MSK (Kafka) and MSK Connect

Score: MSK 80.3%, MSK Connect 100% (emulator v1.0.1024). List clusters and connectors. The emulator may not run real brokers — `awsemu kafka produce/consume` is not added until we know bootstrap brokers are reachable.

```bash
awsemu msk ls                              # clusters and connectors
awsemu msk ls --json
awsemu msk describe arn:aws:kafka:us-east-1:000000000000:cluster/orders-cluster/abc123
```

Seeds: `msk_clusters` creates clusters by name:

```yaml
version: 1
msk_clusters:
  - name: orders-cluster
    kafka_version: '3.8'
    number_of_broker_nodes: 3
```

## IoT Core

Score: control plane 69.2%, data plane 96.2%, jobs 94.4% (emulator v1.0.1024). List things, policies and certificates, and publish to a topic on the data plane.

```bash
awsemu iot ls                              # things, policies and certificates
awsemu iot ls --json
awsemu iot publish sensor/temp '{"value": 23.5}' --qos 0
awsemu iot subscribe sensor/temp --follow   # not yet: needs a persistent MQTT session
```

Seeds: `iot_things` creates things by name:

```yaml
version: 1
iot_things:
  - name: sensor-1
    thing_type: temperature
    attributes: {location: warehouse, unit: celsius}
```

**Not yet**: `awsemu iot subscribe` (no persistent MQTT/WebSocket session in the emulator's current data plane).

## AI services: Polly, Comprehend, Rekognition, Textract, Translate

No real models run locally; the emulator answers with shaped responses. Use these to test request shapes, error handling and retries (with proxy faults), not real AI.

```bash
awsemu polly ls                            # voices
awsemu comprehend ls                       # entity recognizers
awsemu rekognition ls                      # collections
awsemu textract ls                         # no listable control-plane resources
awsemu translate ls                        # custom terminologies
```

Scores (emulator v1.0.1024): Polly 96.9%, Comprehend 81.0%, Rekognition 77.4%, Textract 66.7%, Translate 60.0%.

**Not yet**: seeds, commands beyond `ls` (only if there's demand), and no real model output. Document what each answers before adding commands.

---

## IAM Identity Center (sso-admin)

Score: SSO admin 92.1%, Identity Store 100% (emulator v1.0.1024). List instances and permission sets.

```bash
awsemu identity-center ls                              # instances
awsemu identity-center ls --json
```

Seeds: `sso_admin_instances` creates instances by name:

```yaml
version: 1
sso_admin_instances:
  - name: my-instance
```

**Not yet**: permission sets, users, groups, identity store operations.

---

## EMR

Score: EMR 90.2%, EMR Serverless 90.6% (emulator v1.0.1024). List clusters. EMR Serverless job runs are recorded but not executed.

```bash
awsemu emr ls                              # clusters
awsemu emr ls --json
```

Seeds: `emr_clusters` creates clusters by name:

```yaml
version: 1
emr_clusters:
  - name: analytics-cluster
    release_label: emr-7.0.0
    applications:
      - Spark
      - Hive
```

**Not yet**: EMR Serverless job runs, step management, instance groups configuration in seeds.

---

## Managed Flink (kinesisanalyticsv2)

Score: 96.9% (emulator v1.0.1024). List applications.

```bash
awsemu managed-flink ls                        # applications
awsemu managed-flink ls --json
```

Seeds: `managed_flink_applications` creates applications by name:

```yaml
version: 1
managed_flink_applications:
  - name: stream-processor
    runtime_environment: FLINK-1_18
```

**Not yet**: application configuration, run management, snapshots.

---

## DocumentDB Elastic

Score: 95.7% (emulator v1.0.1024). List elastic clusters.

```bash
awsemu documentdb-elastic ls                   # clusters
awsemu documentdb-elastic ls --json
```

Seeds: `documentdb_elastic_clusters` creates clusters by name:

```yaml
version: 1
documentdb_elastic_clusters:
  - name: elastic-cluster
    auth_type: PLAIN_TEXT
    shard_count: 2
```

**Not yet**: cluster scaling, backup/restore operations.

---

## SageMaker notebooks

Score: 85.1% (emulator v1.0.1024). List notebook instances.

```bash
awsemu sagemaker ls                            # notebook instances
awsemu sagemaker ls --json
```

Seeds: `sagemaker_notebooks` creates notebook instances by name:

```yaml
version: 1
sagemaker_notebooks:
  - name: my-notebook
    instance_type: ml.t3.medium
    role_arn: arn:aws:iam::000000000000:role/SageMakerRole
```

**Not yet**: models, endpoints, training jobs, processing jobs.

---

## EFS (Elastic File System)

Score: 94.9% (emulator v1.0.1024). List file systems.

```bash
awsemu efs ls                                  # file systems
awsemu efs ls --json
```

Seeds: `efs_file_systems` creates file systems by ID or creation token:

```yaml
version: 1
efs_file_systems:
  - file_system_id: fs-12345678
    performance_mode: generalPurpose
    encrypted: true
```

**Not yet**: mount targets, access points, replication, backup policies.

---

## GuardDuty

Score: 96.4% (emulator v1.0.1024). List detectors.

```bash
awsemu guardduty ls                            # detectors
awsemu guardduty ls --json
```

Seeds: `guardduty_detectors` creates detectors by ID:

```yaml
version: 1
guardduty_detectors:
  - detector_id: abc123
    enable: true
    finding_publishing_frequency: FIFTEEN_MINUTES
```

**Not yet**: findings, IP sets, threat intel sets, member accounts.

---

## Security Hub

Score: 82.8% (emulator v1.0.1024). Enable the hub and view its status.

```bash
awsemu securityhub ls                          # hub status
awsemu securityhub ls --json
```

Seeds: `securityhub_hub` enables the hub:

```yaml
version: 1
securityhub_hub:
  - enable: true
    control_finding_generator: SECURITY_CONTROL
    auto_enable_controls: true
```

**Not yet**: standards, findings, insights, member accounts, custom actions.

---

## CloudWatch Synthetics

Score: 87.1% (emulator v1.0.1024). List canaries.

```bash
awsemu synthetics ls                           # canaries
awsemu synthetics ls --json
```

Seeds: `synthetics_canaries` creates canaries by name:

```yaml
version: 1
synthetics_canaries:
  - name: heartbeat-check
    code: {s3_bucket: my-bucket, s3_key: canary.zip}
    execution_role_arn: arn:aws:iam::000000000000:role/CanaryRole
```

**Not yet**: canary runs, artifacts, runtime versions management.

---

## CloudWatch RUM (Real User Monitoring)

Score: 90.8% (emulator v1.0.1024). List app monitors.

```bash
awsemu rum ls                                  # app monitors
awsemu rum ls --json
```

Seeds: `rum_app_monitors` creates app monitors by name:

```yaml
version: 1
rum_app_monitors:
  - name: web-app-monitor
    domain: example.com
    app_monitor_configuration: {allow_cookies: true, enable_xray: false}
```

**Not yet**: app monitor metrics, events, custom events.

---

## Budgets

Score: 94.4% (emulator v1.0.1024). List budgets.

```bash
awsemu budgets ls                              # budgets
awsemu budgets ls --json
```

Seeds: `budgets_budgets` creates budgets by name:

```yaml
version: 1
budgets_budgets:
  - name: monthly-cost-budget
    budget_limit: {amount: "1000", unit: USD}
    time_unit: MONTHLY
    budget_type: COST
    cost_filters: {Service: [Amazon EC2, Amazon S3]}
```

**Not yet**: budget actions, notifications, subscribers.

---

## Network Firewall

Score: 88.1% (emulator v1.0.1024). List firewalls.

```bash
awsemu network-firewall ls                     # firewalls
awsemu network-firewall ls --json
```

Seeds: `network_firewall_firewalls` creates firewalls by name:

```yaml
version: 1
network_firewall_firewalls:
  - name: my-firewall
    firewall_policy_arn: arn:aws:network-firewall:us-east-1:000000000000:firewall-policy/my-policy
    vpc_id: vpc-12345
```

**Not yet**: firewall policies, rule groups, logging configuration, TLS inspection.

---

## Application Auto Scaling

Score: 98.6% (emulator v1.0.1024). List scalable targets.

```bash
awsemu application-auto-scaling ls             # scalable targets
awsemu application-auto-scaling ls --json
```

Seeds: `application_auto_scaling_scalable_targets` creates scalable targets by resource ID:

```yaml
version: 1
application_auto_scaling_scalable_targets:
  - service_namespace: dynamodb
    resource_id: table/my-table
    scalable_dimension: dynamodb:table:ReadCapacityUnits
    min_capacity: 5
    max_capacity: 100
```

**Not yet**: scaling policies, scheduled actions, predictive scaling.

---

## Transfer Family (SFTP/FTPS)

Score: 81.4% (emulator v1.0.1024). List servers.

```bash
awsemu transfer-family ls                      # servers
awsemu transfer-family ls --json
```

Seeds: `transfer_family_servers` creates servers by ID:

```yaml
version: 1
transfer_family_servers:
  - server_id: my-server
    domain: S3
    endpoint_type: PUBLIC
    protocols: [SFTP]
```

**Not yet**: users, connectors, workflows, custom hostnames, certificates.

---

## DAX

Score: 92.6% (emulator v1.0.1024). List clusters.

```bash
awsemu dax ls                                  # clusters
awsemu dax ls --json
```

Seeds: `dax_clusters` creates clusters by name:

```yaml
version: 1
dax_clusters:
  - name: dax-cluster
    node_type: dax.r5.large
    replication_factor: 3
```

**Not yet**: parameter groups, subnet groups, events, tags.

---

## IAM Access Analyzer

Score: 85.7% (emulator v1.0.1024). List analyzers.

```bash
awsemu iam-access-analyzer ls                  # analyzers
awsemu iam-access-analyzer ls --json
```

Seeds: `iam_access_analyzers` creates analyzers by name:

```yaml
version: 1
iam_access_analyzers:
  - name: my-analyzer
    type: ACCOUNT
```

**Not yet**: findings, archive rules, access preview.

---

## Price List API

Score: 92.7% (emulator v1.0.1024). List service codes and products (no listable control-plane resources).

```bash
awsemu price-list-api ls                       # service codes
awsemu price-list-api ls --json
```

**Not yet**: describe services, get products with filters.

---

## Resource Explorer

Score: 92.6% (emulator v1.0.1024). List indexes.

```bash
awsemu resource-explorer ls                    # indexes
awsemu resource-explorer ls --json
```

Seeds: `resource_explorer_indexes` creates indexes by name:

```yaml
version: 1
resource_explorer_indexes:
  - name: my-index
    type: LOCAL
```

**Not yet**: views, search queries, index types.

---

## Organizations

Score: SSO OIDC 90.9% (emulator v1.0.1024). List accounts.

```bash
awsemu organizations ls                        # accounts
awsemu organizations ls --json
```

Seeds: `organizations_accounts` creates accounts by name:

```yaml
version: 1
organizations_accounts:
  - name: prod-account
    email: prod@example.com
    role_name: OrganizationAccountAccessRole
```

**Not yet**: OUs, policies, invitations, handshakes, trusted access.

---

## ECR Public

Score: 95.1% (emulator v1.0.1024). List public repositories.

```bash
awsemu ecr-public ls                           # repositories
awsemu ecr-public ls --json
```

Seeds: `ecr_public_repositories` creates repositories by name:

```yaml
version: 1
ecr_public_repositories:
  - name: my-public-repo
    image_tag_mutability: MUTABLE
```

**Not yet**: catalog data, pull-through cache, replication.

---

## Signer

Score: 91.8% (emulator v1.0.1024). List signing profiles.

```bash
awsemu signer ls                               # signing profiles
awsemu signer ls --json
```

Seeds: `signer_signing_profiles` creates profiles by name:

```yaml
version: 1
signer_signing_profiles:
  - name: my-profile
    platform: AWSLambda-SHA384-ECDSA
```

**Not yet**: signing jobs, certificates, permissions.

---

## IAM Roles Anywhere

Score: 97.2% (emulator v1.0.1024). List trust profiles.

```bash
awsemu iam-roles-anywhere ls                   # trust profiles
awsemu iam-roles-anywhere ls --json
```

Seeds: `iam_roles_anywhere_profiles` creates profiles by name:

```yaml
version: 1
iam_roles_anywhere_profiles:
  - name: my-profile
    role_arn: arn:aws:iam::000000000000:role/MyRole
    trust_arn: arn:aws:rolesanywhere:us-east-1:000000000000:trust-anchor/abc123
```

**Not yet**: CRLs, trust anchors, sessions.

---

## Image Builder

Score: 88.9% (emulator v1.0.1024). List image pipelines.

```bash
awsemu image-builder ls                        # image pipelines
awsemu image-builder ls --json
```

Seeds: `imagebuilder_pipelines` creates pipelines by name:

```yaml
version: 1
imagebuilder_pipelines:
  - name: my-pipeline
    image_recipe_arn: arn:aws:imagebuilder:us-east-1:000000000000:image-recipe/my-recipe
    infrastructure_configuration_arn: arn:aws:imagebuilder:us-east-1:000000000000:infrastructure-configuration/my-infra
```

**Not yet**: image recipes, components, distribution settings, lifecycle policies.

---

## Lightsail

Score: 89.2% (emulator v1.0.1024). List instances.

```bash
awsemu lightsail ls                            # instances
awsemu lightsail ls --json
```

Seeds: `lightsail_instances` creates instances by name:

```yaml
version: 1
lightsail_instances:
  - name: my-instance
    blueprint_id: amazon_linux_2
    bundle_id: nano_2_0
    availability_zone: us-east-1a
```

**Not yet**: static IPs, disks, snapshots, load balancers, databases, containers.

---

## Amplify

Score: 83.3% (emulator v1.0.1024). List apps.

```bash
awsemu amplify ls                              # apps
awsemu amplify ls --json
```

Seeds: `amplify_apps` creates apps by name:

```yaml
version: 1
amplify_apps:
  - name: my-app
    repository: https://github.com/user/repo
    access_token: ghp_xxx
    build_spec: 'version: 1\nfrontend:\n  phases:\n    build:\n      commands:\n      - npm run build'
```

**Not yet**: branches, deployments, domain associations, webhooks, environment variables.

---

## Serverless Application Repository

Score: 71.4% (emulator v1.0.1024). List applications.

```bash
awsemu serverless-application-repository ls    # applications
awsemu serverless-application-repository ls --json
```

Seeds: `serverless_application_repository_applications` creates apps by name:

```yaml
version: 1
serverless_application_repository_applications:
  - name: my-serverless-app
```

**Not yet**: application versions, deployments, policy management.

---

## SWF (Simple Workflow)

Score: 94.7% (emulator v1.0.1024). List domains.

```bash
awsemu swf ls                                  # domains
awsemu swf ls --json
```

Seeds: `swf_domains` creates domains by name:

```yaml
version: 1
swf_domains:
  - name: my-domain
```

**Not yet**: workflows, activities, tasks, execution history.

---

## Location Service

Score: places 96.3%, routes 86.5%, maps 64.3% (emulator v1.0.1024). List place indexes.

```bash
awsemu location-service ls                     # place indexes
awsemu location-service ls --json
```

Seeds: `location_service_place_indexes` creates place indexes by name:

```yaml
version: 1
location_service_place_indexes:
  - name: my-place-index
```

**Not yet**: place search, geofences, route calculation, maps.

---

## Transcribe

Score: 91.2% (emulator v1.0.1024). List transcription jobs.

```bash
awsemu transcribe ls                           # transcription jobs
awsemu transcribe ls --json
```

Seeds: `transcribe_transcription_jobs` creates jobs by name:

```yaml
version: 1
transcribe_transcription_jobs:
  - name: my-job
    media: {MediaFileUri: s3://bucket/audio.mp3}
    language_code: en-US
```

**Not yet**: streaming transcription, custom vocabularies, language models, call analytics.

---

## SageMaker Runtime

Score: 90.4% (emulator v1.0.1024). List inference endpoints.

```bash
awsemu sagemaker-runtime ls                    # endpoints
awsemu sagemaker-runtime ls --json
```

Seeds: `sagemaker_runtime_endpoints` creates endpoints by name:

```yaml
version: 1
sagemaker_runtime_endpoints:
  - name: my-endpoint
    endpoint_config_name: my-config
```

**Not yet**: models, endpoint configs, batch transform, notebooks.

---

## Personalize Runtime

Score: 100% (emulator v1.0.1024). List campaigns.

```bash
awsemu personalize-runtime ls                  # campaigns
awsemu personalize-runtime ls --json
```

Seeds: `personalize_runtime_campaigns` creates campaigns by name:

```yaml
version: 1
personalize_runtime_campaigns:
  - name: my-campaign
    solution_version_arn: arn:aws:personalize:us-east-1:000000000000:solution/my-solution/version/1
    min_provisioned_tps: 1
```

**Not yet**: dataset groups, schemas, filters, recommenders.

---

## Bedrock Data Automation

Score: 100% (emulator v1.0.1024). List projects.

```bash
awsemu bedrock-data-automation ls              # projects
awsemu bedrock-data-automation ls --json
```

Seeds: `bedrock_data_automation_projects` creates projects by name:

```yaml
version: 1
bedrock_data_automation_projects:
  - name: my-project
```

**Not yet**: blueprints, configurations, output formats.

---

## Bedrock AgentCore

Score: control 83.6%, runtime 75.0% (emulator v1.0.1024). List agent runtimes.

```bash
awsemu bedrock-agentcore ls                    # agent runtimes
awsemu bedrock-agentcore ls --json
```

Seeds: `bedrock_agentcore_agent_runtimes` creates agent runtimes by name:

```yaml
version: 1
bedrock_agentcore_agent_runtimes:
  - name: my-agent-runtime
```

**Not yet**: agent creation, invoke, memory, tools, observability.

---

## IoT SiteWise

Score: 99.1% (emulator v1.0.1024). List assets.

```bash
awsemu iot-sitewise ls                         # assets
awsemu iot-sitewise ls --json
```

Seeds: `iot_sitewise_assets` creates assets by name:

```yaml
version: 1
iot_sitewise_assets:
  - name: wind-turbine-1
    asset_model_id: model-123
```

**Not yet**: asset models, portals, projects, time series, gateways.

---

## Greengrass v2

Score: 97.5% (emulator v1.0.1024). List core devices.

```bash
awsemu greengrass-v2 ls                        # core devices
awsemu greengrass-v2 ls --json
```

Seeds: `greengrass_v2_core_devices` creates core devices by name:

```yaml
version: 1
greengrass_v2_core_devices:
  - name: core-device-1
    thing_group_name: my-group
```

**Not yet**: components, deployments, logging, local secret manager.

---

## IoT TwinMaker

Score: 100% (emulator v1.0.1024). List workspaces.

```bash
awsemu iot-twinmaker ls                        # workspaces
awsemu iot-twinmaker ls --json
```

Seeds: `iot_twinmaker_workspaces` creates workspaces by name:

```yaml
version: 1
iot_twinmaker_workspaces:
  - name: my-workspace
```

**Not yet**: entities, components, scenes, sync jobs.

---

## EventBridge V2

Score: 87.5% (emulator v1.0.1024). List event buses.

```bash
awsemu eventbridge-v2 ls                       # event buses
awsemu eventbridge-v2 ls --json
```

Seeds: `eventbridge_v2_event_buses` creates event buses by name:

```yaml
version: 1
eventbridge_v2_event_buses:
  - name: my-bus
```

**Not yet**: rules, replay, archive, partner event sources.

---

## End User Messaging (SMS and Voice)

Score: 85.5% (emulator v1.0.1024). List origination numbers.

```bash
awsemu end-user-messaging ls                   # origination numbers
awsemu end-user-messaging ls --json
```

Seeds: `end_user_messaging_origination_numbers` creates numbers by ID:

```yaml
version: 1
end_user_messaging_origination_numbers:
  - origination_number: +15551234567
    iso_country_code: US
    number_type: LONG_CODE
```

**Not yet**: phone number pools, registration, messaging, voice, MMS.

---

## Any resource by its ARN

```bash
awsemu describe arn:aws:dynamodb:us-east-1:000000000000:table/users
awsemu describe arn:aws:sqs:us-east-1:000000000000:jobs
awsemu describe arn:aws:s3:::photos/cat.jpg
awsemu describe arn:aws:states:us-east-1:000000000000:execution:greeter:awsemu-1a2b3c
```

Works with ARNs of S3, SQS, DynamoDB, SNS (topics and subscriptions), Lambda, Secrets Manager, KMS (keys and aliases), SES (identities), Firehose (delivery streams), CloudFormation (stacks), ECR (repositories), ECS (clusters), RDS (instances and clusters), ElastiCache (clusters, replication groups and serverless caches), AppConfig (applications, environments and profiles), SSM, Kinesis, EventBridge (rules, buses, schedules and pipes), Step Functions (state machines and executions), CloudWatch Logs and IAM (roles, users and policies). The output is JSON.

## Any operation: `awsemu call`

```bash
awsemu call s3 list-buckets
awsemu call sqs SendMessage -p QueueUrl=https://127.0.0.1:9297/000000000000/jobs -p MessageBody=hi
awsemu call s3 put-object -p Bucket=photos -p Key=cat.jpg -p Body=@cat.jpg
awsemu call s3 get-object -p Bucket=photos -p Key=cat.jpg --out cat-copy.jpg
awsemu call dynamodb query --params @query.json --query 'Items[].id.S'
awsemu call logs describe-log-groups --paginate
awsemu call ssm               # the operations of a service
awsemu call                   # the services
```

Any operation of any service, through boto3: for the services without their own commands, and on machines without the AWS CLI. The operation can be written as the API reference does (`ListBuckets`), as boto3 does (`list_buckets`) or as the AWS CLI does (`list-buckets`), and a typo gets suggestions. The parameters use the API's names:

- `--params` takes the whole request as JSON, `@file.json`, or `-` for stdin;
- `-p Key=value` adds one; the value is read as JSON when it parses (`-p MaxKeys=10`, `-p Enabled=true`, `-p 'Tags=[…]'`) and as text otherwise, and `-p Body=@file` reads a file's bytes.

The response is printed as JSON, without `ResponseMetadata` (`--metadata` keeps it). `--query` keeps part of it, with JMESPath like the AWS CLI's `--query`, and a single string is printed bare, for scripts. `--paginate` follows every page and joins the lists. A streaming body (S3 `GetObject`) is printed if it's text, or written with `--out FILE`. An error from the service exits with 1 and shows its code and message; a missing or wrong parameter exits with 2 and links to the operation's reference.

## Emulator settings

```bash
awsemu config show                 # contents of ~/.aws/emulator/config.toml (or $EMULATOR_CONFIG)
awsemu config telemetry            # current setting
awsemu config telemetry off        # [telemetry] enabled = false
awsemu config path
```

`awsemu` edits the file without losing your comments or other settings.
