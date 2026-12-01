# Contributing

## Where to start

Issues labelled [`good first issue`](https://github.com/skaidan/aws-emulator-cli/labels/good%20first%20issue) are small and self-contained; [`help wanted`](https://github.com/skaidan/aws-emulator-cli/labels/help%20wanted) ones are bigger but welcome. Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md); security problems go through [SECURITY.md](SECURITY.md), not issues.

## Language

English is the project's official language. Everything is written in English: code, comments, docstrings, command help and messages, documentation, the ROADMAP and CHANGELOG, examples and test data, commit messages, pull requests and issues.

## Setup

```bash
git clone https://github.com/skaidan/aws-emulator-cli && cd aws-emulator-cli
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev,ui]"
pytest
```

`[dev]` installs pytest and pytest-cov; `[ui]` installs Textual to test `awsemu ui` (without it, those tests are skipped).

Before a pull request, the same checks as CI:

```bash
pip install ruff mypy import-linter
ruff check src tests scripts          # lint: bug-finding rules (pyproject.toml)
ruff format src tests scripts         # the format, applied
mypy                                  # types, on src/
lint-imports                          # architecture: the core imports no Click, Rich or commands, and commands don't import each other (pyproject.toml)
pytest --cov                          # tests, with coverage (72% locally; CI combines with the real-emulator tests: 80%)
python scripts/gen_reference.py       # docs/reference.md, after changing commands or options
python scripts/gen_schemas.py         # docs/schemas/, after changing a --json output (src/awsemu/schemas.py)
```

Imports inside functions are deliberate: they keep `awsemu` quick to start, so the linter doesn't flag them. The test suite runs without warnings (no unclosed sockets or processes); keep it that way.

## Tests

| Kind | Where | How to run |
| --- | --- | --- |
| Unit | `tests/test_units.py`, `tests/test_seed.py`, `tests/test_project.py` | `pytest` |
| pytest plugin | `tests/test_pytest_plugin.py` (real sessions with `pytester`) | `pytest` |
| Exploring | `tests/test_fidelity.py`, `tests/test_watch.py`, `tests/test_completion.py`, `tests/test_browse_ui.py` (with Textual: the app driven by its pilot) | `pytest` |
| Lifecycle with the fake emulator | `tests/test_lifecycle.py` | `pytest` (Linux, macOS and Windows) |
| Services with a fake client | `tests/test_services.py`, `tests/test_sns_lambda.py`, `tests/test_more_services.py` | `pytest` |
| Against the real emulator | `tests/test_real.py` | `AWSEMU_REAL_TESTS=1 pytest -m real -v` |

Real tests need the `aws-emulator` binary on your `PATH` (or `AWSEMU_BINARY`) and boto3. In CI they run in the `real-emulator` job, which installs the official `.deb` and verifies its signature.

Coverage: `pytest --cov` locally (unit tests only, 72% minimum, subprocesses included). CI combines that run with the real-emulator tests in the `coverage` job and requires 80%.

CI jobs: `tests` (Linux, macOS and Windows; Python 3.11 and 3.13), `real-emulator`, `docker` (Docker mode and `compose` with the real emulator) and `action` (the GitHub Action in `action.yml`).

The `Emulator watch` workflow (`.github/workflows/emulator-watch.yml`) runs every day: when AWS has published an emulator release we haven't tested, it installs it with `awsemu install` and runs the real-emulator tests. A failure opens an issue labelled `emulator-compat` (or comments on the open one), and the next release that passes closes it. Run it by hand from the Actions tab to test the latest release now.

### Mutation testing

To find tests that run code without really checking it, run [mutmut](https://mutmut.readthedocs.io) on the core: it changes the code in small ways (`<` to `<=`, a message reworded, an argument dropped) and runs the tests; a change that no test notices is a *survivor*, and usually a missing assertion.

```bash
pip install mutmut          # not in the dev extra: it is run by hand, rarely
mutmut run                  # about 15 minutes with 16 cores; a rerun only redoes what changed
mutmut results              # the survivors (add --all true for everything)
mutmut show <name>          # the change a survivor made, as a diff
```

The scope is in `[tool.mutmut]` of `pyproject.toml`: `faults`, `redact`, `awscalls`, `config`, `envvars`, `pipeline`, `seed_validate`, `iampolicy`, `scan` and `check` (about 5,400 changes). It is not in CI: too slow. mutmut works in a copy (`mutants/`, ignored by git), so don't run the tests from there. Many survivors are harmless (a log text, an argument that doesn't change the result, `split(":", 1)` where there is one colon); write a test only when a survivor shows behaviour nobody checks.

Don't put `[tool.awsemu]` in this repository's `pyproject.toml`: the tests would pick it up as project settings.

Every test runs with its own temporary `HOME`, so it never touches your `~/.aws`.

### The fake emulator

`tests/fake_emulator.py` mimics what `awsemu` uses from the real binary. If you find the real emulator behaves differently (as happened with the log format), first change the fake one to reproduce it, add a failing test, and then fix `awsemu`.

Variables to trigger odd cases: `FAKE_EMULATOR_CRASH=1` (exits with code 1) and `FAKE_EMULATOR_IGNORE_STOP=1` (ignores the clean stop).

## Adding a service

1. Create `src/awsemu/commands/<service>.py` with a `click.group()`. Follow the structure of `sns.py` or `sqs.py`:
   - get the client with `client("<service>", c.port)`;
   - decorate each command with `@pass_ctx` and `@handle_errors`;
   - use `ui.table`, `ui.kv`, `ui.success` and `ui.print_json` for output;
   - offer `--json` on listings (`@json_option`) and `--yes` on anything that deletes (`@yes_option`), and give every option a `help` text (a test checks it);
   - JSON: `snake_case` for awsemu's own summaries, AWS's field names for AWS resources; add the format to `docs/scripting.md` and a test to `tests/test_json_contract.py`;
   - exit with the constants in `exitcodes.py`, never bare numbers;
   - add `shell_complete=complete("<kind>")` to arguments that take resource names (the kinds are the keys of the services' `completions`);
   - for roles, queue policies, Lambda permissions or expected errors (`is_error(exc, "ResourceNotFound")`), use `commands/_common.py` and `grants.py`;
   - **a command must not import another command** (`lint-imports` fails in CI). Code two commands share goes in `commands/_common.py` or, better, in the core.
2. Register it in `LAZY_COMMANDS` in `cli.py` (`"name": "module:attribute"`); `tests/test_cli_lazy.py` checks it loads.
3. Describe the service in the registry: write `src/awsemu/services/<service>.py` with a `SERVICE = Service(...)` (copy `services/kinesis.py`) and add the module to `ORDER` in `services/__init__.py`. Its hooks feed `overview` (`names`), `awsemu ui` (`details`), `describe` (`arn`, `describe`), `watch` (`alias`, `watch`), shell completion (`completions`) and `awsemu proxy cost` (`cost`: the price keys of a call, prices in `awsemu/cost.py`); a hook you don't write goes in `missing` with the reason. `tests/test_services_registry.py` checks every hook is there or explained.
4. Add its ARN format to `resource_arn` in `iampolicy.py` (and any action whose IAM name differs from the operation), so `awsemu iam policy` doesn't fall back to `"*"`.
5. If it makes sense in a seed: add the section name to `SECTIONS` in `seed_schema.py` and its fields and validation in `seed_validate.py`; write the service's `seed_section`, `apply`, `export` and `seed_import` (read-only, from a real account) hooks in `services/<name>.py`; add the section's place in `APPLY_ORDER` (`seeding.py`); and extend `examples/seed.yaml`.
6. Tests: use `FakeClient` (see `tests/test_services.py`) and patch the module's `client` (`patch_client`) to fake the emulator. Add a test to `tests/test_real.py` too, so the service counts towards the coverage measured with the real emulator.
7. Document it: a section in `docs/services.md` (and `docs/seeds.md` if relevant), a line in the README, and regenerate the reference and the schemas (below).

## Documentation

- `docs/reference.md` is generated from the commands' help. After changing a command or option:

  ```bash
  python scripts/gen_reference.py
  ```

  CI fails if it's out of date (`python scripts/gen_reference.py --check`).
- The guides (`docs/*.md`), README, ROADMAP and CHANGELOG are written by hand.

## Changing the JSON output or exit codes

They're a stable interface (`docs/scripting.md`). Adding a field is fine. Renaming, removing or changing the type of one, or changing an exit code, is a breaking change: update `tests/test_json_contract.py`, `src/awsemu/schemas.py` (then `python scripts/gen_schemas.py`) and `docs/scripting.md`, and list it under **Breaking** in the CHANGELOG. A new `--json` output gets a schema there too, and a test that validates it: give the output a typed class, print it with `jsontypes.dump` and use `from_type(TheClass)` so the schema follows the type (`field(default=None, metadata=OPTIONAL)` for keys that are sometimes absent); write it by hand only for raw AWS shapes.

## The proxy

- `awscalls.py` recognises calls from botocore's service models (signing names, `X-Amz-Target` prefixes, REST URI templates), so it needs no table of services. Add a case to `tests/test_awscalls.py` (it builds the exact request botocore sends) when a service isn't recognised.
- Injected errors must be read by the SDKs as the real thing: `tests/test_faults.py` feeds each protocol's error to botocore's parser and its retry rules. Keep it passing when you touch `faults.error_response`.
- `tests/test_proxy.py` runs boto3 → proxy → a fake AWS over HTTPS (also the CLI and the pytest fixtures); `tests/test_real.py` does it against the real emulator in CI.

### Benchmarking the proxy

`python scripts/bench_proxy.py` runs the same calls straight to a fake TLS upstream and then through the proxy (calls log included), on a throwaway HOME, and prints calls per second, p50/p95/p99 latency, the latency the proxy adds and the memory growth. `--concurrency 1` shows the per-call overhead, `--size 8000000 --calls 50 --concurrency 4` the large-body case, `--json` gives machine-readable output. Run it before and after a change to the proxy's hot path.

## Fidelity data and `awsemu check`

- `check` and `fidelity` work with two public files: `scores.json.gz` (attached to each [emulator release](https://github.com/aws/aws-emulator/releases)) and `manifest.jsonl` (in the [fidelity tests repository](https://github.com/aws/aws-emulator-evaluation-suite)). Tests use small synthetic files with the same shape (`tests/test_check.py`, `tests/test_fidelity.py`); CI runs `check` against the real ones.
- `src/awsemu/_service_names.py` maps boto3 client names to the names in the scores file where they differ by more than hyphens (`logs` → `cloudwatchlogs`). It was generated from both files: pair each single-service test's `service` in the manifest with its `services` in the scores. If AWS adds a service whose names differ, add it there.
- `src/awsemu/issues.py` reads AWS's issue files through the GitHub API (the list) and raw.githubusercontent.com (the start of each file). `tests/test_issues.py` serves a fake GitHub with files shaped like the real ones; if AWS changes their headers (`Issue-Severity`, `Issue-Trace-Ids`, `## Operation`), update both.
- New SDKs or infrastructure formats go in `src/awsemu/scan.py`, with a case in `FILES` of `tests/test_check.py`.

## Renaming the package

The name is decided right before publishing (ROADMAP, v1.0). When it is:

```bash
python scripts/rename.py --check                                  # where the current names appear
python scripts/rename.py --package NEW-NAME --dry-run             # what would change
python scripts/rename.py --package NEW-NAME [--repo OWNER/NAME]   # do it, and verify
```

Then rename the GitHub repository (GitHub redirects the old URLs), update your git remote, run the tests and add a CHANGELOG entry. The command (`awsemu`), the Python package, `AWSEMU_*` variables and `awsemu.toml` don't change.

## Releasing a version

1. Move the `## Unreleased` entries in `CHANGELOG.md` to `## X.Y.Z — YYYY-MM-DD`.
2. Bump the version in `pyproject.toml` and `src/awsemu/__init__.py`.
3. Update the ROADMAP.
4. Push to `main`. When CI passes (including the tests against the real emulator), the `Release` workflow creates the `vX.Y.Z` tag and the GitHub release with the wheel and sdist, using the CHANGELOG section as notes. If CI fails, nothing is published.

## Style

- Error messages come with a specific hint (`RuntimeErrorWithHint(message, hint)`).
- No calls to real AWS: clients are always created against the emulator's port.
- Don't write in `~/.aws/emulator/`, which belongs to the emulator.
