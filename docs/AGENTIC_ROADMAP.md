# 🤖 Agentic Roadmap System

Intelligent automation that analyzes daily detected changes and makes automatic decisions about the roadmap.

## 🎯 Objective

Connect the **Daily Changelog** system with an **intelligent agent** that:

1. **Detects** changes in the repository (commits, releases, upstream AWS Emulator updates)
2. **Analyzes** their relevance and impact on `awsemu`
3. **Verifies** if they are already in the roadmap (`ROADMAP.md`)
4. **Decides** automatically whether to adopt them
5. **Breaks down** the necessary tasks
6. **Creates issues** automatically with subtasks

The system runs on GitHub Actions and feeds the **Development Roadmap** project board.

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   DAILY CHANGELOG                           │
│         (detects changes every 24 hours)                    │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
         ┌──────────────────────────────┐
         │  Workflow Job 1: Changelog   │
         │  - Runs daily_changelog.py   │
         │  - Creates GitHub Issue      │
         │  - Output: changelog_data    │
         └──────────────────────────────┘
                       │
                       ↓
         ┌──────────────────────────────┐
         │  Workflow Job 2: Analysis    │ ← 🤖 AGENT
         │  - Reads changelog_data      │
         │  - Consults Projects         │
         │  - Analyzes impact           │
         │  - Makes decision            │
         └──────────────────────────────┘
                       │
                 ┌─────┴─────┐
                 │           │
                 ↓           ↓
      ┌─────────────────┐ ┌──────────────┐
      │  Create Issue   │ │  Create Tasks│
      │  in Projects    │ │  (subtasks)  │
      └─────────────────┘ └──────────────┘
```

## 📊 Components

### 1. **Daily Changelog** (`scripts/daily_changelog.py`)

**Responsibility:** Detect repository changes and create a daily issue

```
Input: git commits from the last 24 hours
  ↓
Action: Analyze commits/PRs and changed files
  ↓
Output: Categorized GitHub Issue + structured changelog_data
```

**Categories:**
- ✨ Features (new functionality)
- 🐛 Bug Fixes (corrections)
- 📚 Documentation (doc improvements)
- ⚠️ Breaking Changes (incompatible changes)
- 🔧 Dependencies (updates)

### 2. **Agentic Analyzer** (`scripts/agentic_roadmap_analyzer.py`) 🤖

**Responsibility:** Intelligent analysis and automatic decision

```
Input: GitHub Issue from the Changelog
  ↓
Action 1: Read the detected change
Action 2: Consult current roadmap (GitHub Projects + ROADMAP.md)
Action 3: Evaluate if it's already there
  ├─ ✅ If yes → Skip (no duplication)
  └─ ❌ If no → Continue
Action 4: Impact analysis
  ├─ Type of change
  ├─ Priority
  ├─ Affected areas
  └─ Estimated effort
Action 5: Adoption decision
  ├─ Security bugs → Always adopt
  ├─ Breaking changes → Manual review
  ├─ Features → Evaluate alignment with roadmap
  ├─ Docs → Generally adopt
  └─ Dependencies → Verify compatibility
Action 6: Generate tasks
  ├─ Review & Assessment
  ├─ Implementation
  ├─ Testing
  ├─ Documentation
  └─ Integration
Action 7: Create issue with subtasks
  ↓
Output: Issue in GitHub Projects + task list
```

### 3. **GitHub Actions Workflow** (`.github/workflows/daily-changelog.yml`)

**Responsibility:** Orchestrate both jobs

```yaml
Job 1: changelog
  └─ Runs daily_changelog.py
  └─ Creates issue
  └─ Output: changelog_data

Job 2: agentic-analysis (depends: changelog)
  └─ Reads changelog_data
  └─ Runs agentic_roadmap_analyzer.py
  └─ Creates/updates issues
```

The workflow runs daily at 09:00 UTC and can also be triggered manually (`workflow_dispatch`).

## 🤖 Agent Logic

### Decision Criteria

#### For Bug Fixes

```
If: "security" in description
  → Adopt immediately (HIGH priority)
If: Other bugs
  → Adopt (MEDIUM priority) for next release
```

#### For Features

```
If: Aligns with current roadmap (ROADMAP.md / GitHub Projects)
  → Adopt (priority according to impact)
If: Not aligned
  → Manual review
```

#### For Breaking Changes

```
→ Always manual review
→ Require strategic decision
```

#### For Documentation

```
→ Generally adopt (LOW effort)
```

#### For Dependencies

```
If: Major update
  → Verify compatibility first
If: Minor/Patch
  → Generally adopt
```

### Affected Areas

The agent automatically identifies which project areas are affected:

```python
areas = {
    "Core": ["core", "main", "infrastructure"],
    "Lambda": ["lambda", "function"],
    "S3": ["s3", "storage", "bucket"],
    "Events": ["event", "eventbridge", "sns", "sqs"],
    "Monitoring": ["logs", "cloudwatch", "metrics"],
    "Documentation": ["docs", "readme"],
    "Testing": ["test", "ci", "coverage"],
}
```

### Effort Estimation

```
Docs              → S (Small)
Bug (no security) → S or M depending on complexity
Feature           → M or L depending on tasks
Breaking change   → XL (requires planning)
Dependency        → S or M depending on update type
```

## 📋 Task Breakdown

Each change type generates specific tasks:

### For Features

```
1. 🔍 Review feature changes: [title]
2. 📋 Evaluate impact on areas: [areas]
3. 🔧 Implement new feature integration
4. 🧪 Write tests for coverage
5. 📚 Update documentation
6. ✅ Validate with awsemu
```

### For Bug Fixes

```
1. 🔍 Review bug changes: [title]
2. 📋 Evaluate impact on areas: [areas]
3. 🐛 Replicate bug locally
4. 🔧 Implement fix
5. 🧪 Create regression test
6. ✅ Validate nothing breaks
```

### For Dependencies

```
1. 🔍 Review dependency changes: [title]
2. 📋 Evaluate impact on areas: [areas]
3. 📦 Update dependency
4. 🧪 Verify compatibility
5. ✅ Run test suite
6. 🔍 Review dependency changelog
```

### For Breaking Changes

```
1. 🔍 Review breaking changes: [title]
2. ⚠️  Evaluate migration strategy
3. 📚 Write migration guide
4. 🧪 Create compatibility tests
5. 🎯 Plan release strategy
```

## 🔄 Complete Flow

### Day 1 - 09:00 UTC

```
Workflow triggers (schedule or manual)
  ↓
Job 1: Daily Changelog
  ├─ Detects N changes in the last 24 hours
  ├─ Categorizes: features, bugs, docs, etc.
  ├─ Creates issue: "Daily Changelog - YYYY-MM-DD (N commits)"
  └─ Output: changelog_data (JSON)
  ↓
Job 2: Agentic Analysis
  ├─ Reads the changes
  ├─ Verifies current roadmap (ROADMAP.md + Projects)
  ├─ Analysis of each change:
  │  ├─ Feature A: ✅ Adopt (aligned, HIGH)
  │  ├─ Feature B: ⏸️ Review (not aligned)
  │  ├─ Bug A: ✅ Adopt (security, HIGH)
  │  ├─ Bug B: ✅ Adopt (normal, MEDIUM)
  │  └─ Doc: ✅ Adopt (LOW)
  ├─ Creates new issues for adopted changes
  ├─ Each issue with a specific task checklist
  └─ All in Projects "Development Roadmap"
  ↓
Team reviews (1-5 min)
  ├─ New issues created automatically
  ├─ Some already in "To Review" (auto-add)
  ├─ Issues requiring manual decision flagged
  └─ Roadmap updated
```

### Week - Decisions

```
Monday-Friday
  ├─ Daily: New changes detected
  ├─ Daily: Issues created automatically
  ├─ Manual: Team reviews and organizes
  │  ├─ Move HIGH → "In Progress"
  │  ├─ Move decided → "Planned"
  │  └─ Move irrelevant → "Done"
  └─ Manual: Team works on tasks
  
Weekend
  └─ Prepare release based on "Done" column
```

## 🧪 Verification

### Manual Test

```bash
# 1. Run the workflow manually
gh workflow run daily-changelog.yml

# 2. View execution
gh workflow view daily-changelog.yml --watch

# 3. View created issues
gh issue list --label changelog

# 4. View updated projects
gh project item-list "Development Roadmap" --format json
```

### Verify Logic Locally

```bash
# See what changes would be detected
git log --since="24 hours ago" --oneline

# Test scripts locally
python scripts/daily_changelog.py
echo '{"changes": [...]}' | python scripts/agentic_roadmap_analyzer.py
```

## ⚙️ Customization

### Change Decision Criteria

Edit `scripts/agentic_roadmap_analyzer.py`:

```python
def _should_adopt_heuristic(self, change: ChangeItem, roadmap_context: str) -> bool:
    # Change logic here
    if change.type == "feature":
        # Your custom logic
        pass
```

### Change Generated Tasks

Edit the `_generate_tasks()` method:

```python
def _generate_tasks(self, change: ChangeItem, affected_areas: list[str]) -> list[str]:
    tasks = [...]
    if change.type == "feature":
        tasks.extend([
            # Your custom tasks
        ])
    return tasks
```

### Change Schedule

Edit `.github/workflows/daily-changelog.yml`:

```yaml
schedule:
  - cron: '0 9 * * *'   # Change here (09:00 UTC daily)
```

## 🔗 Integration with Process

```
Release Planning
      ↑
      │
GitHub Projects "Development Roadmap"
      ↑
      │
Agentic Roadmap Analyzer 🤖
      ↑
      │
Daily Changelog Detector
      ↑
      │
Repository Changes (commits, releases, AWS Emulator updates)
```

## 📊 Benefits

| Aspect | Benefit |
|--------|---------|
| **Automation** | 0 manual intervention for simple decisions |
| **Consistency** | Uniform criteria applied always |
| **Speed** | Decisions in seconds, not hours |
| **Auditability** | Reasoning explained in each issue |
| **Scalability** | Works with 1 or 100 changes/day |
| **Intelligence** | Learns project context |

## 🎯 Next Improvements

- [ ] Use Claude API directly for more sophisticated analysis
- [ ] Machine learning for change classification
- [ ] Decision history for feedback loop
- [ ] Slack/email notifications for important decisions
- [ ] Change trend dashboard
- [ ] Auto-assignment to team members
- [ ] Integration with CI/CD pipeline
- [ ] Scan AWS Emulator upstream releases and propose roadmap updates

## 📚 Reference

- **Daily Changelog**: `scripts/daily_changelog.py`
- **Agentic Analyzer**: `scripts/agentic_roadmap_analyzer.py`
- **Workflow**: `.github/workflows/daily-changelog.yml`
- **Roadmap**: `ROADMAP.md`
- **Roadmap Setup**: `docs/ROADMAP_SETUP.md`

---

**Status:** ✅ Implemented and ready to use  
**Last updated:** 2026-12-30
