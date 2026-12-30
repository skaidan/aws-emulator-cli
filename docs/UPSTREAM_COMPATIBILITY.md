# Upstream Compatibility — AWS Emulator

**Date:** 2026-12-30  
**Repo:** `skaidan/aws-emulator-cli`  
**Upstream reference:** `https://github.com/aws/aws-emulator` (AWS Emulator)  
**Fidelity tests:** `https://github.com/aws/aws-emulator-evaluation-suite`

---

## 1. Compatibility status

`awsemu` is built around **AWS Emulator** and is validated against the real emulator, not a fake, in CI.

| Mechanism | What it does | Frequency |
|-----------|--------------|-----------|
| `real-emulator` CI job | Downloads the official emulator `.deb`, verifies its GPG signature, runs `tests/test_real.py` against it | Every push / PR |
| `emulator-watch` workflow | Installs the latest emulator release (signature-checked), runs the real-emulator tests, opens/closes an `emulator-compat` issue | Daily (04:23 UTC) + on demand |
| `awsemu install [VERSION]` | Installs any published emulator version (Linux `.deb`/`.rpm` or Docker image `aws-emulator:<version>`), with GPG + key fingerprint verification | On demand |
| `emulator_version` in `awsemu.toml` | Pins the emulator version per project; `start`/`up`/`doctor` warn on drift | Per project |
| `awsemu fidelity` / `fidelity --compare` | Shows per-service scores and test results for the installed emulator version, and diffs between releases | On demand |
| `awsemu check` | Cross-references the operations your code uses with the fidelity scores and the emulator's own known-issue files | On demand |

**Verdict:** The repo is actively kept compatible with the current state of the AWS Emulator upstream. Real-emulator tests run in CI on Linux, macOS and Windows.

---

## 2. Are new upstream revisions reviewed?

**Yes.** The `.github/workflows/emulator-watch.yml` workflow:

1. Queries `awsemu install --list --json` for the latest published emulator version.
2. Skips if that version was already tested (cache key `emulator-tested-<version>`).
3. Installs it (`awsemu install <version> --native --yes`), signature-checked.
4. Runs `AWSEMU_REAL_TESTS=1 pytest -m real` against it.
5. If tests **pass**: caches the version as tested and closes any open `emulator-compat` issue.
6. If tests **fail**: creates (or comments on) an open issue labeled `emulator-compat` with the failing tests and a reproduction command.

This means every new AWS Emulator release is reviewed automatically, and regressions are surfaced as GitHub issues.

---

## 3. Are issues created for future changes?

**Partially — two channels exist:**

### A. Emulator regressions (automatic)
`emulator-watch` automatically opens `emulator-compat` issues when the real-emulator tests fail against a new emulator release. These track work needed in `awsemu` to adapt to emulator changes.

### B. Roadmap / feature changes (semi-automatic)
The newly added `.github/workflows/daily-changelog.yml` (with `scripts/daily_changelog.py` + `scripts/agentic_roadmap_analyzer.py`) detects daily repository changes, categorizes them, and the agentic analyzer can create roadmap issues with subtasks. This covers changes *inside* this repo.

### C. Upstream feature requests (not yet automated)
The roadmap lists items under **"Report upstream"** that still need manual action:

- **Athena protocol mismatch** (v0.18): emulator accepts only `json` but botocore 1.44.18 speaks `rest-json`, so Athena calls from current SDKs fail. `awsemu` ships a `json` model for its own clients; drop it once the emulator accepts `rest-json`.
- **Regressions** (v0.18): Lambda core (34/37 → 17/37) and Neptune data (17/20 → 0/34) between emulator v1.0.629 and v1.0.987. Check whether `awsemu` features are affected and open an emulator issue if none exists.

There is **no automated issue creation yet** for new AWS Emulator *features* (only for regressions via `emulator-watch`). Proposing roadmap updates from upstream emulator releases is listed as a next improvement in `docs/AGENTIC_ROADMAP.md` ("Scan AWS Emulator upstream releases and propose roadmap updates").

---

## 4. Recommended actions

1. **Keep `emulator-watch` enabled** — it is the primary guard against emulator regressions.
2. **Enable the daily-changelog workflow** in GitHub Actions so repository changes are triaged into roadmap issues automatically.
3. **Create the two pending upstream issues** (Athena protocol, Lambda/Neptune regressions) in `aws/aws-emulator` if they do not already exist.
4. **Consider automating upstream feature scans**: a periodic job that checks new AWS Emulator releases for new service models or fidelity-test coverage and proposes `awsemu` roadmap items.
