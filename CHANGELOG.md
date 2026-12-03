# Changelog

## 0.15.6 — 2026-12-03

### Added

- **Bedrock, documented** (no new commands): docs/services.md says what the emulator (1.0.1031) answers to `bedrock`, `bedrock-runtime`, `bedrock-agent` and `bedrock-agent-runtime`, what you can test with it and what you can't. No model runs, so answers are canned: `Converse`, `ConverseStream`, `InvokeModel` (Claude, Nova, Llama), `InvokeModelWithResponseStream` and `CountTokens` return a fixed text with a real shape and usage; `toolConfig` gets a `toolUse` with placeholder arguments; guardrail word policies are applied; embeddings fail with `ModelErrorException`; `CreateAgent` is `AccessDeniedException`, `Retrieve` finds nothing. Throttling and outages come from the proxy: the page has the `awsemu proxy faults add` commands (use `ThrottlingException:429`, since `throttle` sends `TooManyRequestsException`). New runnable example `examples/bedrock` (Converse with a retry handler, tested with `aws_faults`), and `awsemu check` now has a note for `bedrock-runtime` (`check --json` `note`). botocore 1.44.15 and 1.44.18 use the same protocol (`rest-json`) for the four Bedrock services, which the emulator accepts.

### Fixed

- The proxy's `throttle` fault answered every rest-json service with `TooManyRequestsException`; it now uses the throttling error the service's botocore model defines (`ThrottlingException` for Bedrock and 161 other services, `TooManyRequestsException` for Lambda, S3 Vectors and the rest), so SDK retry code sees what AWS sends.

### Changed

- docs/services.md links to the fidelity tests and `awsemu fidelity SERVICE` for each service's current score, and no longer lists a fixed set of services under `overview`; v0.15 is complete.

## 0.15.5 — 2026-12-03

### Added

- **ACM, Route 53 and CloudWatch alarms**: seed sections and `overview`, `ui`, `watch`, `describe ARN` (`certificate/ID`, `hostedzone/ID`, `alarm:NAME`) and shell completion, no new commands. `certificates:` (`{domain, alternative_names, validation: DNS}`; requested when no certificate has the domain, otherwise `unchanged`; never deleted, imported certificates and private keys never in a seed, export or import), `hosted_zones:` (`{name, private, vpc, records: [{name, type, ttl, values}]}`; zones matched by name and public or private, created when missing, only the records that differ upserted in one batch, never deleted, apex NS and SOA left alone; export keeps records and notes aliases, import keeps public zones) and `alarms:` (`{name, namespace, metric, dimensions, statistic, period, evaluation_periods, threshold, comparison, actions: [{topic: NAME}|{arn}], description}`; `PutMetricAlarm` when missing or different, `unchanged` otherwise, never deleted; export and import leave out composite, metric math and percentile alarms and, on import, actions to topics that weren't imported). The proxy log names the certificate, zone and alarm of each call, so `iam policy` scopes them. Checked on emulator 1.0.1024: a requested certificate goes from `PENDING_VALIDATION` to `FAILED` in about 3 s and is never issued, an imported one is `ISSUED` at once; Route 53 stores zones and records but answers no DNS queries; CloudWatch returns the metrics put and evaluates alarms (a breach turns an alarm to `ALARM` within seconds), and records executing the SNS action without a confirmed delivery. Details in docs/services.md.
- **X-Ray, S3 Tables and S3 Vectors**: seed sections and `overview`, `ui`, `watch`, `describe ARN` (`group/NAME/ID`, `sampling-rule/NAME`, `bucket/NAME`, `bucket/NAME/table/ID`, `bucket/NAME/index/INDEX`) and shell completion, no new commands. `sampling_rules:` (`{name, priority, fixed_rate, reservoir_size, service_name, service_type, host, http_method, url_path, resource_arn}`; created, `updated` in place when anything differs, never deleted, the `Default` rule untouched unless named; groups are listed and described but not in seeds, since a service has one seed section; `overview` leaves out the `Default` group and rule), `table_buckets:` (`{name, namespaces: [{name, tables: [{name, format: ICEBERG}]}]}`; created when missing, never changed or deleted, never table data or columns) and `vector_buckets:` (`{name, indexes: [{name, dimension, distance: cosine|euclidean, data_type: float32}]}`; an existing index whose dimension, distance or type differs is `failed`, never vectors). All three are in `seed export`, snapshots and `seed import --profile` (read-only; names and settings, never traces, table data or vectors). `iam policy` scopes S3 Tables calls whose URL has the bucket's ARN; S3 Vectors and X-Ray calls keep `Resource: "*"` because their resource names travel in the body, which the proxy doesn't read for REST JSON. Checked on emulator 1.0.1031 (botocore 1.44.15 and 1.44.18 use the same `rest-json` protocol for all three): trace segments come back in summaries, batches and the service graph, there is no X-Ray daemon (no UDP socket), Athena can't query S3 tables (`CATALOG_NOT_FOUND`), and S3 Vectors search is real (`QueryVectors` returns the nearest vectors first). Details in docs/services.md.

### Fixed

- Real-emulator tests on emulator 1.0.1031: its `AWS::Events::Archive` handler fails (the stack rolls back), and it evaluates CloudWatch alarms more slowly (about 30 s); docs/services.md records both.

## 0.15.4 — 2026-12-02

### Added

- **RDS and ElastiCache** (listing only): DB instances and clusters (`cluster:NAME`), and cache clusters, `replicationgroup:NAME` and `serverlesscache:NAME` in `overview`, `ui`, `watch`, `describe ARN` and shell completion; no commands or seed sections until the emulator's scores improve. `awsemu check` now says what doesn't work in `rds`, `rds-data` and `elasticache` (emulator 1.0.961: real servers listen, but not outside `--docker`; memcached is a record only; the Data API runs real SQL), and `check --json` has `note` on those services.
- **Athena and Glue**: `glue_databases:` in seeds (`{name, description, tables: [{name, location: s3://..., format: csv|json|parquet, header, columns: {name: type}, partitions: {name: type}}]}`; created when missing, a table updated when its location, format, header, columns or partition keys differ, never deleted, never data; also in `seed export`, snapshots and `seed import --profile`, which skips tables that aren't csv, json or parquet with a note), `awsemu glue ls [--json]`, and `awsemu athena query SQL [--database DB] [--workgroup WG] [--output s3://...] [--file PATH|-] [--timeout S] [--json|--csv]`: runs the statement, waits for it and prints the result as a table, JSON (`columns` with Athena's types and `rows` by column name) or CSV; a failed query exits 1 with Athena's reason. The emulator (1.0.961) really runs the SQL over the S3 objects of CSV and JSON tables. Glue databases and Athena workgroups are in `overview`, `ui`, `watch`, `describe` and completion, and the proxy log names their databases and workgroups so `iam policy` can scope them.
- **ECR and ECS**: `repositories:` in seeds (`{name, scan_on_push, tag_mutability, lifecycle_policy}`; created when missing, scanning, tag mutability and lifecycle policy updated only for the fields the seed gives and only when they differ, never deleted, never images), `awsemu ecr ls [--json]` (repository, URI, image count, tags), `awsemu ecr login [--print]` (logs Docker in to the emulator's registry: the token goes to `docker login --password-stdin` through stdin; when Docker can't trust the certificate it prints the `certs.d` or `insecure-registries` steps; `--print` prints the password instead) and `awsemu ecs ls [--cluster C] [--json]` (clusters with their services, desired, running and pending counts and task definition; with `--cluster` also its tasks). Repositories and clusters appear in `overview`, `watch`, `awsemu ui`, `describe` (`repository/NAME` and `cluster/NAME` ARNs), shell completion and `awsemu iam policy`, and the proxy names the repository or cluster of each call. `seed export`, snapshots and `seed import --profile` keep repositories (never images). No ECS seed section: services and task definitions belong in infrastructure code. Checked on emulator 1.0.961: the emulator serves a read-only Docker registry at the token's proxy endpoint (`https://127.0.0.1:PORT`), so login and `docker pull` of images put through the ECR API work (127.0.0.1 needs no certificate setup), but `docker push` of new layers is refused; ECS stores clusters, task definitions and services but never runs a container (tasks stay `PENDING`).
- **CloudFormation**: `awsemu stack deploy TEMPLATE [--name NAME] [--param KEY=VALUE]` creates or updates a stack from a YAML or JSON template through a change set (all IAM and macro capabilities on; a rolled-back stack is deleted first; no changes is reported and nothing is executed), prints the events as they happen, then looks for each resource in its own service (SQS, SNS, S3, DynamoDB, Lambda, IAM roles, SSM, Secrets Manager, Kinesis, EventBridge rules and archives, Step Functions, log groups, KMS, CloudTrail trails) and says which are missing: the emulator can report `CREATE_COMPLETE` without creating a resource. Exits 1 if the stack fails or a resource is missing. Also `stack ls`, `stack events NAME [--follow]` (`--json` prints one object per line), `stack outputs NAME` and `stack rm NAME`, all with `--json` and schemas; stacks appear in `overview`, `watch -s stacks`, `awsemu ui`, `describe` and shell completion. `awsemu check` warns about CloudFormation types the emulator reports as created without creating them (`AWS::SES::Template`, `AWS::CloudTrail::Trail`, `AWS::CloudTrail::EventDataStore`, `AWS::Events::Archive`, `AWS::Kinesis::StreamConsumer`, `AWS::Lambda::Url`, measured on emulator 1.0.961; `check --json` marks them with `known_gap`). There is no `stacks:` seed section: seeds are still the recommended way to create state.
- **Athena with botocore 1.44.18+**: that release moved Athena to the `rest-json` protocol, which the emulator (up to 1.0.1024) rejects; awsemu's emulator clients load the `json` Athena model awsemu ships, so `athena query` keeps working. docs/services.md says how to do the same in your own code (`AWS_DATA_PATH`).

## 0.15.3 — 2026-12-02

### Added

- **Firehose**: `delivery_streams:` in seeds (`{name, source, s3: {bucket, prefix, buffer_seconds, buffer_mb, compression}, role}`; S3 destinations only; `source: {stream: NAME}` reads a Kinesis stream; created with a role awsemu makes (or `role:`) and waits for `ACTIVE`; an existing stream gets `UpdateDestination` when the bucket, prefix, buffering, compression or given role differ; a changed source fails the entry; never deleted), `awsemu firehose ls [--json]` and `awsemu firehose put STREAM [DATA] [--file FILE] [--json]` (one record, or a record per line of a file in batches of 500; exits 1 and says which records failed), and delivery streams in `overview`, `ui`, `watch`, `describe` (`deliverystream/NAME` ARNs), completion and `awsemu iam policy`. `awsemu proxy cost` prices ingestion ($0.029 per GB in 5 KB steps). `seed export`, snapshots and `seed import --profile` keep S3 delivery streams (import: only those whose bucket and source were imported too; never roles). The emulator accepts them but doesn't write the records to S3.
- **AppConfig**: `appconfig:` in seeds (an application with `environments` and hosted `profiles`, each with `type` (`AWS.Freeform` or `AWS.AppConfig.FeatureFlags`), `content` (a mapping is sent as JSON, text as `text/plain`) and `content_type`; missing parts are created, a new hosted version is made only when the content or content type differs, and the latest version is deployed to every environment listed, through awsemu's own `awsemu-all-at-once` strategy because the predefined `AppConfig.AllAtOnce` bakes for 10 minutes and blocks further deployments; a profile whose type changed fails, since AppConfig can't change it; idempotent, never deletes), `awsemu appconfig ls [--json]` and `awsemu appconfig get APP ENV PROFILE [--json]` (what an app would read through the data plane: only deployed content; clear error when nothing is), and applications in `overview`, `ui`, `watch`, `describe` (`application/ID[/environment/ID|/configurationprofile/ID]` ARNs) and shell completion. `seed export`, snapshots and `seed import --profile` keep hosted profiles with their latest content (a note asks you to check it holds no secrets; profiles stored in S3, SSM or elsewhere are skipped). `awsemu proxy cost` prices `GetLatestConfiguration` calls ($0.20 per million).
- **SES**: `email_identities:` in seeds (`{name: noreply@example.com}` or a domain `{name: example.com}`; created when missing, `unchanged` otherwise, never deleted; the emulator verifies them a few seconds later without email or DNS), `awsemu ses identities [--json]` (identity, type, verification status), and SES identities in `overview`, `ui`, `watch`, `describe` (`identity/NAME` ARNs) and shell completion. `awsemu ses sent [--to ADDR] [--follow] [--body] [--json]` shows the mail your code sent (`SendEmail` and `SendRawEmail`, SES and SES v2): the emulator keeps no sent mail anywhere readable (`GetSendStatistics` only counts it), so it reads the proxy's calls log and only sees mail sent through a proxy started with `--bodies`. `awsemu proxy cost` prices sent mail ($0.10 per 1,000 emails). `seed export`, snapshots and `seed import --profile` keep the identity names. `proxy calls --follow` and `ses sent --follow` share one log tail (`proxy.tail_calls`).
- **EventBridge Scheduler and Pipes**: `schedules:` and `pipes:` in seeds (schedules by group and name with `expression`, `timezone`, `enabled`, `description`, `target` and `input`; pipes by name with `source`, `target`, `filter`, `enabled` and `description`; ends are `{queue|function|topic|stream|table|bus|arn: …}`; roles are created, or given with `role:`; applying is idempotent, creates a schedule's group, updates what differs, fails a pipe whose source changed, and never deletes), `awsemu events schedules [--group G] [--json]` and `awsemu events pipes [--json]`, and schedules and pipes in `overview`, `ui`, `watch`, `describe` (`schedule/GROUP/NAME` and `pipe/NAME` ARNs) and shell completion. `seed export`, snapshots and `seed import --profile` keep them (an import only the ones whose source and target it imported too, and never roles). On emulator 1.0.961 they are stored but a `rate()`/`at()` schedule didn't fire when tried, and an API Gateway REST stage named `v1` makes Pipes calls ambiguous (`seed export` then skips pipes with a note).
- **KMS**: `kms_keys:` in seeds (`{aliases, description, key_spec, key_usage, policy}`; a key is identified by its first alias, applying is idempotent, creates missing aliases, updates the description and policy only when they differ, fails an entry that would change `key_spec`/`key_usage`, and never deletes), `awsemu kms ls [--json]` (customer-managed keys with their aliases; AWS-managed keys and keys pending deletion are left out), and KMS keys in `overview`, `ui`, `watch`, `describe` (`key/ID` and `alias/NAME` ARNs) and shell completion. `seed export`, snapshots and `seed import --profile` keep aliases, descriptions, non-default specs and non-default key policies, never key material.

### Fixed

- `seed import --profile` failed on an EventBridge rule with targets (a wrong import inside the loop).

## 0.15.2 — 2026-12-02

### Added

- **Cognito user pools (part 1)**: `awsemu cognito pool create NAME [--client NAME]` (a pool and one app client without secret), `cognito ls`, `cognito user add POOL EMAIL [--password PW] [--attr K=V]` (a confirmed user with a permanent password and no email; asks for the password, hidden, when you leave it out), `cognito users POOL` and `cognito token POOL USER [--password PW] [--client C] [--export] [--json]` (ID and access tokens through `ADMIN_USER_PASSWORD_AUTH`; `--export` prints `COGNITO_*_TOKEN` for `eval`; a pending challenge such as `NEW_PASSWORD_REQUIRED` is an error that names it). Pools show in `overview`, `ui`, `describe` and shell completion. Seeds, identity pools (`cognito credentials`) and a pytest fixture are still to come.
- **Cognito user pools (part 2)**: `user_pools:` in seeds (`{name, clients, users: [{email, password | password_env, attributes}], identity_pool}`; idempotent by name, never deletes, an existing user gets its password set again and reports `updated`; `seed export` and snapshots keep pools and clients but not users (their passwords can't be read); `seed import` leaves them out), `awsemu cognito credentials POOL USER [--password PW] [--client C] [--export] [--json]` (a user's token exchanged for temporary AWS credentials through the pool's identity pool, which `identity_pool: true` creates with an authenticated role), the pytest fixture `aws_cognito_user` (a factory returning a signed-in user) and a table in the services guide of which Lambda triggers the emulator invokes (checked on 1.0.961).

## 0.15.1 — 2026-12-01

### Added

- **API Gateway (part 1)**: `awsemu api ls` (REST, HTTP and WebSocket APIs with stages and invoke URLs, `--json`), `api routes API` (routes and their integrations, `--json`) and `api invoke API [STAGE] METHOD PATH [-d TEXT|@FILE] [-H 'K: V'] [--json]`, which calls a deployed stage through the emulator's `ID.execute-api.REGION.amazonaws.com` Host routing; exit code 1 on HTTP 400+. APIs show in `overview`, `ui`, `describe` and shell completion, and `proxy calls` names calls to a deployed API (`execute-api`). `api ws send` and the invoke URL in `env` are still to come.
- **API Gateway (part 2)**: APIs in seeds. `apis:` takes `{name, function}` (an HTTP API sending every route to a function, with the invoke permission) or `{name, openapi, type: rest|http, stage}` (an imported YAML or JSON definition; REST is deployed to a stage, HTTP gets `$default` with auto-deploy). Applying again is idempotent by name and never deletes; `seed export` writes the `function:` form and notes the other APIs; `seed import` leaves APIs out.
- **CloudWatch Logs**: `awsemu cwlogs ls` (log groups, `--json`) and `awsemu cwlogs tail GROUP [--since MINUTES] [--filter PATTERN] [--follow] [--json]`. It's `cwlogs` because `awsemu logs` is still the emulator's own log. `lambda logs` now shares the tail code; `--follow` no longer keeps every event id in memory.

## 0.15.0 — 2026-12-01

Completes the v0.14 milestone (deep refactor: architecture and performance).

### Changed

- **Quality gates**: mypy `strict` on the core and the adapters; coverage counts subprocesses and CI requires 80% combined with the real-emulator tests (84% today); property-based tests (Hypothesis) for fault rules, durations, seeds and redaction; one mutation-testing pass (mutmut) on the core, 97.3% of 5,358 mutants killed. `hypothesis` is a new `dev` dependency. These found the fixes below.
- **Docs for contributors**: `docs/architecture.md` describes the layers, the service registry and the proxy pipeline; CONTRIBUTING.md's "Adding a service" checklist is up to date.

### Fixed

- **Redaction** (`--bodies` logs, HAR files): keys like `ExpirationToken`, `RotationSecret` and `DurationPassword`, and XML tags with attributes or a namespace prefix (`<SecretString encoding="x">`, `<ns:SecretString>`) or a CDATA value, weren't masked; a JSON body nested too deeply to read is now stored as `***`, and a URL that can't be parsed has its whole query masked instead of crashing.
- **Fault rules**: now rejected with a clear error instead of misread or crashing: `latency:500` without a unit, a status outside 400-599 after a code (`Throttling:99`), `x0`, latency over 1 hour, `for` over 1 year, huge or malformed numbers (`@1.2.3`), and non-ASCII digits. Durations shown for an unlimited value no longer crash.
- **Fault rules**: `x1000000000`, the largest count the error message promises, was rejected.
- **Seeds**: `version: true` and `version: 1.0` were accepted; a path with a NUL byte or an over-long name crashed instead of being reported as not found.

## 0.14.4 — 2026-12-01

### Changed

- **Stability promise covers more**: the pytest plugin (fixtures, the objects they return, options) and `awsemu.containers.AwsEmulatorContainer` are covered as well as `awsemu.api` (docs/scripting.md); other modules are internal.

## 0.14.3 — 2026-12-01

### Changed

- **A faster `awsemu env` and command-name completion**: `awsemu env` takes about 120 ms instead of 215 ms (median of 10 runs), because Rich is imported on the first print instead of at start-up, `health` and `runtime` load only in `exec`, `shell` and `aws`, and the proxy module loads only when a proxy is asked for (`sdk_env` moved from `awsemu.proxy` to `awsemu.envvars`). Completing a command name in bash no longer imports the commands (about 230 ms to about 120 ms). Output is unchanged.

- **JSON Schemas from the types**: the schemas of `check`, `proxy calls`, `proxy cost`, `fidelity run` and `issues` now come from typed result classes (`awsemu.schemas.from_type`), the ones the commands print, so they can't drift apart. Keys that are sometimes absent (`fails_in_release`, `request`, `response`) are optional fields. The JSON printed is the same.

- **Smaller modules**: `awsemu.seed` is split into `seed_schema` (constants and types), `seed_validate` and `seed`; the process and Docker helpers of `awsemu.runtime` moved to `awsemu.processes` and `awsemu.runtime_docker`. Every public name is still importable from `awsemu.seed` and `awsemu.runtime`. No behaviour changes.

- **The proxy as a pipeline**: what the proxy does with a request is now a list of small steps (`identify`, `inject_faults`, `forward`) and observers (`record`, `shadow`) in `awsemu.pipeline`, so a new feature appends one without touching the others. No behaviour changes.

### Fixed

- Calls through the proxy with a form-encoded body over 1 MB (e.g. SES `SendRawEmail`) weren't identified, so the calls log had no operation for them and fault rules didn't match.
- Overview, watch, completion, `seed export` and `seed import` listed only the first 1000 SQS queues (and the first page of S3 buckets); they now read every page.
- `awsemu check` is no longer slow on large generated or minified files: the line of each match was found by counting newlines from the start of the file, so a 2 MB file with 63,000 calls took 14.8 s; it now takes 0.09 s.
- Seed files and snapshots load faster on large tables: the YAML was parsed twice, in pure Python. It is now parsed once, with libyaml when PyYAML has it (it usually does): a seed with 20,000 items loads in 1.8 s instead of 34 s (`snapshot save` checks its own output this way too). Saving (`seed export`) is unchanged: libyaml writes characters outside the Basic Multilingual Plane (emoji) as they are where the pure-Python dumper escapes them, which would change the files you commit.
- `awsemu check --iam` is faster on projects with many operations: it loaded the AWS service model again for every operation.
- Every call through the proxy waited about 40 ms (Nagle's algorithm met the client's delayed ACK, because the response headers and body are separate writes). The proxy now sets `TCP_NODELAY`: the latency it adds for a small call went from about 42 ms to under 1 ms.
- The schema of `awsemu issues --json` said `created` is always a string; it is `null` when the issue file's name has no date. The schema now allows it, as the output always did.
- `check` and `fidelity run` failed with the tests repository's release 1.0.2, whose manifest adds wire fixtures without `check_id`; those rows are skipped for now.

### Added

- **A public Python API**, `awsemu.api`: `start`, `stop`, `restart`, `env`, `seed`, `save_snapshot`, `restore_snapshot`, `snapshots`, `start_proxy`, `stop_proxy`, `faults`, `add_faults`, `set_faults`, `clear_faults` and `calls` as plain functions, covered by the stability promise (docs/scripting.md). `awsemu snapshot save` and the API share `seeding.save_snapshot`.
- **`awsemu config explain`** (`--json`): every awsemu setting here, its value, and where it comes from: the command line, an environment variable, the project file with its line, or the default (`port 9310  awsemu.toml, line 3`). It reads `awsemu.config.resolve`, which `start`, `up` and the default port use too, so what it says is what they do.

## 0.14.2 — 2026-11-28

### Changed

- **One runtime interface**: native and Docker modes are `awsemu.runtime.Native` and `Docker` behind one `Runtime` protocol (launch, stop, foreground command); `start` and `stop` do the common part once. Nothing changes on the command line.
- **JSON Schemas from the types**: the schemas of `status`, `status --all`, `doctor`, `install --list` and `snapshot ls` are generated from the dataclasses those commands print (`awsemu.schemas.from_type`), so a field added to the type is in the schema too.

### Fixed

- The schema of `awsemu snapshot ls --json` said `created_at` and `secrets` are never `null`; they are when a snapshot folder has no readable `snapshot.json`. The schema now allows it, as the output always did.

## 0.14.1 — 2026-11-28

### Changed

- **The core no longer imports the commands**: what the service registry, the pytest plugin and `awsemu ui` took from command modules moved to the core: `awsemu.grants` (ARNs, service roles, queue and Lambda permissions), `awsemu.seeding` (seed apply and export), Lambda packaging and DynamoDB item conversion in their service modules, and `services.collect` (what `overview` lists). `lint-imports` now allows no exception for the core. Errors while packaging a function are awsemu errors (same exit codes, one-line message).
- **Commands share logic through the core**: reading the proxy's calls log (`awsemu.proxy.read_calls`, `load_calls`, `default_listen`), choosing the fidelity release (`awsemu.fidelity.pick_release`, `pin_mismatch`), the fidelity index (`awsemu.check.load_index`) and `awsemu.health.require_healthy`. Command-to-command imports went from 17 to 4.
- **Results as dataclasses**: `awsemu doctor` comes from `awsemu.diagnosis.run` (a `Diagnosis` of `Check`s), `awsemu status` from `awsemu.runtime.Instance`, `awsemu overview` from `awsemu.services.Listing` and `awsemu snapshot ls` from `awsemu.seeding.SavedSnapshot`, and `awsemu install --list` from `awsemu.install.Versions`; the table and `--json` print the same object.

### Fixed

- `awsemu doctor` checked for Python 3.10; awsemu needs 3.11 since 0.14.0.

## 0.14.0 — 2026-11-27

### Changed

- **Faster startup**: commands are imported only when they run, so `awsemu --version` and `awsemu --help`'s first line no longer load every module (about 170 ms → 40 ms on a laptop). The commands that lived in `cli.py` moved to `awsemu/commands/` (`lifecycle`, `env`, `logs_`, `doctor`, `image`, `config`, `ui`, `completion_`); nothing changes on the command line.
- **One way to wait**: every wait for something to happen (the emulator to be healthy or to stop, a port to close, the proxy to answer, a Step Functions execution to finish, a file in a Testcontainers container) now goes through `awsemu.waiting.poll`, which always tries one last time at the deadline.
- **One error hierarchy**: every error awsemu raises on purpose derives from `awsemu.errors.AwsemuError` and carries its message, hint and exit code, and one handler prints them. An invalid seed, `awsemu.toml` or fault rule now always exits with 2 (usage), and proxy, report, fidelity and real-account errors that reached the handler print one line instead of a traceback. `awsemu.runtime.RuntimeErrorWithHint` still works.
- Waits for "not found" answers (seeds, `lambda deploy`, `watch`, `sfn`, `events`, `secrets put`) only catch AWS error answers now, so a bug or a lost connection is no longer taken for "not found".
- **A service registry** (`awsemu/services/`): one module per service says how to list its resources, what `awsemu ui` and `describe` show, what `watch` compares and which names the shell completes. `overview`, `ui`, `describe`, `watch`, completion, `seed apply`, `seed export`, `seed import`, `snapshot save`, `proxy cost` and the MCP server read it instead of keeping their own lists, and a test checks every service implements every hook or says why not. Tests that fake the emulator patch one place: `awsemu.clients.client`.
- One place for the boto3 client configuration of the emulator and of a real account (`awsemu.clients.emulator_config` and `real_account_config`), also used by the Testcontainers module.

- **An architecture check** (`lint-imports`, in CI): the core can't import Click, Rich or the commands, and commands can't import each other; the exceptions left are listed in `pyproject.toml`. On the way, `awsemu describe` reports a malformed ARN or an unsupported IAM or log resource in the same one-line format as every other error (exit codes unchanged).

### Deprecated

- `awsemu.paths.default_port` moved to `awsemu.project.default_port` (it reads `awsemu.toml`, which `paths` shouldn't know about; this also removes an import cycle between `paths`, `project` and `settings`). The old import still works with a `DeprecationWarning` until awsemu 0.16.

### Breaking

- **Python 3.11 or later** is now required: Python 3.10 reached its end of life in October 2026. pip keeps installing awsemu 0.13.0 on Python 3.10. `tomli` is no longer a dependency (awsemu uses the standard library's `tomllib`). The policy for Python versions is now in [docs/deprecations.md](docs/deprecations.md).

### Dependencies

- Testcontainers module for Node: Testcontainers 12, which needs **Node 22.22 or later** (was Node 20). The module sets its own wait strategy, so Testcontainers 12's new default doesn't change it.
- Testcontainers module for Java: Testcontainers 2.0.5 and AWS SDK 2.59.7; its own tests run on JUnit 6 (test scope only: your project can keep JUnit 5).
- CI and release workflows: `actions/checkout` 7, `actions/setup-python` 7, `actions/cache` 6, `hashicorp/setup-terraform` 4.

## 0.13.0 — 2026-11-26

Everything planned for 0.12 and 0.13. Going from local to AWS: the IAM policy your calls need and what your infrastructure misses (`awsemu iam policy`, `awsemu check --iam`), AWS's fidelity tests run on your machine (`awsemu fidelity run`), a cost estimate, and read-only bridges to a real account (`awsemu seed import`, the proxy's shadow mode). Hardening before 1.0: a tested minimum emulator version (1.0.290), update notices, JSON Schemas for every `--json` output, a deprecation policy, and the first release with signed provenance, an SBOM and checksums.

### From local to AWS

- `awsemu iam policy`: the least-privilege IAM policy for the calls in the proxy's log: actions (with S3, Lambda and batch exceptions mapped) and resource ARNs where the calls name them; `--account`, `--region`, `--service`, `--format terraform`.
- `awsemu fidelity run SERVICES|--test ID [--failing] [--limit N]`: AWS's fidelity tests against your installed emulator, each with its own fresh emulator and the suite's own runner (fetched at the version your release was scored with, prepared with uv), with the verdicts compared to the published scores. `awsemu fidelity` is now a group: `fidelity [SERVICES]` still shows the scores (`fidelity show`). Tested in CI against the real emulator.
- `awsemu seed import --profile NAME [--region R]`: a seed from a real account's configuration (buckets without objects, queues, tables without items, topics, parameters, streams, state machines, rules; secret values replaced), read-only: only the named profile, `AWS_ENDPOINT_URL` ignored, and anything but a configuration read refused before it's sent. Asks first.
- Shadow mode: `awsemu proxy start --shadow PROFILE` also sends read-only configuration calls to that real account in the background and logs where the status, error code or response shape differ; `awsemu proxy shadow` lists them. Writes and data reads are never sent, at most `--shadow-max` calls, AWS's responses aren't stored.
- `awsemu proxy cost [--runs N] [--prices FILE]`: an estimate of the request charges the logged calls would have on AWS (us-east-1 list prices, no free tier or storage), clearly labelled as one.
- `awsemu check --iam`: the IAM actions your code needs (from the static scan, or `--from-calls`) that no `Allow` in your Terraform, CloudFormation/SAM or synthesized CDK policies grants; managed policies and SAM templates are listed as not expanded. `--strict` for CI. Guide: `docs/iam.md`.

### Safer to depend on

- A minimal install, documented and tested: without `boto3` and `cryptography`, the emulator's lifecycle and the environment commands work; commands that need them say what to install instead of failing with an import error. They stay dependencies of the package (see `docs/getting-started.md`).
- A deprecation policy (`docs/deprecations.md`): renamed options, settings and JSON fields keep working for at least two minor releases and three months, with a warning; the code has the helpers to do it (`awsemu.deprecation`).
- JSON Schemas for every `--json` output in `docs/schemas/` (generated from `src/awsemu/schemas.py`; the contract tests validate real outputs against them).
- `awsemu doctor` shows whether your emulator is supported (from 1.0.290, the oldest release CI tests awsemu with: earlier ones don't log the startup line random ports need) and whether a newer emulator or awsemu is out; `awsemu start` mentions newer releases at most once a day, on a terminal, never in CI or with `AWSEMU_NO_UPDATE_CHECK=1`.

### Releases and the project

- Releases come with signed build provenance (Sigstore, GitHub attestations), a CycloneDX SBOM and SHA-256 checksums; `SECURITY.md` says how to verify them. GitHub Actions are pinned to commit SHAs, and Dependabot proposes updates for Python, Actions, npm and Maven dependencies.
- Project health: `SECURITY.md` (private vulnerability reports, scope), a code of conduct, issue forms (bugs, ideas, links to the emulator's own issues) and a pull request template.
- Development: ruff (lint and format) and mypy run in CI, the code is formatted and type-checked, and tests have a coverage minimum (65%; 69% today). The proxy now closes every socket and upstream connection when it stops, and the suite runs without resource warnings.

## 0.11.0 — 2026-11-26

Everything planned for 0.10 and 0.11, in one release. Coding agents get an MCP server with guard rails (`awsemu mcp`, guide: `docs/agents.md`) and can ask whether a failure is the emulator or the code (`awsemu explain`). The proxy logs bodies, exports HAR, takes faults per resource and over time, serves containers and drafts emulator issues (`awsemu report`). Node, Java, Go, Terraform and CDK are tested in CI, with Testcontainers modules for Python, Java and Node. Plus `awsemu call`, `lambda deploy --watch`, snapshots, four new seed sections, `awsemu issues` and setup-trap detection in `doctor`.

### AI coding agents

- `awsemu mcp`: an MCP server (stdio, no extra dependency) so coding agents test against the emulator: status, start/stop, the environment for the code, seeds, resources, any API call, fidelity, project checks, the proxy's calls and faults, and explaining a failure. Guard rails: no real credentials or endpoint overrides reach the commands, tools refuse an emulator that isn't on 127.0.0.1, no tool takes an endpoint, region or keys, and every answer says it ran on the emulator, not AWS. `awsemu mcp config claude-code|claude-desktop|cursor|vscode` prints how to add it. Guide: `docs/agents.md`.
- `awsemu explain [CALL]`: whether a failed call from the proxy's log is a known emulator difference, maybe one, an emulator gap, probably the code under test, or unknown, with the fidelity tests that back it.

### The proxy

- Proxy fault rules for one resource (`dynamodb:PutItem[orders]=throttle`, `s3[uploads-*]=503`) and for a while (`s3=503 for 30s`, an outage that recovers). `awsemu proxy faults` shows each rule's state and time left; its `--json` adds `active` and `remaining_s`.
- `awsemu proxy start --bodies` (or `proxy_bodies = true`): the calls log also keeps headers and bodies (64 KB each), with secrets and credentials masked: auth headers, presigned signatures, values of secret-like keys in JSON, XML and form bodies, SSM `SecureString` values. Presigned signatures are now masked in every call's `path`.
- `awsemu proxy har`: the logged calls as a HAR file, for a browser's developer tools.
- `awsemu report CALL` (or `last`): a draft issue for the emulator from a call in the proxy's log, following its "Behavior differs from AWS" form: the response, the emulator's log around it, the request without signing headers, earlier calls on the same resource, an `awsemu call` line to send it again, and the version. `--url`/`--open` fill in the form.
- Containers through the proxy: `awsemu proxy start --host 0.0.0.0` (its certificate now includes `host.docker.internal` and the `--host` name), and `awsemu compose --proxy` writes an `x-aws-emulator-client` block for app services (endpoint, certificate and credentials mounted read-only). Tested in CI with the AWS CLI image.
- The proxy's admin API needs a token, made on each start and kept in its state file (readable only by you), so other local processes or the network can't change the faults or read the calls.
- `--sdk java` with the proxy builds a truststore with the proxy's certificate too, instead of asking you to import it.
- `awsemu check --from-calls` (and `--calls-file FILE`): check the operations the proxy saw your tests call, instead of scanning the code.

### Other languages, infrastructure and test frameworks

- Other languages and infrastructure tools, tested in CI against the real emulator: `examples/sdks/node` (AWS SDK for JavaScript v3), `examples/sdks/java` (SDK for Java v2), `examples/sdks/go` (SDK for Go v2), `examples/terraform` and `examples/cdk`, and a guide, `docs/languages.md`, with what each needs.
- `--sdk java` no longer makes the JVM trust only the emulator, which broke every other HTTPS connection of the process (Maven, Gradle). It builds a truststore with what Java already trusted (your truststore, or the JDK's `cacerts`) plus the emulator's certificate, with `keytool`, and keeps your other `JAVA_TOOL_OPTIONS` (proxy settings, memory), which it used to replace.
- Testcontainers modules: `AwsEmulatorContainer` for Python (`awsemu.containers`, extra `testcontainers`), Java (`testcontainers/java`) and Node (`testcontainers/node`). They run the image from `awsemu image build` on a random port, read the certificate and keys from the container, and give the endpoint, credentials and a way to trust the certificate only in your clients. Tested in CI against the image; not published yet.
- Terraform: AWS provider 6.23+ can't read S3 bucket tags from a local emulator (S3 Control puts the account ID in the host name); the example pins `< 6.23`, and the guide and troubleshooting explain it.
- GitHub Action: new `sdk` input (`node`, `java`…) to export the certificate settings those SDKs need.

### Working with services

- `awsemu call SERVICE OPERATION [-p Key=value] [--params JSON]`: any operation of any service through boto3, for the services without their own commands and machines without the AWS CLI. Operations in any spelling (`ListBuckets`, `list_buckets`, `list-buckets`) with suggestions for typos, `--paginate`, `--query` (JMESPath), `--out` for streaming bodies, `-p Body=@file` for bytes, and shell completion of services and operations.
- A fast Lambda loop: `awsemu lambda deploy ./folder --watch [--invoke JSON]` redeploys the code on every save and runs it, and keeps watching when a deploy fails. `deploy` with only a path names the function after it, and a Python folder's `requirements.txt` is installed into the package (cached until it changes; `--no-deps` to skip, `deps: false` in seeds).
- `awsemu snapshot save NAME`, `restore NAME [--no-reset]`, `ls [--json]`, `rm NAME`: save everything in the emulator and come back to it later. A snapshot is a seed export of every section with the files it needs, kept in `~/.aws/emulator-cli/snapshots/` (or `--dir`). `restore` empties the emulator and applies it, and warns when it was saved with another emulator version.
- Seeds: four new sections. `streams` (Kinesis: shards, retention), `functions` (Lambda from local code: handler and runtime guessed as in `lambda deploy`, `env`, `timeout`, `memory`, and `triggers` from SQS queues and Kinesis streams), `state_machines` (Step Functions, a definition file or inline) and `rules` (EventBridge: a pattern or a schedule, any bus, up to 5 targets among SQS, Lambda, SNS, Step Functions and Kinesis, with the permissions they need). `apply` is still repeatable: a function is only redeployed when its code changed. `seed export` writes them too, and saves functions' code with `--objects-dir`.
- `awsemu lambda deploy` builds reproducible packages (same files, same zip), so the code's SHA-256 says whether it changed.

### Knowing what to trust

- `awsemu doctor` finds the setup traps that quietly break SDK calls in your shell: an `AWS_ENDPOINT_URL` where nothing answers (or with `http://`), an `AWS_CA_BUNDLE` that's missing, for another port or not the emulator's, an HTTP(S) proxy without `127.0.0.1` in `NO_PROXY`, and settings of your own `~/.aws/config` that the emulator's `AWS_CONFIG_FILE` hides (with the environment variables that do the same). The `localhost` warning now says why.
- `awsemu env`, `exec` and `shell` add `127.0.0.1,localhost` to `NO_PROXY` when `HTTPS_PROXY`/`HTTP_PROXY` is set, so a company proxy never gets the emulator's calls. `env --unset` leaves your `NO_PROXY` alone.
- CI: a daily `Emulator watch` workflow tests every new AWS Emulator release as soon as it's published (installed with `awsemu install`, signature checked). A failure opens an `emulator-compat` issue, and the next release that passes closes it.
- `awsemu check` explains each known difference. `↳ fixed in vX` means the test passes in the latest release (one more scores download). `↳ known issue (SEVERITY): …` links to the emulator's own issue file that explains it (`issues/` in aws/aws-emulator). The summary counts both. `--no-explain` skips these lookups. JSON: each difference gains `issues` and `fixed_in`; the summary gains `explained_by_issues`, `fixed_in_latest` and `latest`.
- `awsemu issues [SERVICE[:Operation]]... [--mine] [--fixed] [--severity LEVEL] [--search TEXT] [--show N|NAME] [--json]`: search AWS's list of known emulator gaps (about 3,800 open, 20,000 fixed). Only the start of each file is downloaded, and it's cached by its content. `--fixed` marks the fixes your release doesn't have yet.

### Fixes

- Fixed: with the emulator's auth off (`--no-auth`, `auth = false`), `awsemu env`, `exec`, `shell` and the pytest plugin set no credentials, because the emulator writes no credentials file then. The SDKs failed with "unable to locate credentials", or signed with your real default profile from `~/.aws/credentials`. They now set placeholder keys (`EMULATORAUTHOFF00000`), as awsemu's own clients already did.
- Fixed: the `check` summary counted a failing test once per operation it affects. `differences` (and "N failing test(s)") now counts distinct tests.

## 0.9.0 — 2026-11-25

The proxy: see every API call, and inject faults. Guide: `docs/proxy.md`.

- `awsemu proxy start [-d] [--listen PORT] [--fault RULE]... [--no-tls]`, `stop`, `status`: a local HTTPS proxy in front of the emulator (port + 1 by default) with its own certificate, which stays the same across restarts. It forwards every request untouched (SigV4 signatures and Host-based URLs keep working) and logs each call: service, operation, resource, status, AWS error code, latency, request id. Calls are recognised from botocore's service models, for every protocol.
- `awsemu proxy calls [-n N] [--follow] [--service S] [--errors] [--json]` and `awsemu watch --calls [--errors]`: the calls, from `~/.aws/emulator-cli/proxy/<port>/calls.jsonl`. `awsemu ui`: press `c` for a live calls view.
- Fault injection: rules `TARGET=EFFECT[,EFFECT][@RATE][xTIMES]` with latency, `throttle` (the right throttling error per API), any error code, HTTP 4xx/5xx and `reset`. Set them with `--fault`, `awsemu proxy faults add/set/clear` while the proxy runs, or `faults` in `awsemu.toml`. Injected errors use each API's protocol, so SDKs raise the real exception and retry as they would against AWS.
- `awsemu env`, `exec`, `shell`: `--proxy/--no-proxy`. `awsemu.toml`: `proxy = true` (`up` starts the proxy, `env`/`exec`/`shell`/`aws` use it, `down`/`stop` stop it), `proxy_port`, `faults`.
- pytest plugin: `aws_faults` and `aws_calls` fixtures (calls of one test through an in-process proxy, with `.add()`, `.calls`, `.operations()`, `.errors()`, `.client()`), `aws_proxy`, and `--awsemu-proxy` / `awsemu_proxy = true` for every test.
- `cryptography` is now a dependency (the proxy's certificate).

## 0.8.1 — 2026-11-16

Fixes found by running v0.8.0 against AWS's real data in CI.

- `awsemu install --list` now reads AWS's `versions.json`, whose versions have four parts (`1.0.471.1`, the last being the package release). Before, it always fell back to the GitHub releases list.
- `awsemu check`: emulator releases don't name the fidelity tests version in their notes, so `check` used the tests repository's `main`. It now uses the newest published version of the fidelity tests (today `v1.0.0`), and `main` only if that can't be looked up.

## 0.8.0 — 2026-11-16

Will my project work with the emulator? Answers before you start, and upgrades without surprises. Guide: `docs/compatibility.md`.

- `awsemu check [PATHS]`: finds the AWS operations your code calls (boto3, AWS SDK for JavaScript v2/v3, Java, Go) and the services your infrastructure defines (Terraform, CloudFormation/SAM, CDK), and lists the known emulator differences for them from the release's fidelity tests: tests that fail at an operation you call, or that call only operations you call. Uses `manifest.jsonl` from the fidelity tests repository, at the version the release was scored with (cached; `--manifest` for another version or a local file). `--all`, `--strict` (exit 1 on known differences, for CI), `--json`.
- `awsemu fidelity --compare VERSION`: tests fixed, regressed, added and removed between two releases, per service. `--mine` limits `fidelity` (with or without `--compare`) to the services the project in the current folder uses.
- `awsemu install [VERSION]`: installs a given emulator version. On Linux, the `.deb`/`.rpm` from downloads.aws.com with its GPG signature and AWS's key fingerprint checked, through `apt-get`/`rpm` (downgrades allowed); elsewhere, a Docker image `aws-emulator:<version>`. `--list` (published versions), `--pin`, `--dry-run`, `--no-verify`, `-y`.
- `emulator_version` in `awsemu.toml`/`[tool.awsemu]`: `start`, `up` and `doctor` warn when the installed emulator differs; Docker mode runs `aws-emulator:<version>`; `check` and `fidelity` default to that release.
- GitHub Action: new `emulator-version` input (default: `emulator_version` from `awsemu.toml`, else latest) and `emulator-version` output.
- `awsemu image build --version` and `awsemu image dockerfile --version`.
- Fixed: `awsemu fidelity stepfunctions` (and `events`, `logs`, `cognito-idp`…) didn't find the service: the boto3 names are now mapped to the names in the scores file.
- New: `examples/check-demo`, a tiny project to try `awsemu check`.

## 0.7.0 — 2026-11-16

Getting ready to publish: English, a stable scripting interface, and an easy rename.

**Breaking** (JSON output; see `docs/scripting.md`):

- `overview --json`: each service is now `{"label", "items", "error"}` (it was a list of names, or `{"error"}`).
- `sqs ls --json`: `{"name", "url", "visible", "in_flight", "delayed"}` with integer counts (it had AWS attribute names with string values).
- `fidelity --json`: `scoredAt`, `multiServicePassed` and `multiServiceTotal` are now `scored_at`, `multi_service_passed` and `multi_service_total`.
- `status --json`: `uptime` is now `uptime_seconds`; `status --json` exits with 3 when the emulator isn't healthy, like `status`.
- Dates in every `--json` output are ISO 8601 (`2026-11-16T12:00:00+00:00`) instead of Python's default format.

Added and changed:

- English is the project's official language: documentation, ROADMAP, CHANGELOG, examples, test data and release notes (code, help and messages already were). See "Language" in `CONTRIBUTING.md`.
- `--json` on `ddb ls`, `lambda ls`, `kinesis ls`, `sfn ls`, `sfn executions`, `sns subs`, `events buses` and `doctor`; `sns ls --json` includes each topic's `name`.
- `docs/scripting.md`: exit codes, JSON conventions and every format, with a stability promise; `tests/test_json_contract.py` pins them.
- Exit codes in one place (`exitcodes.py`): 0 OK, 1 failed, 2 usage, 3 not healthy.
- `doctor` reports a missing emulator runtime as a check of its own.
- Every command and option has help text; service groups have consistent summaries.
- `scripts/rename.py` and `_meta.py`: the package and repository names in one place, renamed everywhere in one go.
- Install instructions use git tags instead of wheel URLs.

## 0.6.0 — 2026-11-16

Exploring the emulator.

- `awsemu fidelity [SERVICE...]`: per-service fidelity scores for the release you have installed (`--release` for another), `--failures` with the operation and the difference for each failing test, `--sort score`, `--json`. Downloads `scores.json.gz` from the emulator's releases and caches it.
- `awsemu watch`: resources created, deleted and changed, live (objects, messages, items), with `-s`, `-i` and `--once`.
- `awsemu completion bash|zsh|fish`, which also completes resource names from the running emulator.
- `awsemu ui`: a terminal UI built with Textual (optional `ui` extra).
- New guide: `docs/explore.md`.

## 0.5.0 — 2026-11-15

Projects and CI integration.

- `awsemu.toml` (or `[tool.awsemu]` in `pyproject.toml`), looked up from the current folder upwards (or `AWSEMU_CONFIG`): `port`, `mode`, `auth`, `telemetry`, `idle_timeout`, `seed`, `sdk`, `image`, `memory`. Every command honours it; flags and `AWSEMU_PORT` still take precedence.
- `awsemu init`, `awsemu up` (starts if needed and applies the seed) and `awsemu down`. `up` and `down` are no longer aliases of `start` and `stop`.
- pytest plugin (installed with awsemu): `aws_emulator` and `aws_emulator_fresh` fixtures; `--awsemu-seed`, `--awsemu-port`, `--awsemu-reuse`, `--awsemu-docker` options and their ini equivalents.
- GitHub Action in `action.yml`: the emulator package with its signature verified, `awsemu`, seed and variables for the following steps.
- `awsemu compose`: a Docker Compose service with the official recipe.
- `doctor` and `config show` show the active project.
- CI: jobs for Docker mode with the real emulator and for the Action itself.

## 0.4.0 — 2026-11-15

Seeds: the same starting state after every start or restart.

- `awsemu seed apply FILE`: creates buckets (with objects as text, JSON or from local folders), queues with DLQs, tables with items, topics with SQS/Lambda subscriptions (with filters and raw delivery), secrets and parameters. Repeatable: reports what was created, updated or unchanged, and never deletes.
- `awsemu start --seed FILE` and `awsemu reset --seed FILE`, which validate the seed before starting or stopping.
- `awsemu seed validate FILE`: errors with line and field, and suggestions for misspelled fields.
- `awsemu seed export`: the current state as a seed (`--no-secrets`, `--objects-dir`, `-s SECTION`).
- `examples/seed.yaml` and the `docs/seeds.md` guide.
- New dependency: PyYAML.

## 0.3.0 — 2026-11-15

More services, all tested against the real emulator.

- `awsemu sns`: `ls`, `create`, `publish`, `subscribe` (`--to-sqs` sets the queue policy; `--to-lambda` adds the permission), `subs`, `unsubscribe`, `rm`.
- `awsemu lambda` (alias `fn`): `deploy` from a folder, file or `.zip` (guesses handler and runtime, creates the role if needed, updates if it exists), `invoke` with a JSON payload and log, `logs`, `info`, `ls`, `rm`.
- `awsemu secrets` (Secrets Manager) and `awsemu ssm` (Parameter Store): `put` creates or versions, `get` formats JSON, `ls` never shows secret values.
- `awsemu events` (alias `eb`): `rule` creates the rule and its target (`--to-sqs`, `--to-lambda`, `--to-sns`) with the permissions; `put`, `rules`, `buses`, `create-bus`, `rm`.
- `awsemu kinesis`: `create`, `put`, `read` (all shards, JSON/text/hex, `--follow`), `ls`, `rm`.
- `awsemu sfn`: `deploy` (creates the role), `start` (waits; shows the output or the error and cause; exit code 1 if it fails), `executions`, `rm`.
- `awsemu describe ARN` for S3, SQS, DynamoDB, SNS, Lambda, Secrets Manager, SSM, Kinesis, EventBridge, Step Functions, CloudWatch Logs and IAM.
- `lambda logs` explains that the emulator doesn't send Lambda output to CloudWatch Logs and points to `lambda invoke`.
- Full documentation in `docs/` and `CONTRIBUTING.md`; `docs/reference.md` is generated from the code and CI checks it's up to date.
- Release workflow: each new version in `pyproject.toml` is published to GitHub automatically with its wheel.

## 0.2.0 — 2026-11-15

Validation against the real emulator, and robustness.

- Integration tests against the real AWS Emulator (`pytest -m real`) and a CI job that installs the official `.deb` after verifying its signature.
- CI on Linux, macOS and Windows.
- `--port 0`: the OS picks a free port and `awsemu` reads it from the startup line.
- Clean stop on Windows (Ctrl+Break). After a forced stop or a crash, `awsemu stop` deletes the files the emulator left in `~/.aws/emulator/<port>/`.
- Logs are kept on disk in Docker too and can be read after stopping.
- Errors with specific hints (credentials from another run, unsigned requests, `UnknownService`, clock skew, TLS…).
- `AWSEMU_BINARY` to point to the emulator binary.

## 0.1.0 — 2026-11-15

First version: `start`/`stop`/`restart`/`status`/`logs`, `env`/`exec`/`shell`/`aws`/`whoami`, `overview`, S3, SQS and DynamoDB commands, `doctor`, `image build` and `config telemetry`.
