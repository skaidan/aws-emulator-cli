# Roadmap

How `awsemu` will evolve. Each version has a clear goal; within each, tasks are ordered by priority. It's a living document: it changes as we learn from using the CLI against the real emulator.

Legend: ✅ done · 🚧 in progress · ⬜ to do

---

## v0.1 — Foundation ✅

Goal: one command each to start, connect to and explore the emulator.

- ✅ `start` / `stop` / `restart` / `status` / `logs` with the native binary or Docker
- ✅ `env` (bash, zsh, fish, PowerShell, dotenv), `exec`, `shell`, `aws`, `whoami`
- ✅ `overview` of several services on one screen
- ✅ S3, SQS and DynamoDB commands (with plain JSON)
- ✅ `doctor`, `image build`, `config telemetry`
- ✅ Tests with a fake emulator and fake boto3 clients; CI on Linux

---

## v0.2 — Validated against the real emulator ✅

Goal: trust that everything works against the actual emulator, on every OS.

- ✅ **Real integration tests in CI**: the `real-emulator` job downloads the official `.deb`, verifies its GPG signature and runs `tests/test_real.py` (S3, SQS, DynamoDB, `overview`, `exec`, `restart`). Locally: `AWSEMU_REAL_TESTS=1 pytest -m real`.
- ✅ **Clean stop on Windows**: Ctrl+Break is sent to the emulator's process group. If files are left in `~/.aws/emulator/<port>/` after a forced stop (or on Windows), `awsemu` deletes them.
- ✅ **CI on Linux, macOS and Windows**: the fake emulator generates its certificate with `cryptography`.
- ✅ **`--port 0` support**: the real port is read from the startup line.
- ✅ **Persistent logs**: in Docker too, and readable after stopping.
- ✅ **Better errors**: specific hints for `AccessDenied`, `SignatureDoesNotMatch`, unsigned requests, `UnknownService`, clock skew, unemulated operations and TLS.
- ✅ `AWSEMU_BINARY` to use a binary that isn't on the `PATH`.

---

## v0.3 — More services ✅

Goal: cover the services most used in application tests. All tested against the real emulator in CI.

- ✅ **SNS**: `ls`, `create`, `publish`, `subscribe` (with `--to-sqs QUEUE`, which creates the subscription and the queue policy, and `--to-lambda`).
- ✅ **Lambda**: `ls`, `deploy` (from a folder, file or zip; guesses handler and runtime), `invoke` with a JSON payload and its log, `logs`, `info`, `rm`.
- ✅ **Secrets Manager and SSM Parameter Store**: `put`, `get`, `ls`, `rm` (and `info` for secrets).
- ✅ **EventBridge**: `rule` with its target and permissions in one step (`--to-sqs`, `--to-lambda`, `--to-sns`), `put`, `rules`, `buses`, `rm`.
- ✅ **Kinesis**: `create`, `put`, `read` (all shards, `--follow`), `ls`, `rm`.
- ✅ **Step Functions**: `deploy`, `start` (waits and shows the output or the failure's cause), `executions`, `rm`.
- ✅ `awsemu describe <ARN>` for 12 services.

Learned in CI: the emulator doesn't send Lambda output to CloudWatch Logs; `lambda invoke` shows the log of each invocation.

---

## v0.4 — Reproducible state (seeds) ✅

Goal: always start with the same data. The emulator keeps everything in memory and has no reset route, so the CLI solves this.

- ✅ **`awsemu seed apply seed.yaml`**: a declarative file with buckets (and objects inline, as JSON or from local folders), queues with their DLQs, tables with items (inline or from a file), topics with subscriptions, secrets and parameters. Idempotent: creates, updates or leaves as is, and never deletes.
- ✅ **`awsemu start --seed`** and **`awsemu reset --seed`**: the seed is validated before starting or stopping anything.
- ✅ **`awsemu seed export`**: dumps the current state to a seed (secrets optional, binaries to a folder).
- ✅ **Validation** with exact line and field, suggestions for misspelled fields, and `awsemu seed validate`.
- ✅ A full example in `examples/seed.yaml`, validated in the tests and applied against the real emulator in CI.

Not in this version: Lambda functions, EventBridge rules, Kinesis streams and Step Functions state machines in seeds.

---

## v0.5 — Projects and CI integration ✅

Goal: a project declares its emulator and anyone brings it up with `awsemu up`.

- ✅ **Per-project `awsemu.toml`** (or `[tool.awsemu]` in `pyproject.toml`): port, mode, auth, telemetry, `idle_timeout`, seed, SDK extras, image and memory. `awsemu init` creates it (with a port of the project's own), `awsemu up` starts and applies the seed, `awsemu down` stops it. Precedence: flag > environment > project > default.
- ✅ **pytest plugin**: `aws_emulator` (session, free port, seed, environment) and `aws_emulator_fresh` (restart per test) fixtures, with `--awsemu-*` and ini options.
- ✅ **GitHub Action** (`uses: skaidan/aws-emulator-cli@v0.6.0`): installs the verified package and `awsemu`, starts the emulator, applies the seed and exports the variables.
- ✅ **`awsemu compose`**: generates the Docker Compose service with the safe setup.
- ✅ CI with the real Docker mode (`image build`, `start --docker`, `compose`) and with the Action itself.

Learned in CI: Docker mode worked first time; the plugin had an ordering bug with `HOME` that only showed up with the real emulator (fixed and covered by a test).

---

## v0.6 — Interactive experience ✅

Goal: explore the emulator without remembering commands.

- ✅ **Shell completion** (`awsemu completion bash|zsh|fish`), with the real names of buckets (and paths), queues, tables, topics, functions, secrets, parameters, streams, state machines and rules.
- ✅ **Terminal UI** (`awsemu ui`, with Textual, `ui` extra): a tree of services and resources, details of each one (never showing secret values), manual and automatic refresh.
- ✅ **`awsemu watch`**: live resource changes (created, deleted, messages, items, objects).
- ✅ **`awsemu fidelity`**: per-service scores published with each emulator release, for your installed version, and details of the failing tests.

Learned in CI: the emulator doesn't log API calls (not even with `RUST_LOG=debug`), so `watch` shows the effect on resources rather than the calls. The scores are in a `scores.json.gz` attached to each release, with each test's result and the services it calls.

---

## v0.7 — Getting ready to publish ✅

Goal: settle what's hard to change once others install and use `awsemu`.

- ✅ **English as the official language**: code, comments, help, documentation, ROADMAP, CHANGELOG, examples, test data and commits.
- ✅ **Rename-ready** (the name itself is decided at the end, in v1.0): the package and repository names live in `_meta.py`, and `scripts/rename.py` changes them everywhere in one go (CHANGELOG excepted), with `--check` and `--dry-run`, and verifies nothing old is left. Install instructions no longer depend on wheel file names.
- ✅ **Stable output**: exit codes 0–3 in one module; one JSON encoder (ISO dates); `snake_case` for awsemu's own summaries and AWS's names for AWS resources; `--json` on every listing (and `doctor`); every format documented in `docs/scripting.md` and pinned by contract tests. Stability promise: changes only as **Breaking** in the CHANGELOG.
- ✅ **Help review**: every command and option has help text (enforced by a test); consistent summaries for service groups.

---

## v0.8 — Will my project work with the emulator? ✅

Goal: answer before you start, and upgrade the emulator without surprises.

- ✅ **`awsemu check`**: finds the AWS operations your code and infrastructure use (boto3, JavaScript v2/v3, Java and Go SDKs, Terraform, CloudFormation/SAM, CDK) and cross-references them with the fidelity tests, using the release's scores file and the `manifest.jsonl` of the tests version the release was scored with. Lists a failing test when it fails at an operation you call or calls only operations you call; counts the rest. Services defined as infrastructure get their score and, with CloudFormation/SAM/CDK, the score of the tests that deploy them through CloudFormation. `--strict` for CI, `--json`, and a runnable example in `examples/check-demo`.
- ✅ **`awsemu fidelity --compare VERSION`**: tests fixed, regressed, added and removed between two releases, per service; `--mine` for the services your project uses.
- ✅ **`awsemu install [VERSION]`**: the Linux package of any published version (GPG signature and key fingerprint checked, downgrades allowed), or a Docker image `aws-emulator:<version>`; `--list`, `--dry-run`, `--pin`. `emulator_version` in `awsemu.toml`: `start`, `up` and `doctor` warn on a different installed version, Docker mode uses the matching image, `check`/`fidelity` use its data, and the GitHub Action installs it (or its new `emulator-version` input).

---

## v0.9 — Proxy: see the calls and inject faults ✅

Goal: what the emulator doesn't provide. It doesn't log API calls (checked in CI, v0.6) and, according to analysts, doesn't simulate throttling or outages.

- ✅ **`awsemu proxy`**: a local HTTPS proxy between your code and the emulator, with its own stable certificate, logging every call (service, operation, resource, status, AWS error code, latency) to `calls.jsonl`. Calls are recognised from botocore's service models (every protocol: JSON, REST-JSON, REST-XML, query, EC2, CBOR). `start [-d]`, `stop`, `status`, `calls`; `env`/`exec`/`shell` `--proxy`; `proxy = true` in `awsemu.toml` makes `up` start it and the other commands use it.
- ✅ **`awsemu watch --calls`** and a calls view in `awsemu ui` (key `c`), fed by the proxy.
- ✅ **Fault injection**: rules like `dynamodb=throttle@10%`, `s3=latency:500ms`, `sqs:SendMessage=503@5%x3`, `reset`; per command (`--fault`, `awsemu proxy faults add/set/clear` while it runs) and in `awsemu.toml` (`faults`). Errors are written in each API's protocol, so SDKs raise the real exception and retry as they would against AWS (checked against botocore's parsers and retry rules).
- ✅ pytest plugin integration: `aws_faults` (faults for one test, removed after it), `aws_calls` (assert on the calls your code made), `aws_proxy`, and `--awsemu-proxy` for a whole session.

---

## v0.10 — Completing what exists ✅ (released in 0.11.0)

Goal: close the known gaps in what's already done.

- ✅ **CI against every new emulator release**: a scheduled job (daily) that installs the latest emulator and runs the real-emulator tests, opening an issue when something breaks. Done: the `Emulator watch` workflow, which uses `awsemu install` and only runs when there's an untested release; a failure opens an `emulator-compat` issue, and the next passing release closes it. The emulator ships very often (1.0.471 to 1.0.611 in nine days), and today we only find out on our next commit.
- ✅ **Emulator with auth off**: `awsemu env`/`exec` don't set any credentials when `auth = false` (the emulator writes no credentials file), so the SDKs either fail with "unable to locate credentials" or sign with your real default profile from `~/.aws/credentials`. Set placeholder keys in that case, as `awsemu`'s own clients already do. Done: `env`, `exec`, `shell` (and the pytest plugin) set them, checked against the real emulator with a real-looking profile in `~/.aws/credentials`.
- ✅ **Explain known differences with AWS's own issue files.** The emulator repository tracks every gap it knows in `issues/` (about 3,800 open in `things-that-do-not-work/`, 20,000 fixed in `things-that-now-work/`), each with its severity, the operation, the failing test ids, what AWS does, what the emulator does and the expected fix. Use them:
  - `awsemu check` shows, for each known difference, the issue that explains it, and whether the latest release already fixes it (from its scores);
  - `awsemu issues [SERVICE[:Operation]] [--fixed] [--severity] [--search] [--show N]` to search them, and see which fixes came after your emulator version.
- ✅ **Common setup traps in `awsemu doctor`**: `AWS_ENDPOINT_URL` with `localhost` instead of `127.0.0.1` (the JavaScript, Java and Go SDKs then put the S3 bucket in the host name), real credentials or `AWS_PROFILE` in the environment, a stale `AWS_CA_BUNDLE` from an earlier start, and settings of your own `~/.aws/config` (retries, S3 options) that `AWS_CONFIG_FILE` hides while you use the emulator. Done, plus an HTTP(S) proxy without `127.0.0.1` in `NO_PROXY` (which `env`/`exec` now add themselves).
- ✅ **Seeds with more services**: Lambda functions (from local code), EventBridge rules, Kinesis streams and Step Functions state machines, in `seed export` too. Done, with Lambda triggers from SQS and Kinesis, and rule targets to SQS, Lambda, SNS, Step Functions and Kinesis; functions are only redeployed when their code changed.
- ✅ **`awsemu snapshot save/restore`**: save and restore a whole scenario (the emulator has no snapshots), built on `seed export` and `reset --seed`. Done: `save`, `restore` (or `--no-reset`), `ls`, `rm`, kept in your home folder or `--dir`.
- ✅ **Infrastructure tools and other languages, tested in CI**: Terraform, CDK, and the Node, Java and Go SDKs against the emulator, with guides and examples. Done: `examples/sdks/{node,java,go}`, `examples/terraform`, `examples/cdk`, a CI job per tool, and `docs/languages.md`.
- ✅ **Java without a truststore trap**: `--sdk java` makes the JVM trust only the emulator, so Maven or Gradle can't download anything in the same process. Build a truststore with the JDK's own certificates plus the emulator's (with `keytool`, which every JDK has) and point the JVM at that one. Done (it starts from your own truststore if `JAVA_TOOL_OPTIONS` names one).
- ✅ **A fast Lambda loop**: `awsemu lambda deploy PATH [--watch]` packages local code (Python, Node), creates or updates the function and redeploys on save, so changing a function doesn't mean a zip and three commands. Done, with `--invoke JSON` to run it after each deploy and `requirements.txt` installed into the package.
- ✅ **`awsemu call SERVICE OPERATION [--params JSON]`**: any API call through boto3, for the services without their own commands and for machines without the AWS CLI (`awsemu aws` needs it). Done, with `-p Key=value`, `--paginate`, `--query` and `--out`.
- ✅ **Testcontainers modules** (Python, Java, Node): an `AwsEmulatorContainer` built on the Docker image, for teams that start their dependencies with Testcontainers rather than pytest fixtures. Done, in `awsemu.containers`, `testcontainers/java` and `testcontainers/node`, tested in CI; they're published with the rest at v1.0.
- ✅ **Proxy, the next step**:
  - ✅ fault rules per resource (`dynamodb:PutItem[orders]=throttle`) and over time (`s3=503 for 30s`, an outage that recovers);
  - ✅ optional request and response bodies in the calls log (`--bodies`), with secrets and credentials masked;
  - ✅ export the calls as HAR, to open them in a browser's developer tools;
  - ✅ `awsemu check --from-calls`: check the operations your tests really called (the proxy's log) instead of the static scan, which can miss calls or match a method by its name;
  - ✅ `--host 0.0.0.0` and `awsemu compose --proxy`, so containers can go through it too;
  - ✅ a token for the admin API (before it, any local process could change the faults), and a Java truststore for the proxy's certificate;
  - ✅ `awsemu report CALL_ID`: a draft GitHub issue for the emulator with what AWS asks for (the request, the emulator's response and what AWS answers), built from the proxy's log, with credentials removed. What AWS answers is left for whoever files it, with a link to the operation's reference: awsemu doesn't call AWS.

---

## v0.11 — AI agents ✅ (0.11.0)

Goal: a coding agent tests its code against the emulator without touching AWS.

- ✅ **`awsemu` MCP server**: tools to start and stop the emulator, apply seeds, query resources, check a service's fidelity and read the proxy's calls. Done: `awsemu mcp`, over stdio without extra dependencies, tested in CI against the real emulator.
- ✅ A guide to use it with agents, alongside the `aws-emulator` *skill* mentioned in AWS's documentation.
- ✅ **Guard rails for agents**: the MCP tools never use real credentials or a real AWS endpoint, refuse anything that isn't `127.0.0.1`, and say so in their answers, so an agent can't test against a production account by mistake.
- ✅ **Explain a failure**: given a failing call (from the proxy's log), say whether it matches a known emulator difference (`awsemu check` data) or is probably a bug in the code under test.

---

## v0.12 — From local to AWS ✅ (released in 0.13.0)

Goal: what works locally should work on AWS too. The emulator can't promise that for permissions and costs, and it doesn't check IAM like AWS does: some services evaluate policies differently, a request signed with a key it created is never denied, and KMS key policies and S3 bucket policies aren't checked. A missing permission only shows up after deploying.

- ✅ **Least-privilege IAM from your calls**: `awsemu iam policy` turns the proxy's log of a test run into the IAM policy those calls need (actions, and resource ARNs where they can be known), to compare with what you grant.
- ✅ **Permissions your infrastructure is missing**: `awsemu check --iam` compares those calls (or the static scan) with the roles and policies in your Terraform/CloudFormation/CDK, and lists actions your code needs that no policy grants. Local tests can't show that today.
- ✅ **Run the fidelity tests yourself**: `awsemu fidelity run SERVICE [--test ID]` runs tests of the public suite against your local emulator. That reproduces a known difference on your machine, checks a new emulator version before the scores are published, or confirms a fix.
- ✅ **What it would cost on AWS**: `awsemu proxy cost` estimates, from the calls log and AWS's public prices, what a test run or a workload would cost against a real account (requests, not storage over time). It's an order of magnitude, clearly labelled as an estimate.
- ✅ **Shadow mode** in the proxy: send read-only calls to both the emulator and a real AWS account you name explicitly, and report where the answers differ. That's your own fidelity test, built from your traffic. Opt-in and read-only, with great care for credentials and costs.
- ✅ **A seed from a real account**: `awsemu seed import --profile NAME` reads the configuration of an account (tables, queues, topics, buckets without their objects, parameters without SecureString values), read-only and only with a profile you name, and writes a seed, to start locally from something close to your environment.

---

## v0.13 — Hardening before 1.0 ✅ (0.13.0)

Goal: what a project people depend on needs, beyond features.

- ✅ **A compatibility matrix**: the oldest emulator version each awsemu release works with, tested in CI with `awsemu install VERSION`, and shown by `awsemu doctor`.
- ✅ **Static checks in CI**: ruff (lint and format) and mypy on `src/`, and test coverage with a minimum. Fix the warnings that exist today (`tests/test_watch.py`).
- ✅ **Update notices**: `awsemu doctor` (and, at most once a day, `awsemu start`) says when there's a newer emulator release, or a newer awsemu, without getting in the way in CI.
- ✅ **Supply chain**: Dependabot for Python dependencies and Actions, pinned Action versions, signed release artifacts with provenance (Sigstore / GitHub attestations), and an SBOM.
- ✅ **Project health**: `SECURITY.md` (how to report a vulnerability, e.g. in the proxy), issue and pull request templates, a code of conduct, and labels for "good first issue".
- ✅ **JSON Schemas** for every `--json` output (generated from the contract tests and published with the docs), so scripts can validate what they read.
- ✅ **A deprecation policy**: how long a flag, setting or JSON field keeps working after it's replaced, and warnings when it's used, written down before 1.0 promises stability.
- ✅ **Lighter installs**: check whether `boto3` and `cryptography` can become extras (for example, `awsemu start`/`env` without them) without making the common case worse. Checked: they stay dependencies (pip has no default extras, so making them optional would make the usual install worse); a minimal install without them is documented and tested, and commands that need them say what to install. Revisit if default extras (PEP 771) land.

---

## v0.14 — Deep refactor: architecture and performance ✅ (released in 0.14.0 to 0.15.0)

Goal: before adding dozens of services (v0.15 to v0.18), make adding one cheap and safe, and make the code faster and easier to change. **No change in behaviour**: every `--json` output is already checked against its JSON Schema, the reference is generated from the code and the real-emulator tests run in CI, so they are the safety net. Small pull requests, each one green; a benchmark before and after for the performance items.

Where we are (measured on 0.13.0): 18,400 lines in 73 modules; `cli.py` has 1,167 lines and imports all 26 command modules (and with them the proxy, `check`, `http.client`, `urllib.request` and `yaml`) even for `awsemu --version`, so importing the CLI takes about 90–150 ms before any command runs; what awsemu knows about one service is spread over many files (Secrets Manager appears in 14 modules: `overview`, `describe`, `watch`, seeds, snapshots, completion, `check`, cost, IAM, the MCP server, `seed import`, the UI…); boto3 clients are created in 5 different places; there are 57 `except Exception` and 44 direct `subprocess` calls.

### Architecture

- ✅ **A service registry**: one module per service under `awsemu/services/` that declares, in one place, how to list its resources, describe one, seed and snapshot it, watch it, complete its names, estimate its cost, which IAM actions it needs, what `seed import` reads and which MCP tools it exposes. ✅ Done for `overview`, `describe`, `watch`, the UI, completion, seeds and snapshots (each section's `apply` and `export`), `seed import`, the proxy's cost estimate and the MCP server's service list, with a test that every registered service implements every hook (or says why not). The MCP tools are generic (they run awsemu commands), so there's no per-service MCP hook. IAM actions stay in `iampolicy.py` on purpose: they're a copy of AWS's Service Authorization Reference, easier to review in one file, and they also cover services without a registry module (KMS, CloudWatch…); a test checks every registered service has its ARN template there.
- ✅ **Layers**: a core with no Click and no Rich (pure logic that returns dataclasses), adapters for the outside world (boto3, processes, Docker, files, the network) and a presentation layer (Click commands, Rich tables, JSON). The same core result feeds the table, `--json`, the MCP server and the pytest plugin, so they can't drift apart. ✅ The core no longer imports Click, Rich or the commands (`lint-imports` has no exception for it). ✅ Commands share logic through the core, not through each other: 4 command-to-command imports are left, all presentation (printing a seed report, following the calls log, `snapshot restore` running `restart`). Those 4 stay as documented exceptions: moving shared printing into `_common` would make it a catch-all. Core results as dataclasses: ✅ `doctor` (`diagnosis.Diagnosis`), `status` (`runtime.Instance`), `overview` (`services.Listing`) and `snapshot ls` (`seeding.SavedSnapshot`). `install --list` (`install.Versions`). `fidelity` already prints core objects (`fidelity.summarize`, `compare`, `fidelityrun` results) and `proxy calls` the calls log's records (`awscalls.Call.as_dict()`). ✅ Done; the adapters for the outside world are the **One runtime interface** item below.
- ✅ **JSON Schemas from the types**: generate `schemas.py` from the core's dataclasses instead of writing the schemas by hand, so an output and its schema can't disagree. ✅ `schemas.from_type` for the outputs that print a dataclass as is: `status`, `status --all`, `doctor`'s checks, `install --list`, `snapshot ls` (it found that `snapshot ls` can print `null` where the hand-written schema said it couldn't). ✅ The five others (`check`, `proxy calls`, `proxy cost`, `fidelity run`, `issues`) got typed result classes (`check.ReportOut`, `awscalls.CallRecord`, `cost.CostEstimate`, `fidelityrun.RunReport`, `issues.IssueOut`) that `as_dict` fills and `jsontypes.dump` prints; their schemas derive from them, with `jsontypes.OPTIONAL` for keys that are sometimes absent. Only raw AWS shapes and the small outputs without a class stay hand-written.
- ✅ **A public Python API** (`awsemu.api`): start, stop, env, seed, snapshot, proxy, faults and calls as plain functions, documented and covered by the stability promise. Done as `awsemu.api`; the CLI's `snapshot save` and the API share `seeding.save_snapshot`. The pytest plugin keeps its in-process proxy (faster, per test) and the MCP server keeps running commands in a subprocess (a crash can't take the server down), so neither goes through it.
- ✅ **One client factory**: one place that creates boto3 clients for the emulator, the proxy or a real account (CA, endpoint, region, retries, timeouts, the read-only guard), with a cache per process.
- ✅ **One runtime interface** for native and Docker modes (start, stop, health, logs, version, files), with a fake implementation for tests, instead of `subprocess` calls spread across modules. Done as `runtime.Runtime` (`Native`, `Docker`, in `runtime.RUNTIMES`): each mode says how to launch, stop and run in the foreground, and `start`/`stop` do the common part (ports, state, health) once. A test registers a fake. Health, logs and files didn't need it: they don't depend on the mode. The emulator's own fake stays the `tests/fake_emulator.py` process, which tests the real process handling.
- ✅ **One configuration model**: `settings`, `project`, `envvars` and command-line options merged into one layered object that knows where each value came from; `awsemu config --explain` prints it ("port 4566 from awsemu.toml, line 3"). Done as `awsemu.config.resolve` (a `Value` with its source per setting), read by `start`/`up` and the default port; printed by `awsemu config explain` (a subcommand, like `config show`). Telemetry stays the emulator's when awsemu doesn't set it, and explain says what it will use (`EMULATOR_TELEMETRY` or its `config.toml`).
- ✅ **Errors**: a small hierarchy of awsemu errors mapped to exit codes in one place (`awsemu.errors`); the 18 "not found" checks only catch AWS error answers. The other 39 `except Exception` are deliberate (one failing resource or service mustn't stop the others, a notice must never break a command) and stay, each with its reason.
- ✅ **Split the big modules** along those lines: `cli.py` is done (128 lines, its commands are in `commands/`); `commands/seed.py` (211) and `commands/lambda_.py` (381) already shrank; `seed.py` is split into `seed_schema.py` (111) and `seed_validate.py` (360), leaving `seed.py` at 169; `runtime.py`'s process and Docker helpers moved to `processes.py` (141) and `runtime_docker.py` (77), leaving `runtime.py` at 445. `commands/proxy.py` stays one module: its subcommands hang off the `proxy` group, and splitting them would break the commands-independence contract or need a catch-all `_common`; `proxy.py` was reshaped by the pipeline item below instead. Old import paths of moved names keep working (re-exports), except `awsemu.proxy.sdk_env`, now `awsemu.envvars.sdk_env`.
- ✅ **The proxy as a pipeline**: done as `awsemu.pipeline`: steps (identify → faults → forward) that can answer, then observers (record → shadow) before the answer goes out; cost isn't a step, it reads the calls log afterwards. New steps (IAM enforcement, tracing in v0.20) plug in without touching the others.
- ✅ **Public Python surface**: `awsemu.api`, the pytest plugin and `awsemu.containers.AwsEmulatorContainer`, now written in scripting.md and deprecations.md and pinned by `tests/test_public_api.py`; the other modules are internal (their moved names are still re-exported, but that isn't promised).

### Performance

- ✅ **Lazy commands**: a command's module loads only when it runs (`LAZY_COMMANDS` in `cli.py`), and the root group imports Rich, the runtime and the project file only when a command runs: `awsemu --version` went from about 170 ms to 40 ms. ✅ `awsemu env` went from about 215 ms to 120 ms (median of 10 runs, on a noisy machine): no Rich, TLS/HTTP or proxy modules unless the command needs them (`ui` imports Rich on first print, `health` and `runtime` load inside `exec`, `shell` and `aws`, `envvars.sdk_env` loads the proxy only when one is asked for); boto3, cryptography and YAML were already out. Completing command names went from about 230 ms to about 120 ms with no command imported at all (bash only).
- ✅ **Proxy throughput**: ✅ measured with `scripts/bench_proxy.py` (an `awsemu bench` command wasn't needed): it found a ~40 ms Nagle stall on every proxied call, now fixed (added p50 latency 42 ms → 0.4 ms with one client; 8 threads 184 → 1400 calls/s). The upstream connection is already reused per thread. Profiling large bodies: the "100 MB" of an 8 MB request was the benchmark process itself (going direct costs the same); the proxy holds the request and the response once each (no extra copies besides http.client's read buffer). Streaming them would mean observers (record, shadow) no longer see the whole answer before it goes out, so it's left out; query calls over 1 MB (e.g. SES `SendRawEmail`) are now identified. The log writes weren't batched: appending one line costs about 24 µs (about 3% of a call at 1,400 calls/s), and batching would delay `calls --follow` and lose the last calls if the proxy dies.
- ✅ **One wait helper**: the 18 `time.sleep` loops (health checks, waiting for resources, `--follow`) become one helper with a deadline, backoff and a clear timeout message.
- ✅ **Caching**: the service models behind IAM actions and issue reports are loaded once per service per process (200 `iampolicy.action` calls went from 4.1 s to 0.17 s, 50 `reference_url` calls from 0.8 s to 0.02 s). The proxy's operation tables (`awscalls.tables`, `_rest_ops`) and `call` were already cached. The fidelity scores are already parsed once per release per run (`check` only loads a second, different release to compare with latest) and no long-lived process reads them; `scan` doesn't read the fidelity index, so there is nothing for `check` and `scan` to share.
- ✅ Profile `seed apply`, `snapshot save/restore`, `overview` and `check` on a large project (thousands of objects and items) and fix what shows up. Done so far: `check` on huge files (14.8 s to 0.09 s for 2 MB), seed/snapshot loading (34 s to 1.8 s for 20,000 items) and paginated `list_queues`/`list_buckets`; `overview` was fine (its listers run in parallel and paginate). S3 objects measured against the emulator (2,000 x 1 KB objects: `seed apply` about 6 s, `snapshot save` about 8.5 s; 2,000 `put_object` calls 3.3–4.0 s one at a time vs 2.2–2.9 s with 8 threads, about 1.5x) and stay sequential: the emulator doesn't go 2x faster with concurrent puts.

### Quality

- ✅ mypy `strict` on the core and the adapters (`strict = true` in pyproject; the presentation layer — Click commands, Rich UI — keeps the old level through an override, since Click's decorators are untyped)
- ✅ **Coverage from 65% to 80%**: 84% combined (branches included). Coverage counts subprocesses (`patch = ["subprocess"]`: unit tests 70% → 74%, ≥72% required locally), and CI's `coverage` job combines the unit run with the real-emulator run and requires 80%: the service adapters went from 30–40% to 55–84%.
- ✅ Property-based tests (Hypothesis) for the parsers: fault rules, durations, seeds and redaction. They found 9 problems in fault rules and durations, 2 in seeds and 4 in redaction (2 of them secret leaks).
- ✅ Mutation testing (mutmut) on the core (faults, redact, awscalls, config, envvars, pipeline, seed_validate, iampolicy, scan, check): 5,358 mutants, 1,740 survived the first run (67.5% killed). The survivors were mostly checks that looked at a piece of a message but not its line or path, building the tables and REST patterns from the models, and the exact text of scripts and policies. New tests in 9 test files now kill 5,212 (97.3%); the other 146 are equivalent or harmless (an encoding name, `split(":", 1)` where there is one colon, a default that is never used). It also found a bug: the largest `xN` of a fault rule (`x1000000000`) was rejected. Rerun by hand with `mutmut run` (CONTRIBUTING.md); not in CI.
- ✅ An architecture test (import-linter, `lint-imports` in CI) that stops the core importing Click or Rich, and commands importing each other. The command-to-command exceptions left are listed in `pyproject.toml`, to remove with **Layers**.
- ✅ Update `docs/architecture.md` with the new layers and the service registry, and a "how to add a service" guide in CONTRIBUTING.md. Done: layers, registry, pipeline and the module list are current, and the guide is a checked numbered list.

---

## v0.15 — More services ✅ (released in 0.15.1 to 0.15.6)

Goal: the services people use next to the ten awsemu already covers get the same treatment (their own commands, seed sections, `overview`, `describe`, `watch`, the UI, completion and `check`). Today they only work through `awsemu call` and `describe`.

Evidence: the emulator has 438 service models, and the public fidelity suite has behavioural tests for 351. The scores below are single-service tests passed for emulator v1.0.629 (the "open" count is the emulator repository's own `issues/things-that-do-not-work` for that service, as of 2026-11-26). Order is by how often the service sits next to the ones we cover, and by how much awsemu can add over `call`. Re-checked against v1.0.987 (2026-12-02): the suite grew, so many percentages fell while more tests pass (Cognito 808/856 → 979/1,278, CloudWatch Logs 634/667 → 762/1,037, Lambda 617/810 → 824/1,142); take each item's figure from `awsemu fidelity show` when it's picked up.

### First: the web and auth layer of a serverless app

- ✅ **API Gateway** (REST 97.0%, HTTP APIs 75.6%; WebSocket data plane not served yet): `awsemu api ls` (APIs, stages, routes and their integrations), `awsemu api invoke API [STAGE] METHOD PATH` (call a deployed stage locally without working out the invoke host by hand; the emulator routes `{api}.execute-api.{region}.amazonaws.com`, so awsemu sets that host), the invoke URL in `env`/`overview`, and APIs in seeds. Pairs with `lambda deploy --watch` for a local edit-and-call loop. For WebSocket APIs, `api ws send CONNECTION 'msg'` through the **API Gateway Management API** (97.0%), to test code that pushes to connected clients. Done: `api ls`, `api routes`, `api invoke` (Host routing), APIs in seeds (`function:` quick create or `openapi:`). Not done: `api ws send` waits for the emulator's WebSocket data plane; the invoke URL is in `api ls`, not in `env` (one URL per API and stage).
- ✅ **Cognito user pools** (94.4%, 53 open; Lambda triggers are among the known gaps): `awsemu cognito pool create`, `user add EMAIL --password` (confirmed, no email step), `token USER` (InitiateAuth, printing ID/access tokens, or `--export` as variables for curl and tests), and pools, clients and users in seeds. A pytest fixture that returns a signed-in user. Say clearly which triggers the emulator does not invoke yet. **Identity pools** (Cognito Identity, 94.1%) too: `cognito credentials USER` exchanges the user's token for temporary AWS credentials, the way web and mobile apps get them. Done: `cognito pool create`, `ls`, `user add`, `users` and `token` (with `--export` and `--json`), pools in `overview`, `ui`, `describe` and completion; `user_pools:` in seeds (users with `password` or `password_env`, an optional identity pool with an authenticated role; export of pools and clients, not users); `cognito credentials` (identity pool credentials, `--export`, `--json`); the `aws_cognito_user` fixture; the triggers table in docs/services.md (PreSignUp, PostConfirmation, PreAuthentication, PreTokenGeneration, UserMigration and CustomMessage on sign-up are invoked; PostAuthentication and custom auth challenges aren't). Not done: `seed import` of pools (users are personal data), triggers in seeds, an unauthenticated role for identity pools, PreTokenGeneration V2 and CustomEmailSender (not checked).
- ✅ **CloudWatch Logs** (95.1%, 190 open): `awsemu cwlogs ls` and `awsemu cwlogs tail GROUP [--follow] [--filter PATTERN]`, under `cwlogs` because `awsemu logs` is the emulator's own log. `lambda logs` already existed and now shares the tail code. Log groups were already in `overview` and the UI tree; there's no separate UI logs pane (the emulator writes little to CloudWatch Logs, and Lambda output isn't sent there).

### Next: services that are configuration people seed

- ✅ **KMS** (95.8%) keys and aliases in seeds (so `alias/my-app` exists before the app starts), and `awsemu kms ls`. `seed import --profile` reads aliases and key policies (never key material). Done: `kms_keys:` in seeds (`aliases` with the first one naming the key, `description`, `key_spec`, `key_usage`, `policy`; idempotent, never deletes, a changed spec or usage fails the entry), `awsemu kms ls [--json]` (customer-managed keys only), keys in `overview`, `ui`, `watch`, `describe` (key and alias ARNs) and completion, `seed export`, snapshots and `seed import --profile` of aliases, descriptions and non-default policies (never key material; keys without an alias are skipped with a note). Checked on emulator 1.0.961: `CreateKey`, `CreateAlias`, `ListAliases`, `GetKeyPolicy`, `PutKeyPolicy` and `UpdateKeyDescription` work.
- ✅ **EventBridge Scheduler** (94.6%) and **Pipes** (93.9%) under `awsemu events`: `schedules`, `pipes`, and both in seeds, `describe` and `check`. Done: `awsemu events schedules [--group G] [--json]` and `awsemu events pipes [--json]` (named `schedules`/`pipes`, not `… ls`, like `events rules`), `schedules:` and `pipes:` in seeds (idempotent, never deletes, roles created or given with `role:`), both in `overview`, `ui`, `watch`, `describe` and completion, `seed export`, snapshots and `seed import --profile` (only targets and sources imported too). `check` needed nothing: it already maps Terraform `aws_scheduler_*`/`aws_pipes_*` and CloudFormation `AWS::Scheduler::*`/`AWS::Pipes::*` to the services by name, as it does for rules. Checked on emulator 1.0.961: `CreateSchedule` (needs a role trusting `scheduler.amazonaws.com`), `GetSchedule`, `ListSchedules`, `UpdateSchedule`, `CreateScheduleGroup`, `ListScheduleGroups`, `CreatePipe`, `DescribePipe`, `ListPipes` and `UpdatePipe` (conflicts while the pipe is still `CREATING`) work, and an SQS-to-SQS pipe moved a message; a `rate(1 minute)` and an `at()` schedule had not delivered after two minutes. A REST API stage named `v1` makes the emulator reject Pipes calls as ambiguous with API Gateway.
- ✅ **SES v2** (81.0%) and **SES** (93.0%): verified identities in seeds, and `awsemu ses sent [--to ADDR] [--follow]` to see the mail your code sent. Done as: `email_identities:` in seeds (an address or a domain, created through the SES API, which the SES v2 API also sees; the emulator verifies them a few seconds later without email or DNS), `awsemu ses identities [--json]`, and identities in `overview`, `ui`, `watch`, `describe`, completion, `seed export`, snapshots and `seed import --profile`. Checked on emulator 1.0.961: sending needs the sender and every recipient verified (except the `simulator.amazonses.com` addresses), and the emulator keeps sent mail nowhere readable (no endpoint, no file; `GetSendStatistics` only counts), so `ses sent [--to ADDR] [--follow] [--body] [--json]` reads the proxy's calls log and only shows mail sent through `proxy start --bodies` (SendEmail and SendRawEmail, both APIs). Templated and bulk sends aren't shown. `awsemu proxy cost` prices sent mail.
- ✅ **AppConfig** (98.1%, data plane 100%): applications, profiles and hosted versions in seeds, and `awsemu appconfig get APP ENV PROFILE` to read what the app would see. Done as: `appconfig:` in seeds (applications with `environments` and hosted `profiles` with `type`, `content` and `content_type`; idempotent, never deletes; it deploys the latest version to each listed environment), `awsemu appconfig ls [--json]` and `get APP ENV PROFILE [--json]`, applications in `overview`, `ui`, `watch`, `describe` and completion, `seed export`, snapshots and `seed import --profile` (hosted profiles with their content, with a note about secrets), and `proxy cost` for data-plane requests. Checked on emulator 1.0.961: the data plane serves nothing (`ResourceNotFoundException: Deployment not found`) until a deployment exists, so a seed must deploy; the predefined `AppConfig.AllAtOnce` strategy exists but bakes 10 minutes (state `BAKING`, the environment refuses another deployment, though the data plane already serves the content), so seeds use their own zero-duration, zero-bake strategy, which completes at once; feature-flag content is validated (`Invalid 'Content' data`) and stored with `_createdAt`/`_updatedAt` stamps that the data plane strips; identical content creates no new version; names work as data-plane identifiers.
- ✅ **Firehose** (95.3%): delivery streams in seeds and `overview`, and `awsemu firehose put` with `--file`, like `kinesis put`. Done as: `delivery_streams:` in seeds (S3 destination with prefix, buffering and compression, an optional Kinesis stream as source, an optional role; idempotent, updated through `UpdateDestination`, never deleted, a changed source fails the entry), `awsemu firehose ls [--json]` and `awsemu firehose put STREAM [DATA] [--file FILE] [--json]` (`--file` sends a record per line with `PutRecordBatch`, 500 at a time, and exits 1 on failed records; unlike `kinesis put`, whose `--file` is one record), and delivery streams in `overview`, `ui`, `watch`, `describe`, completion, `iam policy`, `proxy cost`, `seed export`, snapshots and `seed import --profile`. Checked on emulator 1.0.961: `CreateDeliveryStream` needs an existing bucket and a role that exists and trusts `firehose.amazonaws.com` (and, for a Kinesis source, is allowed to read the stream), ACTIVE after about 3 s; `DescribeDeliveryStream`, `ListDeliveryStreams` (paged by `Limit`, no boto3 paginator), `UpdateDestination`, `PutRecord` and `PutRecordBatch` work; `PutRecord` is refused on a Kinesis-sourced stream; HTTP endpoint and Redshift destinations are accepted (other destinations out of scope for seeds); **records never reached the S3 bucket** within 200 s with a 60 s buffer, so the emulator stores the stream but doesn't deliver.

### Then: data, containers and infrastructure, by demand

- ✅ **CloudFormation**: `awsemu stack deploy TEMPLATE`, `stack events NAME --follow`, `stack outputs NAME`. Its score is low (18.9% single-service, 715 open issues, and several "stack reports completion but provisions nothing" cases), so the command must check what a stack really created and say so, and `check` should warn about resource types known to be missing. Until it's better, seeds stay the recommended way to create state. Done as: `awsemu stack deploy TEMPLATE [--name N] [--param K=V]` (a change set, so a stack that exists is updated and "no changes" says so; a rolled-back stack is deleted first; prints the events as they happen), `stack events NAME [--follow]`, `stack outputs NAME`, `stack ls` and `stack rm`, all with `--json`; `describe`, `overview`, `watch`, `ui` and shell completion know stacks. After the stack finishes, `deploy` looks for each resource in its own service (SQS, SNS, S3, DynamoDB, Lambda, IAM roles, SSM, Secrets Manager, Kinesis, EventBridge rules and archives, Step Functions, log groups, KMS, CloudTrail trails) and exits 1 with a warning if one isn't there. `check` warns about the types in `KNOWN_MISSING`. No `stacks:` seed section: seeds stay the way to create state. Findings (emulator 1.0.961, about 90 resource types deployed one by one): most work, and failures roll back with the real error; six types reach `CREATE_COMPLETE` without creating anything (`AWS::SES::Template`, `AWS::CloudTrail::Trail`, `AWS::CloudTrail::EventDataStore`, `AWS::Events::Archive`, `AWS::Kinesis::StreamConsumer`, `AWS::Lambda::Url`), `deploy` looks up the trail and the archive (reported missing) and says "known gap" for the other four (their physical ids are made up, or there is no simple lookup). Several types the emulator's issue list says are never provisioned (X-Ray groups, CodePipeline, MSK configurations, ELBv2 target groups) work on this version, which is why the list is measured, not copied from the issues.
- ✅ **ECR** (90.4%) and **ECS** (86.2%): `awsemu ecr login` (Docker credentials for the local registry, if the emulator serves the registry API) and `ecs ls`. Done as: `awsemu ecr ls [--json]`, `ecr login [--print]` (`docker login --username AWS --password-stdin` with the token through stdin; on a certificate error it prints the one-time `certs.d` or `insecure-registries` steps) and `awsemu ecs ls [--cluster C] [--json]` (clusters with services and counts; tasks for one cluster); `repositories:` in seeds (`scan_on_push`, `tag_mutability`, `lifecycle_policy`; idempotent, never deletes, never images, also in `seed export`, snapshots and `seed import --profile`); repositories and clusters in `overview`, `ui`, `watch`, `describe`, completion and `iam policy`. No ECS seed section (services and task definitions belong in infrastructure code). Findings (emulator 1.0.961): the ECR control plane works, including lifecycle policies and the layer upload and `PutImage` calls; `GetAuthorizationToken` returns `AWS:PASSWORD` and the proxy endpoint `https://127.0.0.1:PORT`, where the emulator serves a **read-only** Docker registry (`GET`/`HEAD` on `/v2/...`, Basic auth, `405 UNSUPPORTED` for `POST` and `PUT`): `docker login` and `docker pull` of an image put through the API work, `docker push` of new layers fails with "the operation is unsupported". Docker trusts 127.0.0.0/8 without the emulator's CA, so no system change is needed on 127.0.0.1 (other hosts need the CA in `/etc/docker/certs.d/HOST:PORT/ca.crt` or an `insecure-registries` entry). `repositoryUri` is `ACCOUNT.dkr.ecr.REGION.localhost/NAME` without the port, so images are pulled from `127.0.0.1:PORT/NAME`. ECS stores and lists clusters, task definitions and services, but runs nothing: `RunTask` on an EC2 cluster fails ("No Container Instances"), Fargate tasks stay `PROVISIONING`/`PENDING` with `runningCount` 0 and no container starts.
- ✅ **Athena** (91.5%) and **Glue** (86.1%): `awsemu athena query SQL` with results as a table, and Glue databases and tables in seeds. Done as: `glue_databases:` in seeds (database `description`; tables with an `s3://` `location`, `format` csv, json or parquet, `header` for csv, ordered `columns` and `partitions`; idempotent, `updated` when location, format, header, columns or partition keys differ, never deletes, never data; also in `seed export`, snapshots and `seed import --profile`, where tables of another SerDe or delimiter are skipped with a note), `awsemu glue ls [--json]`, and `awsemu athena query SQL [--database] [--workgroup] [--output] [--file PATH|-] [--timeout] [--json|--csv]` (table by default; waits for the query; exits 1 with Athena's `StateChangeReason` and the query id); Glue databases and Athena workgroups in `overview`, `ui`, `watch`, `describe`, completion and `iam policy` (the proxy log now names `DatabaseName` and `WorkGroup`). No Athena seed section (workgroups are infrastructure) and no Athena cost (billed per TB scanned, which only the response body shows). Findings (emulator 1.0.961): **Athena really runs the SQL** (Trino syntax, engine version 3) over the S3 objects a Glue table points at: constant `SELECT`, `SELECT *`, `WHERE`, `ORDER BY`, `GROUP BY` with `count`/`sum` over a CSV table (with `skip.header.line.count`) and a JSON-lines table returned the right rows with typed columns (`integer`, `varchar`, `double`, `bigint`) and a real `DataScannedInBytes`; a query goes `QUEUED` to `RUNNING` to `SUCCEEDED` in about 0.5 s; results are written to the output location as `ID.csv` (quoted CSV with a header line) plus `ID.csv.metadata`; the output bucket is created by the emulator when missing, and a query with no output location anywhere is refused (so awsemu falls back to `s3://awsemu-athena-results/` when the workgroup has none); `CREATE EXTERNAL TABLE` through Athena creates the Glue table (and writes an empty `.txt`); a syntax error is refused by `StartQueryExecution` (`InvalidRequestException`) while a missing table fails the query (`TABLE_NOT_FOUND` in `StateChangeReason`); `GetQueryResults` returns the column names as the first row of the first page only (`MaxResults` and `NextToken` work); `primary` exists, a missing workgroup is `InvalidRequestException`, `ListNamedQueries` is empty. Glue: databases, tables, `UpdateTable` (new `VersionId`), partitions and `BatchCreatePartition` work; a `default` database always exists (export leaves it out when empty); errors are `AlreadyExistsException` and `EntityNotFoundException`. Not tried: querying Parquet files and partitioned tables (partitions aren't created by seeds).
- ✅ **RDS** (73.8%) and **RDS Data API** (82.2%), **ElastiCache** (85.7%): only `overview`/`describe` support until the scores improve; say in `check` what doesn't work. Done as: `rds` (DB instances, clusters as `cluster:NAME`) and `elasticache` (cache clusters, `replicationgroup:NAME`, `serverlesscache:NAME`) in `overview`, `ui`, `watch`, `describe ARN`, completion and `iam policy`; no commands and no seed sections. `check` prints, and `check --json` has as `note`, what doesn't work in `rds`, `rds-data` and `elasticache` (`check.NOTES`, with the emulator version). Checked on emulator 1.0.961: RDS instances (postgres 18.3, mysql 8.4.4) and an `aurora-postgresql` cluster are created and `available` in about 5 s, and a **real MySQL or PostgreSQL server listens** on the endpoint's random port, but with `--docker` the port isn't published (reachable only from inside the container's network); the Data API **runs real SQL** (PostgreSQL dialect, typed records, SQLState errors) once `EnableHttpEndpoint` is set; ElastiCache redis clusters, replication groups and serverless caches (TLS) run a **real Redis** (`PING` gave `+PONG`), with the same unpublished ports; **memcached is only a record** (nothing listens, the node host name doesn't resolve). Open: try `--native`, where the ports may be reachable; then a seed section and commands may be worth it.
- ✅ **ACM** (97.3%), **Route 53** (90.0%), **CloudWatch metrics and alarms** (95.8%), **X-Ray** (93.4%), **S3 Tables** (98.5%) and **S3 Vectors** (98.8%): seed sections and `overview`/`describe`, no new commands unless asked. Done as: ACM, Route 53, CloudWatch alarms (`certificates:`, `hosted_zones:` and `alarms:` in seeds, also in `seed export`, snapshots and `seed import --profile`; `overview`, `ui`, `watch`, `describe`, completion and `iam policy` know them; findings on emulator 1.0.1024 in docs/services.md: requested certificates never leave `PENDING_VALIDATION` for `ISSUED` (they turn `FAILED` after about 3 s, imported ones are `ISSUED`), Route 53 answers no DNS queries, alarms are evaluated against the metrics put and SNS delivery of their actions is unconfirmed; botocore 1.44.15 and 1.44.18 use the same protocols for these services). X-Ray, S3 Tables and S3 Vectors: `sampling_rules:` (X-Ray; groups are listed and described but not in seeds, as a service has one seed section), `table_buckets:` (namespaces and Iceberg tables, no data or columns) and `vector_buckets:` (indexes: dimension, distance, data type; a different existing index is `failed`; never vectors) in seeds, also in `seed export`, snapshots and `seed import --profile`; `overview`, `ui`, `watch`, `describe`, completion and `iam policy` know them (S3 Tables resources by the ARN in the URL, the rest `*`: their names travel in the body). Findings on emulator 1.0.1031 in docs/services.md: trace segments come back in summaries, batches and the service graph; no X-Ray daemon (no UDP socket); Athena can't query S3 tables (`CATALOG_NOT_FOUND`); S3 Vectors `QueryVectors` returns the nearest vectors first; botocore 1.44.15 and 1.44.18 use the same protocol (`rest-json`) for all three.
- ✅ **Bedrock runtime** (64.7%) and **Bedrock Agent runtime** (94.3%): find out what the emulator answers to InvokeModel and Converse (no real model runs locally), and document what you can test with it (request shapes, errors, throttling via proxy faults) and what you can't. Done as: a Bedrock section in docs/services.md (what each API answers, what you can and can't test, the fault commands), `examples/bedrock` (Converse with a retry handler and pytest tests using `aws_faults`), a `bedrock-runtime` note in `awsemu check` and a real-emulator test; no commands, seed sections or `overview` rows. Findings (emulator 1.0.1031; botocore 1.44.15 and 1.44.18 use `rest-json` for all four Bedrock services): **responses are canned**, the same for every prompt ("No language model runs in this emulator..."), with a real shape (`Converse`: message, `stopReason`, usage about one token per word, `metrics`; `ConverseStream` and `InvokeModelWithResponseStream` are event streams boto3 reads; Claude, Nova and Llama bodies are schema-checked); `toolConfig` gets a `toolUse` for the first tool (or the `toolChoice` one) with placeholder arguments; `ApplyGuardrail` and `Converse` apply a guardrail's word policy; **embeddings are refused** (`ModelErrorException` 424), retired models are `ResourceNotFoundException`, unknown ids and malformed bodies `ValidationException`; `Retrieve` finds nothing, `RetrieveAndGenerate` is canned, and **`CreateAgent` is `AccessDeniedException`** (Maintenance Mode, as AWS says to new accounts), so agents can't be run. The emulator never throttles: inject it with the proxy. `throttle` gave Bedrock `TooManyRequestsException` (429), not `ThrottlingException`: fixed, the proxy's `throttle` now answers each rest-json service with the throttling error its botocore model defines (162 of 270 say `ThrottlingException`); boto3 retried it and `ModelNotReadyException`, 5xx and resets, not `ModelTimeoutException` or `ModelErrorException`. No listing in `overview`: agents can't exist and foundation models are static. Open: `[resource]` fault rules can't match a model id (the proxy log has no resource for Bedrock calls); `throttle` could answer `ThrottlingException` for the Bedrock services.

### For every new service

- ✅ `check` knows its operations' fidelity, the proxy's cost estimate has its prices, `iam policy` covers it, `seed import --profile` reads it (read-only, with the same care for secrets), and the MCP server exposes it. Checked for every service added in v0.15: `check` and the MCP server cover them generically; every one has its `iam policy` ARN template; `proxy cost` and `seed import` are hooks or say why not in the registry's `missing` (volume-based prices the calls log can't show; secrets in API definitions; personal data in user pools; infrastructure-only or listing-only services).
- ✅ Real-emulator tests for each command in CI, like the existing services. Every v0.15 service has one in `tests/test_real.py`, run in CI against the newest emulator (on a shared emulator, so they assert only on their own resources).
- ✅ A `docs/services.md` section per service, with what the emulator does not support yet and a link to the score. Each says what the emulator version it names does and doesn't do; the guide's introduction links to the fidelity tests and `awsemu fidelity SERVICE` for the current score.

---

## v0.16 — More services: APIs, search, streaming and AI 🚧

Goal: the next group of services, taken from the "ideas" list, with the same treatment as v0.15 (commands, seeds, `overview`, `describe`, `watch`, the UI, completion, `check`, IAM, cost, `seed import`, MCP, real-emulator tests and docs). Scores are single-service tests passed for emulator v1.0.629.

### Done (commands, registry, overview/describe, watch, completion)

- ✅ **AppSync** (88.4%): `awsemu appsync ls` / `appsync query API 'GRAPHQL'` — GraphQL APIs registered, query via boto3 `graphql` operation.
- ✅ **OpenSearch** (83.8%) / **OpenSearch Serverless** (97.6%): `awsemu opensearch ls` — domains and collections registered.
- ✅ **MSK (Kafka)** (80.3%) / **MSK Connect** (100%): `awsemu msk ls` — clusters and connectors registered.
- ✅ **IoT Core** (69.2% control plane; 96.2% data plane): `awsemu iot ls` / `awsemu iot publish TOPIC MSG` — things, policies, certificates and data plane publish registered.
- ✅ **Step Functions activities**: `awsemu sfn activity work ARN --run CMD` — local activity worker registered.
- ✅ **Lex v2** (models 84.6%, runtime 100%): `awsemu lex ls` / `awsemu lex say BOT 'text'` — bots registered.
- ✅ **AI services**: Polly (96.9%), Comprehend (81.0%), Rekognition (77.4%), Textract (66.7%), Translate (60.0%): `awsemu polly ls` / `comprehend ls` / `rekognition ls` / `textract ls` / `translate ls` — registered.

### In progress / remaining

- ⬜ **Seed sections** for the remaining v0.16 services (apply/export/import not yet implemented): Lex v2 bots and the AI services (Polly, Comprehend, Rekognition, Textract, Translate). AppSync, OpenSearch, MSK and IoT Core already have theirs.
- ✅ **Real-emulator tests** in CI for each v0.16 service command (`test_appsync_seed_ls_and_export`, `test_opensearch_seed_ls_and_export`, `test_msk_seed_ls_and_export`, `test_iot_seed_ls_and_export`, `test_ai_services_ls`, `test_sfn_activity_work`).
- ✅ **Docs sections** in docs/services.md per service with scores and limitations (AppSync, OpenSearch, MSK, IoT Core, AI services and Step Functions activities are covered).
- ⬜ **Check / IAM / cost / seed import / MCP** hooks for each v0.16 service: the generic hooks are covered, but `cost` still says "not yet" for Lex and the AI services and `describe` is missing for the AI services.

---

## v0.17 — More services: the rest of a typical account 🚧

Goal: the services found in a typical AWS account that v0.15 and v0.16 don't cover, mostly as seed sections and `overview`/`describe`/`check` support, with new commands only where awsemu adds something over `call`. Same evidence as above.

### Done (commands, registry, overview/describe, watch, completion)

- ✅ **Cloud Control API** (94.1%): `awsemu cloudcontrol ls` — generic resource listing without per-service code.
- ✅ **Resource Groups Tagging API** (85.2%) / **Resource Groups** (100%): `awsemu tags ls` / `awsemu tags get ARN` — every resource with a tag across services.
- ✅ **STS** (90.9%): `awsemu sts whoami` / `awsemu sts assume ROLE` — caller identity and role assumption.
- ✅ **CloudTrail** (95.0%): `awsemu cloudtrail ls` / `cloudtrail trail NAME` — management events. Seed section `trails` (apply/export).
- ✅ **EC2 networking** (EC2 70.9%): `awsemu ec2 ls` — VPCs, subnets, security groups.
- ✅ **Elastic Load Balancing v2** (90.7%): `awsemu elbv2 ls` — load balancers and target groups.
- ✅ **Auto Scaling** (88.3%): `awsemu autoscaling ls` — Auto Scaling groups.
- ✅ **EKS** (84.3%): `awsemu eks ls` — clusters. Seed section `eks_clusters` (apply/export).
- ✅ **Batch** (92.3%): `awsemu batch ls` — job queues.
- ✅ **Elastic Beanstalk** (83.0%): `awsemu elastic-beanstalk ls` — applications.
- ✅ **CloudFront** (88.8%): `awsemu cloudfront ls` — distributions.
- ✅ **WAFv2** (93.1%): `awsemu wafv2 ls` — web ACLs.
- ✅ **Route 53 Resolver** (96.1%): `awsemu route53-resolver ls` — resolver endpoints.
- ✅ **Cloud Map** (98.9%): `awsemu cloud-map ls` — namespaces.
- ✅ **CodeBuild** (95.3%): `awsemu codebuild ls` — projects.
- ✅ **CodePipeline** (95.1%): `awsemu codepipeline ls` — pipelines.
- ✅ **CodeDeploy** (96.9%): `awsemu codedeploy ls` — applications.
- ✅ **CodeCommit** (85.9%): `awsemu codecommit ls` — repositories. Seed section `codecommit_repositories` (apply/export).
- ✅ **CodeArtifact** (86.0%): `awsemu codeartifact ls` — domains.
- ✅ **CodeConnections** (98.2%): `awsemu code-connections ls` — connections.
- ✅ **Verified Permissions** (100%): `awsemu avp ls` / `awsemu avp check` — Cedar policy stores.
- ✅ **IAM Identity Center** (SSO admin 92.1%): `awsemu identity-center ls` — instances. Seed section `sso_admin_instances` (apply/export/import).
- ✅ **Private CA** (99.3%): `awsemu private-ca ls` — certificate authorities. Seed section `acm_pca_certificate_authorities` (apply/export/import).
- ✅ **Directory Service** (93.9%): `awsemu directory-service ls` — directories. Seed section `directory_service_directories` (apply/export/import).
- ✅ **DynamoDB Streams** (93.3%): `awsemu ddb-streams ls` — change records.
- ✅ **Redshift** (94.9%): `awsemu redshift ls` — clusters. Seed section `redshift_clusters` (apply/export/import).
- ✅ **EMR** (90.2%): `awsemu emr ls` — clusters. Seed section `emr_clusters` (apply/export/import).
- ✅ **Managed Flink** (96.9%): `awsemu managed-flink ls` — applications. Seed section `managed_flink_applications` (apply/export/import).
- ✅ **MWAA** (100%): `awsemu mwaa ls` — environments. Seed section `mwaa_environments` (apply/export/import).
- ✅ **Kinesis Video** (100%): `awsemu kinesisvideo ls` — streams. Seed section `kinesis_video_streams` (apply/export/import).
- ✅ **Keyspaces** (83.3%): `awsemu keyspaces ls` — keyspaces. Seed section `keyspaces_keyspaces` (apply/export/import).
- ✅ **DocumentDB Elastic** (95.7%): `awsemu documentdb-elastic ls` — clusters. Seed section `documentdb_elastic_clusters` (apply/export/import).
- ✅ **Neptune Analytics** (97.7%): `awsemu neptune-graph ls` — graphs. Seed section `neptune_graphs` (apply/export/import).
- ✅ **MemoryDB** (73.0%): `awsemu memorydb ls` — clusters. Seed section `memorydb_clusters` (apply/export/import).
- ✅ **Amazon MQ** (77.1%): `awsemu mq ls` — brokers. Seed section `amazon_mq_brokers` (apply/export/import).
- ✅ **SageMaker** (85.1%): `awsemu sagemaker ls` — notebooks. Seed section `sagemaker_notebooks` (apply/export/import).
- ✅ **EFS** (94.9%): `awsemu efs ls` — file systems. Seed section `efs_file_systems` (apply/export/import).
- ✅ **EBS direct APIs** (100%): `awsemu ebs-direct ls` — snapshots. Seed section `ebs_snapshots` (apply/export/import).
- ✅ **Backup** (69.4%): `awsemu backup ls` — vaults. Seed section `backup_vaults` (apply/export/import).
- ✅ **Data Lifecycle Manager** (97.1%): `awsemu dlm ls` — lifecycle policies. Seed section `dlm_policies` (apply/export/import).
- ✅ **Config** (90.9%): `awsemu aws-config ls` — configuration recorders. Seed section `config_configuration_recorders` (apply/export/import).
- ✅ **GuardDuty** (96.4%): `awsemu guardduty ls` — detectors. Seed section `guardduty_detectors` (apply/export/import).
- ✅ **Security Hub** (82.8%): `awsemu securityhub ls` — hub. Seed section `securityhub_hub` (apply/export/import).
- ✅ **CloudWatch Synthetics** (87.1%): `awsemu synthetics ls` — canaries. Seed section `synthetics_canaries` (apply/export/import).
- ✅ **RUM** (90.8%): `awsemu rum ls` — app monitors. Seed section `rum_app_monitors` (apply/export/import).
- ✅ **Budgets** (94.4%): `awsemu budgets ls` — budgets. Seed section `budgets_budgets` (apply/export/import).
- ✅ **Detective** (93.3%): `awsemu detective ls` — graphs. Seed section `detective_graphs` (apply/export/import).

### In progress / remaining

- ✅ **Seed schema** for all v0.17 services completed (SECTIONS tuple deduplicated, FIELDS dict fixed, APPLY_ORDER aligned) — all 103 sections now have field definitions
- ✅ **Seed hooks** (apply/export/import implementation in service modules) for all v0.17 services completed: Batch, CodeArtifact, CodeConnections, Verified Permissions, IAM Identity Center, Private CA, Directory Service, EMR, Managed Flink, DocumentDB Elastic, SageMaker, EFS, EBS, Backup, DLM, Config, GuardDuty, Security Hub, CloudWatch Synthetics, RUM, Budgets, Detective. Done: CloudTrail, EC2, ELBv2, Auto Scaling, EKS, Elastic Beanstalk, CloudFront, WAFv2, Route 53 Resolver, Cloud Map, CodeBuild, CodePipeline, CodeDeploy, CodeCommit, Redshift, MWAA, Kinesis Video, Keyspaces, Neptune Analytics, MemoryDB, Amazon MQ.
- ⬜ **Real-emulator tests** in CI for each v0.17 service command
- ⬜ **Docs sections** in docs/services.md per service with scores and limitations
- ⬜ **Check / IAM / cost / seed import / MCP** hooks for each v0.17 service (every remaining hook is listed in the registry's `missing` with its reason; many `cost` hooks still say "not yet")

### Wait until the scores improve

- ⬜ Service Quotas (25.3%), Lake Formation (31.2%), Database Migration Service (35.0%), Redshift Serverless (46.7%), CloudFront KeyValueStore (0%): no commands yet; `check` warns when a project uses them. Look again with each new scores release (`awsemu fidelity --compare`).

---

## v0.18 — More services: recommended gaps 🚧

Goal: services that a review of all 438 service models in the emulator (and the 351 with fidelity tests) found commonly used, worth having, and not planned in v0.15 to v0.17. Same treatment and same evidence as above.

### Done (commands, registry, overview/describe, watch, completion)

- ✅ **Application Auto Scaling** (98.6%): `awsemu application-auto-scaling ls` — scalable targets registered. Seed section `application_auto_scaling_scalable_targets` (apply/export/import).
- ✅ **Transfer Family** (81.4%): `awsemu transfer-family ls` — SFTP servers registered. Seed section `transfer_family_servers` (apply/export/import).
- ✅ **Aurora DSQL** (78.7%) and **DAX** (92.6%): `awsemu aurora-dsql ls` / `awsemu dax ls` — clusters registered. Seed section `aurora_dsql_clusters` (apply/export/import); `dax_clusters` (apply/export/import).
- ✅ **IAM Access Analyzer** (85.7%): `awsemu iam-access-analyzer ls` — analyzers registered. Seed section `iam_access_analyzers` (apply/export/import).
- ✅ **Price List API** (92.7%): `awsemu price-list-api ls` — registered (no listable control-plane resources).
- ✅ **Resource Explorer** (92.6%): `awsemu resource-explorer ls` — indexes registered. Seed section `resource_explorer_indexes` (apply/export/import).
- ✅ **Organizations** (SSO OIDC 90.9%): `awsemu organizations ls` — accounts registered. Seed section `organizations_accounts` (apply/export/import).
- ✅ **ECR Public** (95.1%): `awsemu ecr-public ls` — repositories registered. Seed section `ecr_public_repositories` (apply/export/import).
- ✅ **Signer** (91.8%): `awsemu signer ls` — signing profiles registered. Seed section `signer_signing_profiles` (apply/export/import).
- ✅ **IAM Roles Anywhere** (97.2%): `awsemu iam-roles-anywhere ls` — trust profiles registered. Seed section `iam_roles_anywhere_profiles` (apply/export/import).
- ✅ **Network Firewall** (88.1%): `awsemu network-firewall ls` — firewalls registered. Seed section `network_firewall_firewalls` (apply/export/import).
- ✅ **Image Builder** (88.9%): `awsemu image-builder ls` — image pipelines registered. Seed section `imagebuilder_pipelines` (apply/export/import).
- ✅ **Lightsail** (89.2%): `awsemu lightsail ls` — instances registered. Seed section `lightsail_instances` (apply/export/import).
- ✅ **Amplify** (83.3%): `awsemu amplify ls` — apps registered. Seed section `amplify_apps` (apply/export/import).
- ✅ **Serverless Application Repository** (71.4%): `awsemu serverless-application-repository ls` — applications registered. Seed section `serverless_application_repository_applications` (apply/export/import).
- ✅ **SWF** (94.7%): `awsemu swf ls` — domains registered. Seed section `swf_domains` (apply/export/import).
- ✅ **Location Service** (places 96.3%, routes 86.5%, maps 64.3%): `awsemu location-service ls` — place indexes registered. Seed section `location_service_place_indexes` (apply/export/import).
- ✅ **Transcribe** (91.2%): `awsemu transcribe ls` — transcription jobs registered. Seed section `transcribe_transcription_jobs` (apply/export/import).
- ✅ **SageMaker runtime** (90.4%): `awsemu sagemaker-runtime ls` — endpoints registered. Seed section `sagemaker_runtime_endpoints` (apply/export/import).
- ✅ **Personalize runtime** (100%): `awsemu personalize-runtime ls` — campaigns registered. Seed section `personalize_runtime_campaigns` (apply/export/import).
- ✅ **Bedrock Data Automation** (100%): `awsemu bedrock-data-automation ls` — projects registered. Seed section `bedrock_data_automation_projects` (apply/export/import).
- ✅ **Bedrock AgentCore** (control 83.6%, runtime 75.0%): `awsemu bedrock-agentcore ls` — agent runtimes registered. Seed section `bedrock_agentcore_agent_runtimes` (apply/export/import).
- ✅ **IoT SiteWise** (99.1%): `awsemu iot-sitewise ls` — assets registered. Seed section `iot_sitewise_assets` (apply/export/import).
- ✅ **Greengrass v2** (97.5%): `awsemu greengrass-v2 ls` — core devices registered. Seed section `greengrass_v2_core_devices` (apply/export/import).
- ✅ **IoT TwinMaker** (100%): `awsemu iot-twinmaker ls` — workspaces registered. Seed section `iot_twinmaker_workspaces` (apply/export/import).
- ✅ **Lambda MicroVMs** (96.2%): `awsemu lambda-microvms ls` — registered (no listable control-plane resources).
- ✅ **EventBridge V2** (87.5%): `awsemu eventbridge-v2 ls` — event buses registered. Seed section `eventbridge_v2_event_buses` (apply/export).
- ✅ **End User Messaging** (SMS and voice, 85.5%): `awsemu end-user-messaging ls` — origination numbers registered. Seed section `end_user_messaging_origination_numbers` (apply/export).

### In progress / remaining

- ✅ **Seed schema** for all v0.18 services completed (SECTIONS, FIELDS and APPLY_ORDER include all 103 sections)
- ✅ **Seed hooks** (apply/export/import implementation in service modules) for all v0.18 services completed: Network Firewall, Application Auto Scaling, Transfer Family, DAX, IAM Access Analyzer, Price List API, Resource Explorer, Organizations, ECR Public, Signer, IAM Roles Anywhere, Image Builder, Lightsail, Amplify, Serverless Application Repository, SWF, Location Service, Transcribe, SageMaker Runtime, Personalize Runtime, Bedrock Data Automation, Bedrock AgentCore, IoT SiteWise, Greengrass v2, IoT TwinMaker, EventBridge V2, End User Messaging.
- ⬜ **Real-emulator tests** in CI for each v0.18 service command
- ⬜ **Docs sections** in docs/services.md per service with scores and limitations
- ⬜ **Check / IAM / cost / seed import / MCP** hooks for each v0.18 service (the registry lists every missing hook with its reason; `cost` is "not yet" for most of them)

- ⬜ **Reviewed and not planned** (niche for local development; `call` and `describe` already reach them): IVS and IVS real-time, MediaPackage v1/v2, HealthLake, Medical Imaging, Outposts, AppStream, B2B Data Interchange, CodeGuru Profiler, Network Monitor, Customer Profiles, Connect Campaigns, Chatbot, Control Catalog, Marketplace (catalog, discovery, metering), Partner Central, Billing (BCM data exports, recommended actions), Backup search, Resilience Hub v2, Chime SDK meetings.

### Under review for v0.19+ (common AWS services not yet registered)

- ⬜ **AWS CloudHSM** — HSM clusters; low priority for local dev
- ⬜ **AWS Global Accelerator** — accelerators and endpoint groups
- ⬜ **AWS Proton** — service templates and environments
- ⬜ **AWS App Runner** — services and VPC connectors
- ⬜ **AWS App Mesh** — meshes, virtual nodes, routers and gateways
- ⬜ **AWS Resource Access Manager** — resource shares and permissions
- ⬜ **AWS Service Catalog** — portfolios and products
- ⬜ **AWS Control Tower** — landing zones and accounts
- ⬜ **AWS License Manager** — license configurations and reports
- ⬜ **AWS Cost Explorer** — cost and usage data (read-only)
- ⬜ **AWS Connect** — contact centers, queues and routing profiles
- ⬜ **AWS WorkSpaces** — virtual desktops and bundles
- ⬜ **AWS WorkDocs** — document sites and users
- ⬜ **AWS WorkMail** — organizations and users
- ⬜ **AWS OpsWorks** — stacks and layers (Classic)
- ⬜ **Report upstream**: the emulator (checked up to 1.0.1024) accepts only the `json` protocol for Athena, but botocore 1.44.18 speaks `rest-json` to it, so every Athena call from current SDKs fails (`missing required header x-amz-target`). awsemu ships the `json` model for its own clients (`awsemu/models`); drop it once the emulator accepts `rest-json`.
- ⬜ **Regressions to report upstream** (same tests, fewer passing in v1.0.987 than in v1.0.629): Lambda core (34/37 → 17/37) and Neptune data (17/20 → 0/34). Check whether `awsemu` features that use them are affected, and open an emulator issue if one doesn't exist.
- ⬜ **Watch list, not ready** (score under 40%): S3 Control and access points (34.8%), Route 53 Global Resolver (37.5%), Storage Gateway (0%), Transcribe streaming (0%), Application Insights (27.3%). `check` warns when a project uses them.

---

## v0.19 — Features: the local development loop 🚧

Goal: make the daily loop (edit, run, look, fix) faster than against a real account.

### Done

- ✅ **`awsemu dev start`**: starts the emulator, applies the seed, starts the proxy, and watches for file changes (Lambda source folders, Step Functions definitions, OpenAPI specs, and seed file) with automatic redeploy on change. Ctrl+C cleanly stops all processes including the file watcher.
- ✅ **`awsemu event sample <type>`**: prints a realistic event (s3-put, sqs, ddb-stream, api-gw, eventbridge, sns, cognito-trigger) with ``--set key.path=value`` overrides and ``--json`` output.
- ✅ **Partial reset**: `awsemu reset [SERVICE|RESOURCE]` empties queues, buckets or tables (and optionally reapplies the seed for them) without restarting the emulator.
- ✅ **Lambda multi-language**: Node.js (package.json + npm), Java (Maven/Gradle), Go (go.mod + go build) packaging in `lambda deploy`, layers (`--layer`), container-image functions (`--package-type Image`), environment from `.env` (`--env-file`), and `lambda deploy --debug` for debugger attachment.
- ✅ **Hot reload** for Step Functions definitions (`sfn deploy FILE --watch`).
- ✅ **`awsemu s3 sync DIR s3://bucket --watch`**, for static sites and front ends served from S3.
- ✅ **Fake data**: `seed generate TABLE --rows N --from-schema FILE` fills tables, buckets and queues with realistic fake data.
- ✅ **DynamoDB**: `ddb import` (CSV and JSON lines), `ddb export` (CSV and JSON lines), `ddb query` with key conditions (`--pk`, `--sk`, `--sk-begins-with`).
- ✅ **Better error UX**: stable error codes (`AWSEMU-E001`…), examples in `--json` output, "did you mean" suggestions for unknown commands, usage examples under errors.
- ✅ **Other ways to run it**: Podman, remote emulator, Helm chart, kind guide — documented in `docs/running.md`.

### Done

- ✅ **EventBridge rules hot reload**: seed file watcher triggers `awsemu seed apply --section rules` on change (OpenAPI and state machines already done)

### Done

- ✅ **Follow a request across services**: `awsemu trace` joins the proxy's calls, CloudWatch Logs and Step Functions history into one timeline with filtering, follow mode, and JSON output.

### Done

- ✅ **DynamoDB item editor in the TUI**: view table items, edit attributes (key attributes read-only), create new items. Keys: e edit, n new, d delete, r refresh.

### Done

- ✅ **Web UI**: `awsemu ui --web` serves the same TUI views on http://127.0.0.1:8080 (configurable host/port) via textual-web.

### Done

- ✅ **Infrastructure as code (wrappers)**: `awsemu tf` and `awsemu cdk` drop-in wrappers for Terraform and CDK.
- ✅ **Infrastructure as code (seed generation)**: `seed from-terraform`, `seed from-cdk`, `seed from-sam` for generating seeds from IaC.

### Remaining (complex, for v0.19+)

- (none remaining for v0.19)

---

## v0.20 — Features: testing, CI and safety 🚧

Goal: tests that catch more, CI that explains failures, and fewer surprises when moving to AWS.

### Done

- ✅ **API coverage**: `awsemu coverage` lists which AWS operations your test suite used (from the proxy log), and which of the operations your code calls (from `check`) no test exercises.
- ✅ **Snapshots between tests**: `awsemu snapshot diff A B` to see what changed between two snapshots.
- ✅ **Chaos profiles**: `proxy start --chaos light|heavy` adds random throttling, timeouts and 5xx answers with a replayable seed.
- ✅ **Latency profiles**: `proxy start --latency REGION|PROFILE` adds realistic latency to every call.
- ✅ **Bug reports upstream**: `awsemu issue draft CALL` writes a minimal reproduction for an AWS Emulator issue.
- ✅ **Reproduction bundle**: `awsemu bundle pack`/`awsemu bundle open` packs seed, snapshot, settings and proxy log into one file.

### Remaining

- ⬜ **IAM enforcement in the proxy**: `proxy start --enforce-iam POLICY.json` denies calls a policy wouldn't allow.
- ⬜ **Parallel tests**: pytest-xdist support (one emulator per worker, or one shared emulator with a resource prefix per worker).
- ⬜ **Record on AWS, replay locally**: record a session with shadow mode, replay it against the emulator as a regression test (`proxy calls --as-pytest`).
- ⬜ **A CI report**: GitHub Action job summary with calls, faults, operations covered and emulator errors; uploads HAR on failure.
- ⬜ **Secrets in seeds**: warn when a seed, snapshot or HAR file holds what looks like a real secret or account ID (plus a pre-commit hook).
- ⬜ **Observability**: export proxy calls as OpenTelemetry spans, Prometheus endpoint, `awsemu top` for live rates.
- ⬜ **More for agents**: MCP resources (seeds, snapshots, call log) and prompts ("why does this call fail?"), one emulator per agent session.

---

## v0.21 — Coming from LocalStack 🚧

Goal: someone with a LocalStack setup moves to AWS Emulator in minutes, without rewriting scripts.

### Done

- ✅ **Drop-in commands**: `awsemu shims install` installs `awslocal`, `tflocal` and `cdklocal` wrappers that point AWS CLI, Terraform and CDK at the emulator.
- ✅ **`awsemu migrate localstack`**: reads `docker-compose.yml`, `LOCALSTACK_*` and `SERVICES`/`PERSISTENCE` variables and init hooks, and writes `awsemu.toml`, a seed and the matching `compose` service; it prints what has no equivalent.
- ✅ **Compatible environment**: honours `LOCALSTACK_HOST`, `AWS_ENDPOINT_URL` and `localhost.localstack.cloud`-style hostnames where cheap, with a warning that says the awsemu way.

### Remaining

- ⬜ **A migration guide** in the docs: a table of services and features with their equivalent (or "not yet"), from the fidelity scores, and the differences in behaviour that matter (ports, TLS, persistence, IAM).

---

## v1.0 — Stable distribution ⬜

Goal: install and upgrade anywhere with one command.

- ⬜ **Final name, right before publishing.** "aws-emulator-cli" uses the AWS trademark; for an unofficial project on PyPI and Homebrew it may cause problems or be mistaken for something official. Choose the name, check it's free on PyPI, Homebrew and GitHub, apply it with the v0.7 script and publish straight away, so nobody takes it in between.
- ✅ Automatic GitHub releases from `CHANGELOG.md` (wheel and sdist attached).
- ⬜ Publishing on **PyPI** (`pipx install <name>`).
- ⬜ Publishing the **Testcontainers modules** on Maven Central and npm, with the final name (today `io.github.skaidan:aws-emulator-testcontainers` and `aws-emulator-testcontainers`, which `scripts/rename.py` doesn't change: they don't carry the package name).
- ⬜ A **Homebrew tap** and standalone binaries (PyInstaller) for those without Python.
- ⬜ A **prebuilt Docker image** (multi-arch, on GitHub Container Registry), one tag per emulator version, so macOS and Windows users don't build it themselves. The emulator's source is CC0 (Apache 2.0 in `vendor/`); check the license and notice files in AWS's package before redistributing it.
- ⬜ **Upgrade notes** for each release in the docs, and a "what changed for me" summary when upgrading awsemu itself.
- ⬜ Semantic versioning and a stability promise (the output is fixed in v0.7).
- ✅ Documentation in `docs/`: getting started, services, testing and CI, troubleshooting, architecture and a reference generated from the code.
- ⬜ **Security of awsemu itself**: a threat model for the proxy, its admin token, `--host`, shadow mode and `seed import` against real accounts (in SECURITY.md); fuzzing of the parsers and of requests to the proxy; `pip-audit`/OSV in CI; releases signed with Sigstore on top of the build attestation.
- ⬜ **Hard environments**: install without network from a downloaded bundle (wheels plus the emulator), corporate proxies with their own CA (`HTTPS_PROXY`, `SSL_CERT_FILE`, `--ca-bundle`), Linux ARM and Windows ARM in the CI matrix, and rootless containers (Docker rootless, Podman).
- ⬜ **Performance budgets in CI**: fail the build when startup, `awsemu --version`, `env` or the proxy's added latency get more than 10% worse than the last release, so what v0.14 gains isn't lost.
- ⬜ A documentation website (MkDocs) with guides: "integration tests with pytest", "CI with GitHub Actions" and "Node and Java against the emulator".

---

## Gaps found in the roadmap review (2026-12-30) ⬜

Additions from a pass over the code, CI and docs on 2026-12-30. They aren't tied to a version yet; slot them into v0.19–v1.0 as priority decides.

### Compatibility and support

- ⬜ **A botocore protocol matrix in CI**: v0.15.4 showed that a botocore release can change a service's wire protocol (Athena moved to `rest-json` and the emulator only speaks `json`) and break every call from current SDKs. Test the oldest supported botocore (`>=1.34`), the latest release and its pre-releases on every pull request; have `awsemu doctor`/`check` warn when the installed botocore's protocol for a service differs from what the selected emulator version accepts; and list the bundled models (`awsemu/models/`) with the emulator versions that need them and when each can be dropped.
- ⬜ **A Python and platform support policy**: classifiers and CI cover 3.11–3.13 while 3.14 is out; add 3.14 to the matrix, state the oldest supported Python and when each version is dropped, and cover ARM Linux and Windows in the matrix.
- ⬜ **Real-emulator tests beyond Ubuntu native**: the `real-emulator` job only runs the Linux `.deb` natively; add Docker-mode real tests on macOS and Windows (how most users there run it) and a scheduled run against the newest emulator release's Docker image.
- ⬜ **Test against emulator pre-releases**: the watch workflow only notices a release after it ships. Run the compatibility suite against release candidates or a nightly build when one exists, so a breaking change is reported before release rather than on the next commit.

### Seeds, snapshots and data

- ⬜ **`seed apply --dry-run` and `--section`**: applying a seed is the one step with no plan mode (export and import already take `--section`). Print what would be created, updated, left unchanged or fail without touching the emulator, and let a large seed be applied one section at a time.
- ⬜ **Seed format versioning and migration**: `VERSION = 1` exists but there is no migration path. Define the compatibility promise, add `awsemu seed upgrade` (or an automatic upgrade) for future format changes, and a test that old seeds keep validating.
- ⬜ **Deterministic fake data**: `seed generate` uses the global `random` and `datetime.now()`, so two runs produce different files and tests can't pin them. Add `--seed N` (and a `--now` anchor), plus foreign-key references (`foreign_key: table.column`) so rows generated across tables join up.
- ⬜ **Snapshot hygiene**: snapshots pile up in the home folder; `snapshot ls` shows when each was made but not its size, and there is no expiry or pruning; add size metadata, `snapshot prune` and a warning for large object folders.

### Proxy, trust and cost

- ⬜ **A certificate trust helper for non-AWS tools**: `env --sdk` covers node, java, rust and dotnet, but browsers, curl, Python `requests`/certifi, Git and OS certificate stores still need manual steps; add `awsemu proxy trust` (and `untrust`) or per-tool snippets, including containers that talk to the proxy.
- ⬜ **Price data that stays fresh**: `proxy cost` hardcodes us-east-1 list prices (`PRICES_AS_OF = "2026-11"`); add a scheduled update from the AWS Price List API (which the emulator itself models), warn when the bundled table is stale, and add a `--region` lookup with the existing `--prices` escape hatch.
- ⬜ **A cleanup and repair path**: crashed runs, old emulator versions, Docker containers and stale files under `~/.aws/emulator*` have no single command to inspect and remove; add `awsemu doctor --fix` / `awsemu clean [--snapshots --images --logs]` with a dry-run, and a redacted diagnostics bundle to attach to bug reports.

### Developer experience

- ⬜ **PowerShell completion**: `env` already emits PowerShell, but `awsemu completion` only supports bash, zsh and fish; add `awsemu completion powershell` with `$PROFILE` installation instructions, and a `completion install` shortcut for every shell.
- ⬜ **A language-agnostic test runner**: `awsemu test -- npm test` / `-- go test ./...` that starts an ephemeral seeded emulator (or reuses one), starts the proxy, exports the environment, runs any command, then prints failed calls, coverage and a summary and exits with its code. The pytest plugin covers Python; Node, Java and Go users still wire lifecycle themselves.
- ⬜ **The GitHub Action outside Linux and with the proxy**: the Action requires a Linux runner and bash; support Docker mode on macOS and Windows runners, add `proxy`/`faults` inputs, and expose the proxy port and CA as outputs.
- ⬜ **A generated error-code reference**: `AWSEMU-E001` codes exist, but there is no single page listing them with causes and fixes; generate `docs/errors.md` from the code, add `awsemu errors`, and pin it in the contract tests.
- ⬜ **MCP parity with the CLI**: snapshots, coverage, cost, issues, bundle and report have no MCP tool yet; expose them (read-only where possible) with resources and prompts for the most common agent questions, keeping the guard rails tested.

### CLI, registry and test integrity

- ⬜ **Make the lazy command table consistent**: 9 of the 150 entries in `LAZY_COMMANDS` don't resolve to a command under that name. `config` (`config:config`), `codeconnections`, `verifiedpermissions` and `application-auto-scaling` import modules or attributes that don't exist; `ddb-streams` points at the wrong attribute; `servicediscovery`, `sso-admin`, `acm-pca` and `ds` load groups whose Click name differs (`cloud-map`, `identity-center`, `private-ca`, `directory-service`). `awsemu config explain` is still documented in `docs/reference.md` but cannot run. Fix the mappings or register aliases, and keep `tests/test_cli_lazy.py` green in CI.
- ✅ **Service registry and seed-schema contracts FIXED**: `seed_schema.SECTIONS` was massively duplicated (6+ copies of v0.17/v0.18 services) and `FIELDS` dict had premature closing. Fixed in 7668e4f: SECTIONS deduplicated to 90 unique entries, FIELDS completed for all 90 sections, APPLY_ORDER aligned with SECTIONS. Remaining: `services/__init__.py` keys services by `Service.name`, so `lambda`/`lambda_microvms`, `events`/`eventbridge_v2` and `sagemaker`/`sagemaker_runtime` collide; `services/fake_data.py` isn't a `Service` but sits beside them; `missing` lists `seed_section` although `HOOKS` doesn't; `seed_schema.SECTIONS` still differs from service `seed_section`s (five sections missing from schema: `appsync_apis`, `iot_things`, `msk_clusters`, `opensearch_domains`, `trails`; ten schema sections have no service: `ec2_subnets`, `elbv2_target_groups`, `route53resolver_rules`, `servicediscovery_services`). Decide on unique keys/aliases and schema ownership, then add a contract test that the registry, `SECTIONS` and `APPLY_ORDER` agree.
- ⬜ **Real-emulator tests for v0.19–v0.21 commands**: `tests/test_real.py` has no real-emulator cases for `dev`, `event sample`, partial `reset`, `s3 sync --watch`, Lambda layers/images/`--env-file`/`--debug`, `sfn deploy --watch`, `ddb import/export/query`, `shims install`, `migrate localstack`, `coverage`, `bundle`, `issue draft`, or `proxy --chaos`/`--latency`. Add them to the `real-emulator` job, including the exit codes of failure paths.

### Automation and documentation checks

- ⬜ **Pin and test the daily automation**: `.github/workflows/daily-changelog.yml` is the only workflow still using movable actions (`actions/checkout@v4`, `actions/setup-python@v5`) and `python-version: '3.x'`; pin both to SHAs and an explicit Python version like `ci.yml`. `scripts/daily_changelog.py` and `scripts/agentic_roadmap_analyzer.py` have no tests, and the changelog payload is interpolated into `echo '...'`, which breaks on quotes or newlines; pass it through a file or environment variable, and test both scripts against fixtures.
- ⬜ **Validate docs snippets and example seeds in CI**: only `examples/seed.yaml` is loaded by tests; `docs/agentic-architectures.md` still shows the old nested seed format (`s3.buckets`, `sqs.queues`, `dynamodb.tables`, `sns.topics`, `logs.groups`) that `seed validate` rejects, and `docs/README.md` still calls the services guide "The 10 services". Add a docs test that validates every seed snippet and example file with the real schema, checks that every documented command exists, and catches broken links; update the examples with it.

---

## Ideas without a version

- Several regions: the emulator supports one region per instance, so `awsemu` could manage a group of instances, one per region.
- A named AWS CLI profile (`--profile emulator`) as an alternative to exporting variables.
- **Editor integration**: a VS Code extension (start/stop, resources, calls) on top of the JSON output and the MCP server.
- **A dev container feature** that installs the emulator and awsemu, for Codespaces and dev containers.
- **More services after v0.18**, by demand, with the fidelity scores to decide.
- **Shell integration**: a prompt segment (Starship, Oh My Zsh) showing whether the emulator is running and on which port, and man pages.
- **Output formats**: `--output yaml|csv` next to the table and `--json`.
- **Time travel**: a fake clock (if the emulator gets one) to test TTLs, schedules, retention and expirations without waiting.
- **Teams**: shared presets in a company repository (`awsemu preset use acme/web`) with seeds, settings and fault profiles.
- **Example apps**: a repository of small apps tested with awsemu in CI (a serverless API with Cognito, an S3 → Lambda → SQS event pipeline, a Terraform project), and short recipes in the docs ("test an SQS consumer", "test a Lambda fed by DynamoDB Streams").
- **After 1.0**: a fixed release rhythm, how long each minor gets fixes, which emulator versions are supported and for how long, and a written privacy promise (awsemu sends no telemetry).
- **Community**: a maintainers' guide, "good first issue" labels tied to the service registry (adding a service as the typical first contribution), roadmap voting with issue reactions, and GitHub Discussions.
- **Accessibility of the terminal UI**: a high-contrast theme, full use without colours (`NO_COLOR`), and checking it with screen readers.
- **Plugins**: let other packages add `awsemu` commands (entry points), for company-specific workflows.
- **Docs in other languages**, starting with Spanish, once the English docs are stable.
- **Other local emulators as backends**: run the same commands, seeds, proxy and pytest fixtures against LocalStack, Floci, MiniStack or moto, and compare how they answer your own calls. It would only be worth it if people ask; the project is built around AWS Emulator.
- **Rust embedded mode**: AWS's emulator can also run inside a Rust test binary. A guide on when to use it and when awsemu (other languages, Docker, shared instances) fits better.

Have an idea or need something sooner? Open an issue.
