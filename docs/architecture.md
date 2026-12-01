# Architecture

`awsemu` is a thin layer over the emulator: it doesn't reimplement anything from AWS, it only automates what the official documentation asks you to do by hand.

## What the emulator does and what `awsemu` does

| The emulator (`aws-emulator`) | `awsemu` |
| --- | --- |
| Runs in the foreground; has no subcommands. | Launches it in the background and remembers its PID or container. |
| Writes `config`, `emulator_credentials`, `ca.pem` and `truststore.p12` to `~/.aws/emulator/<port>/` and deletes them on a clean stop. | Reads them (never writes there) and, if they're left behind after a forced stop, deletes them. |
| Exposes `GET /__admin/health`. | Uses it to wait for startup and for `status`. |
| Writes its log as JSON (`tracing` format, with the message under `fields`). | Saves it to disk and shows it readable. Uses the `emulator server information` line to learn the real port with `-p 0`. |
| Accepts SIGTERM / Ctrl+C as a clean stop. | Sends SIGTERM (Ctrl+Break on Windows) and waits. |
| Generates new keys and a new certificate on every start. | Doesn't cache keys across starts; `env` exports paths, not values. |

## Files

```
~/.aws/emulator/                  ← the emulator's
  config.toml                     ← its settings (awsemu config)
  <port>/config, emulator_credentials, ca.pem, truststore.p12

~/.aws/emulator-cli/              ← awsemu's ($AWSEMU_HOME)
  <port>/state.json               ← mode, pid or container, command, log path
  <port>/emulator.log             ← log (native and Docker), kept after stopping
  pending/<n>.log                 ← temporary log of a --port 0 start
  fidelity/<tag>.json.gz          ← cached fidelity scores per emulator release
```

## Layers

Three layers; each one only imports from the ones below it.

```
  presentation   cli.py, commands/, ui.py, tui.py, context.py, completion.py
        │          Click commands, Rich tables, --json, the Textual app
        ▼
  core           everything else in src/awsemu/ that doesn't touch the outside
        │          pure logic; returns dataclasses (Diagnosis, Instance, Listing, ...)
        ▼
  adapters       clients.py, processes.py, runtime_docker.py, health.py, realaccount.py,
                 proxy.py (network), files (settings.py, project.py, paths.py)
                   boto3, processes, Docker, files, the network
```

The same core result feeds the table, `--json`, the MCP server and the pytest plugin, so they can't drift apart.

Two things are enforced, not just agreed:

- **import-linter** (`lint-imports`, CI's `lint` job, contracts in `[tool.importlinter]` of `pyproject.toml`): only the presentation layer imports Click, Rich or the commands, and commands don't import each other. Shared code goes in `commands/_common.py` or the core. Four command-to-command imports are left as listed exceptions in `pyproject.toml` (printing a seed report, following the calls log, `snapshot restore` running `restart`).
- **mypy `strict`** on the core and the adapters; the presentation layer has an override, because Click's decorators are untyped.

### Commands load lazily

`cli.py` has `LAZY_COMMANDS`, a table `"name": "module:attribute"`. `LazyGroup` imports a command's module only when it runs (or when its help is needed), so `awsemu --version` and `awsemu env` don't pay for the proxy, YAML or Rich. `tests/test_cli_lazy.py` checks every entry loads.

### The service registry

`services/__init__.py` holds everything awsemu knows about one AWS service in one place. Each module in `services/` declares a `SERVICE = Service(...)`; `ORDER` lists the modules (and the order of `overview`, `watch` and the UI) and `registry()` loads them on first use. A `Service` has:

| Field | Feeds |
| --- | --- |
| `name`, `label`, `names` | `overview` and the UI's resource list |
| `details` | what `awsemu ui` shows for one resource |
| `arn`, `describe` | `awsemu describe` |
| `alias`, `watch` | `awsemu watch` (a snapshot to compare) |
| `completions` | shell completion of resource names, by kind |
| `seed_section`, `apply` | `seed apply`: create what the section lists |
| `export` | `seed export` and `snapshot save` |
| `seed_import` | `seed import`, read-only, from a real account |
| `cost` | `proxy cost` |
| `missing` | a hook the service doesn't have, with the reason |

`tests/test_services_registry.py` fails if a hook is neither there nor explained. IAM actions stay in `iampolicy.py` on purpose (they also cover services outside the registry), and there are no per-service MCP tools: the MCP server runs awsemu commands.

### One of each

| One... | is | in |
| --- | --- | --- |
| boto3 client factory | `client(service, port)`, cached per process | `clients.py` |
| runtime interface | `Runtime` with `Native` and `Docker`, in `RUNTIMES`; `start` and `stop` do the common part (ports, state, health) once | `runtime.py` |
| configuration model | `resolve()` gives each setting with its source (flag, environment, project file, default); `awsemu config explain` prints it | `config.py` |
| error hierarchy | `AwsemuError` and subclasses with a message, a hint and an exit code | `errors.py`, `exitcodes.py` |
| wait helper | `poll(check, timeout=...)` | `waiting.py` |

### The proxy pipeline

`pipeline.py` is what the proxy does with one request. Steps can answer it; observers only watch, and run before the answer goes out. A new feature is a function appended to `ProxyServer.steps` or `.observers`.

```
request -> identify -> inject_faults -> forward -> [record -> shadow] -> response
           (awscalls)  (faults)         (upstream)   observers
```

`cost` isn't a step: it reads the calls log afterwards.

### Seeds

Four modules: `seed_schema.py` (constants, types, `SeedError`), `seed_validate.py` (validation with line and field path), `seed.py` (YAML parsing with a line map, and dump) and `seeding.py` (apply and export through the registry, snapshots; no printing). Each service's part lives in its `services/<name>.py` hooks.

### The public surface

`awsemu.api`, the pytest plugin and `awsemu.containers.AwsEmulatorContainer` are the Python surface covered by the stability promise ([scripting.md](scripting.md), [deprecations.md](deprecations.md)); `tests/test_public_api.py` pins it. The other modules are internal.

## Modules

```
src/awsemu/
  Identity, errors, paths
  _meta.py          project identity (package, repository, command): the one place to rename
  exitcodes.py      exit codes 0-3, part of the stable interface
  errors.py         AwsemuError (message, hint, exit code) and its subclasses
  paths.py          paths and constants (port, region, account 000000000000)
  deprecation.py    renamed options and settings keep working, with a warning
  traps.py          setup traps: environment settings that quietly break SDK calls
  updates.py        newer emulator and awsemu releases, oldest supported emulator
  __main__.py       python -m awsemu

  Presentation
  cli.py            the root command: global options, aliases and prefixes, LAZY_COMMANDS, LazyGroup
  commands/         one module per command group (listed below)
  context.py        global --port and error handling (botocore and AwsemuError -> message + hint)
  completion.py     shell completion of resource names (silent and fast when the emulator is down)
  ui.py             output with Rich, or plain text if it's missing or with --plain
  tui.py            the Textual app (optional 'ui' extra)

  Lifecycle (core and adapters)
  runtime.py        Runtime, Native, Docker, RUNTIMES: start/stop/status, --port 0, command lines
                    (re-exports the two modules below)
  processes.py      pid liveness, detached launch, stop and startup wait, log tail, stale-file cleanup
  runtime_docker.py docker availability checks, running CLI containers, Dockerfile, image build
  health.py         /__admin/health check with the instance's ca.pem; waiting for health or a closed port
  waiting.py        poll(check, timeout=...): the one polling loop with a deadline
  diagnosis.py      what awsemu doctor checks, as a Diagnosis
  envvars.py        environment variables and their syntax per shell
  logs.py           parsing of the emulator's JSON log
  settings.py       editing config.toml while keeping comments
  project.py        awsemu.toml / [tool.awsemu]: upward lookup, validation, per-file cache
  config.py         one configuration model: flag > environment > project file > default, with the
                    source of each value (awsemu config explain)
  install.py        versioned packages, versions.json, GPG verification, apt/rpm install plan
  javatrust.py      a Java truststore that trusts the emulator and what Java already trusted

  AWS access
  clients.py        the boto3 client factory (emulator, proxy, real account); error hints (hint_for)
  realaccount.py    reading a real AWS account, read-only (seed import, shadow mode)
  awserrors.py      recognise AWS error answers (error_code, is_error, client_error)
  arns.py           parse ARNs (used by describe)
  services/         the service registry: one module per service (s3, sqs, dynamodb, sns, lambda_,
                    secretsmanager, ssm, kinesis, events, stepfunctions, logs, iam), each a Service
                    with its hooks, and the service's own logic (Lambda packaging, DynamoDB items)
  grants.py         wiring services together: ARNs, service roles, queue policies, Lambda permissions
  browse.py         data for awsemu ui (list and describe), with no Textual dependency

  Seeds
  seed_schema.py    the format's constants, types and SeedError (no yaml)
  seed_validate.py  validation of a parsed seed, with line and field path
  seed.py           YAML parsing with a line map, value helpers and dump (re-exports the two above)
  seeding.py        apply and export a seed, snapshots, through the registry (no printing)

  Proxy
  proxy.py          the HTTPS proxy: certificates, forwarding, calls log, admin API, background
                    process (state.json), client environment
  pipeline.py       steps (identify, faults, forward) and observers (record, shadow)
  awscalls.py       recognise an AWS call from its HTTP request, from botocore's service models
  faults.py         fault rules (parse, decide) and AWS errors in each protocol's format
  shadow.py         shadow mode: the same read-only calls to a real account, compared
  redact.py         masking secrets and credentials before they're stored
  har.py            the calls as a HAR file
  cost.py           what the logged calls would cost on AWS (prices per key)
  explain.py        explain a failed call: an emulator difference, or your code?
  report.py         a draft emulator issue from one call in the log
  iampolicy.py      the IAM policy a set of calls needs (ARN templates, action names)
  iamcheck.py       IAM actions your code needs that your infrastructure doesn't grant

  Will it work?
  fidelity.py       download and cache of scores.json.gz from emulator releases; per-service
                    scores; compare (test by test between two releases)
  fidelityrun.py    run AWS's fidelity tests against the emulator on this machine
  scan.py           static scan of a project: SDK calls (Python, JS, Java, Go) and Terraform,
                    CloudFormation/SAM and CDK resources
  _service_names.py boto3 name -> score-file name, where they differ by more than hyphens
  check.py          manifest.jsonl download and cache; fidelity tests by operation; the report
                    of known differences, with issues and fixes in the latest release
  issues.py         the emulator's issue files: listing, parsing, partial downloads cached by blob id

  Public surface and integrations
  api.py            the public Python API (start, stop, env, seed, snapshot, proxy, faults, calls)
  pytest_plugin.py  pytest plugin (pytest11 entry point): aws_emulator and aws_emulator_fresh
  containers.py     Testcontainers module: AwsEmulatorContainer
  mcp.py            the MCP server for coding agents (runs awsemu commands)
  jsontypes.py      helpers for typed --json outputs (stdlib only)
  schemas.py        JSON Schemas of the --json outputs (generated from types, or by hand)

  commands/         lifecycle (start, stop, restart, up, down, init, status), env (env, exec,
                    shell, aws, whoami), logs_, doctor, image, config, install, completion_, ui,
                    watch, overview, describe, call; one per service: s3, sqs, dynamodb, sns,
                    lambda_, secrets (secrets + ssm), events, kinesis, sfn; and seed, snapshot,
                    compose, fidelity, check, issues, proxy, report, explain, iam, mcp
    _common.py      AliasedGroup, KEY=VALUE and JSON arguments, error codes
action.yml          composite GitHub Action (verified package, awsemu, seed, variables)
scripts/            gen_reference.py (docs/reference.md), gen_schemas.py (docs/schemas/),
                    bench_proxy.py, rename.py (package/repository rename)
```

## Design decisions

**Explicit clients, not environment variables.** Service commands build boto3 clients with the chosen port's endpoint, certificate and keys. That way `awsemu` never uses real credentials even if they're in the shell, and it can talk to several instances.

**`env` exports paths.** Keys and certificate change on every start, but their paths don't: an `eval "$(awsemu env)"` still works after a restart for the certificate and the `config`. (Tools that cache keys in memory do need to reload them.)

**Click instead of Typer.** Typer is built on Click; using Click directly saves a dependency and lets everything be tested with `CliRunner`.

**Rich optional at runtime.** If it's missing, the output is plain text. Useful in minimal images and in CI.

**Expected errors without a traceback.** `handle_errors` turns `AwsemuError` and any botocore error (including the subclasses it generates per code, such as `NoSuchBucket`) into one error line and a hint. Anything else does show a traceback: it's a bug.

**Idempotent seeds that never delete.** `seed apply` compares before writing (secrets, parameters, queue attributes and subscriptions) so repeating it doesn't create needless versions or changes, and it removes nothing that isn't in the seed: `reset --seed` is there to start from scratch. Validation is a separate module (`seed_validate.py`) that runs in full before touching the emulator.

**One precedence order.** Flag > environment variable > `awsemu.toml` > default, in every command. That's why `start`'s options have no Click default: `None` means "you didn't say" and lets the project setting through.

**The pytest plugin does nothing unless used.** It's registered for everyone who installs `awsemu`, so it only adds options and fixtures; the emulator starts only when a test asks for `aws_emulator`, and on a free port so it doesn't interfere with anything.

**`watch` polls instead of listening.** The emulator doesn't log requests (checked in CI, also with `RUST_LOG=debug`), so `watch` compares snapshots of the state. It keeps state per service so a one-off failure of one isn't read as its resources having disappeared.

**Fidelity of your version, not the latest.** `fidelity` reads the version from `aws-emulator -v` and downloads that release's scores, because comparing against another version would lead to wrong conclusions.

**The UI is optional.** Textual is a big dependency for those who don't use it, so it lives in the `ui` extra; the data logic (`browse.py`) doesn't depend on it and is always tested.

**A stable scripting interface.** Exit codes live in `exitcodes.py` and every `--json` output goes through one encoder (ISO dates, Decimal as numbers). awsemu's own summaries use `snake_case`; AWS resources keep AWS's field names. `tests/test_json_contract.py` pins every format, so a change can't slip in unnoticed.

**Rename-ready.** The package and repository names live in `_meta.py`; `scripts/rename.py` changes them there and in the docs, `pyproject.toml` and the Action references in one go, and checks nothing is left (CHANGELOG excepted).

**Don't write in the emulator's folder.** awsemu's own state lives in `~/.aws/emulator-cli/`. The only exception is deleting, after checking the port is free, the documented files the emulator left behind when it couldn't stop cleanly.

## How it's tested

- `tests/fake_emulator.py` mimics the binary's documented behaviour: options, `-p 0`, files, certificate, health check, `tracing`-format log and cleanup on stop. It lets the lifecycle be tested on Linux, macOS and Windows without the emulator.
- Service commands are tested with a fake boto3 client (`tests/test_services.py`).
- `tests/test_real.py` runs against the real emulator (`AWSEMU_REAL_TESTS=1`), in the `real-emulator` CI job.
- The `docker` job tests `image build`, `start --docker` and `compose` with the real emulator, the `testcontainers` job the Python, Java and Node modules against the image, and the `action` job uses the repository's own GitHub Action.
- `tests/test_properties.py` holds property-based tests (Hypothesis) for the parsers: fault rules, durations, seeds and redaction (only the module's own error escapes, round trips hold, no secret survives redaction).
- CI's `lint` job runs ruff, mypy (`strict` on the core and the adapters) and `lint-imports` (the layer contracts above). Coverage counts subprocesses; the `coverage` job combines the unit run with the real-emulator run and requires 80% (`pytest --cov` locally, unit tests only, requires 72%).
- Every `--json` output is checked against its JSON Schema (`tests/test_json_contract.py`), and `tests/test_services_registry.py` checks every service implements every hook.

More details in [CONTRIBUTING.md](../CONTRIBUTING.md).
