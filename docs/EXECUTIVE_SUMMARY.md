# Executive Summary — aws-emulator-cli Roadmap

**Date:** 2026-12-30  
**Branch:** `main`  
**Latest release:** 0.15.6

---

## 1. Roadmap status at a glance

The roadmap (`ROADMAP.md`) defines 21 versions from v0.1 to v1.0.

| Status | Versions | Detail |
|--------|----------|--------|
| ✅ Done | 15 | v0.1 → v0.15 (released up to 0.15.6) |
| ⬜ To do | 6 | v0.16 → v0.21, plus v1.0 |

No version is marked 🚧 (in progress); items move directly from "to do" to "done".

**Overall progress:** ~71% of planned versions completed.

---

## 2. What is done (v0.1 → v0.15)

### Core CLI & emulator lifecycle
- `start`/`stop`/`restart`/`status`/`logs` (native + Docker)
- `env`, `exec`, `shell`, `aws`, `whoami`
- `overview`, `doctor`, `image build`, `config telemetry`
- Real integration tests in CI (Linux, macOS, Windows) against the official emulator `.deb`
- `--port 0`, persistent logs, `AWSEMU_BINARY`

### Services with dedicated commands (v0.3 → v0.15)
S3, SQS, DynamoDB, SNS, Lambda, Secrets Manager, SSM, EventBridge, Kinesis, Step Functions, API Gateway, Cognito (user pools + identity pools), CloudWatch Logs, KMS, EventBridge Scheduler, Pipes, SES v2/SES, AppConfig, Firehose, CloudFormation, ECR, ECS, Athena, Glue, RDS/RDS Data API/ElastiCache, ACM, Route 53, CloudWatch metrics/alarms, X-Ray, S3 Tables, S3 Vectors, Bedrock runtime/Agent runtime.

### Infrastructure & quality
- Seeds (`seed apply/export/validate`), snapshots, per-project `awsemu.toml`
- pytest plugin (`aws_emulator`, `aws_emulator_fresh`), GitHub Action
- `awsemu compose`, Testcontainers modules (Python, Java, Node)
- Proxy with call logging, fault injection, `--bodies`, HAR export, shadow mode, admin token
- `awsemu check` (static + `--from-calls`), `fidelity`, `iam policy`, `proxy cost`
- MCP server (`awsemu mcp`) with guard rails (no real credentials, 127.0.0.1 only)
- Public Python API (`awsemu.api`), service registry, layered architecture, proxy pipeline
- JSON Schemas generated from types, mypy strict, 84% coverage, Hypothesis + mutmut testing
- Lazy commands (`awsemu --version` ~40 ms), caching, one wait helper

---

## 3. What remains (v0.16 → v1.0)

### v0.16 — More services: APIs, search, streaming and AI
AppSync (88.4%), OpenSearch + OpenSearch Serverless (83.8% / 97.6%), MSK + MSK Connect (80.3% / 100%), IoT Core (69.2%), Step Functions activities, Lex v2, AI services (Polly, Comprehend, Rekognition, Textract, Translate).

### v0.17 — More services: the rest of a typical account
Cloud Control API, Resource Groups/Tagging, STS, CloudTrail, EC2 networking, ELBv2, Auto Scaling, EKS, Batch, Elastic Beanstalk, CloudFront, WAFv2, Route 53 Resolver, Cloud Map, CI/CD (CodeBuild, CodePipeline, CodeDeploy, CodeCommit, CodeArtifact, CodeConnections), Verified Permissions, IAM Identity Center, Private CA, Directory Service, DynamoDB Streams, Redshift, EMR, Keyspaces, DocumentDB Elastic, Neptune Analytics, MemoryDB, Amazon MQ, SageMaker, EFS, EBS, Backup, DLM, Config, GuardDuty, Security Hub, CloudWatch Synthetics, RUM, Budgets, Detective.

### v0.18 — More services: recommended gaps
Application Auto Scaling, Transfer Family, Aurora DSQL, DAX, IAM Access Analyzer, Price List API, Resource Explorer, Organizations, Location Service, Transcribe, SageMaker runtime, Personalize, Bedrock Data Automation, Bedrock AgentCore, IoT SiteWise, Greengrass v2, IoT TwinMaker, Lambda MicroVMs, EventBridge V2, End User Messaging, plus a watch list of low-score services.

### v0.19 — Features: the local development loop
`awsemu dev`, partial reset, sample events, Lambda Node/Java/Go packaging, hot reload, S3 sync watch, `trace`, fake data, DynamoDB import/export, web UI, Terraform/CDK wrappers, improved error examples, Podman/remote/Helm.

### v0.20 — Features: testing, CI and safety
IAM enforcement in proxy, API coverage, parallel tests, snapshots between tests, chaos/latency profiles, record-on-AWS-replay-locally, CI report, bug reports upstream, reproduction bundle, secret scanning, OpenTelemetry/Prometheus, MCP resources/prompts.

### v0.21 — Coming from LocalStack
`awslocal`/`tflocal`/`cdklocal` shims, `awsemu migrate localstack`, compatible environment, migration guide.

### v1.0 — Stable distribution
Final name (avoid AWS trademark), PyPI, Testcontainers on Maven Central/npm, Homebrew tap, PyInstaller binaries, prebuilt Docker image, upgrade notes, semver + stability promise, security (threat model, fuzzing, pip-audit, Sigstore), hard environments (offline, corporate CA, ARM, rootless), performance budgets in CI, MkDocs website.

---

## 4. Items without a version

15+ ideas listed in `ROADMAP.md`, including multiple regions, named AWS CLI profile, VS Code extension, dev container feature, shell integration, YAML/CSV output, time travel, teams presets, example apps, accessibility, plugins, docs in other languages, other local emulator backends, Rust embedded mode.

---

## 5. Observations & risks

1. **No "in progress" state.** The legend defines 🚧 but nothing uses it. It is impossible to tell what is actively being worked on versus what is backlog.
2. **Fidelity scores age quickly.** Scores are cited for emulator v1.0.629, v1.0.987 and v1.0.1024. The emulator ships very frequently, so figures should be re-checked with `awsemu fidelity show` before planning.
3. **Roadmap/package version mismatch.** Roadmap versions (v0.10 → v0.15) do not map 1:1 to package releases (0.11.0, 0.13.0, 0.14.0–0.15.6). This can confuse contributors.
4. **GitHub Projects setup was incomplete.** `scripts/daily_changelog.py` and `scripts/agentic_roadmap_analyzer.py` existed, but `.github/workflows/daily-changelog.yml` was missing. It has now been added (commit `9c06f1f`).
5. **Agentic roadmap doc was outdated.** `docs/AGENTIC_ROADMAP.md` referenced 2024-12-03 and aws-cdk as the upstream; it has been updated to match the current state (commit `6fad4b6`).

---

## 6. Recommended next steps

1. **Pick the first v0.16 services** (e.g. AppSync, IoT Core) and create implementation issues.
2. **Add an 🚧 (in progress) marker** convention so active work is visible.
3. **Re-check fidelity scores** against the latest emulator release before committing to v0.16 service estimates.
4. **Enable the daily-changelog workflow** in GitHub Actions secrets (`GITHUB_TOKEN` is automatic; `gh` auth may be needed for issue creation).
5. **Start v0.16** — see the dedicated plan for that version.
