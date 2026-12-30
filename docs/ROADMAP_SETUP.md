# GitHub Projects Setup Guide for Roadmap Tracking

This document explains how to set up a GitHub Projects board to visualize the roadmap and work with the changes detected by the daily changelog.

## 🎯 Quick Setup

### 1. Create the GitHub Projects Board

1. Go to: **Repository → Projects** (or https://github.com/skaidan/aws-emulator-cli/projects)
2. Click **New project**
3. Name: `Development Roadmap`
4. Template: **Table** (more flexible than Kanban)
5. Click **Create**

### 2. Configure the Columns

Create these columns:

| Column | Description |
|--------|-------------|
| **Backlog** | Ideas and future changes |
| **To Review** | Detected changes (auto-added) |
| **Planned** | Changes confirmed for the roadmap |
| **In Progress** | Work currently in progress |
| **Done** | Completed |

Or alternatively (simpler):

```
Backlog → To Review → In Progress → Done
```

### 3. Basic Automation (GitHub Projects Auto-add)

**Configure auto-add of issues:**

1. In the Projects board
2. Settings (gear icon top right)
3. **Automation** → "Auto-add to project" → Select "To Review"
4. Apply

**Result:** All created issues appear automatically in "To Review"

### 4. Configure Custom Fields (Table View)

If you use Table view, add these fields:

```
Field Name          | Type      | Values
────────────────────┼───────────┼─────────────────────────
Priority            | Select    | 🔴 High, 🟡 Medium, 🟢 Low
Type                | Select    | Feature, Docs, Bug, Example
Area                | Select    | Core, Docs, Examples, Tests
Effort              | Select    | S, M, L, XL
Status              | Select    | Backlog, Planned, In Progress, Done
Roadmap Version     | Text      | (e.g. v0.16, v0.17)
Review Date         | Date      | (auto-set to today)
```

## 📋 Detected Changes Workflow

### Daily (Automatic):

1. **09:00 UTC** → Workflow `daily-changelog.yml` runs
2. Analyzes changes in the last 24 hours
3. Creates an issue with a categorized summary
4. Issue is labeled with `changelog`, `feature`, `docs`, etc.
5. Issue appears automatically in Projects → "To Review" column

### Manual (Review):

1. Open the Projects board
2. Look at the "To Review" column
3. For each issue:
   - Read the changes summary
   - Decide: Does it affect the roadmap?
   - If yes: Move to "Planned" and assign a version
   - If no: Move to "Done" or close
4. Assign Priority, Type, Effort

## 📊 Example Board

```
┌─────────────────────────────────────────────────────────────────┐
│ Development Roadmap                                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│ Backlog                                                         │
│ ├─ 🔴 Need S3 streaming support (Effort: L)                   │
│ ├─ 🟡 Improve error messages (Effort: M)                      │
│ └─ 🟢 Add more examples (Effort: S)                           │
│                                                                 │
│ To Review                                                       │
│ ├─ [AUTO] Daily Changelog - 2024-12-03 (5 commits)           │
│ │  └─ 📚 Docs: Added agentic architectures                    │
│ │  └─ 🔧 Examples: Added 3-agent system                       │
│ └─ [AUTO] Daily Changelog - 2024-12-02 (3 commits)           │
│    └─ 🐛 Bug: Fixed S3 timeout handling                       │
│                                                                 │
│ Planned (For v0.16)                                           │
│ ├─ 🔴 Implement EventBridge support (Effort: L, v0.16)       │
│ └─ 🟡 Add API Gateway examples (Effort: M, v0.16)            │
│                                                                 │
│ In Progress                                                     │
│ ├─ 🔴 KMS key rotation (Effort: L, v0.15.7)                  │
│ └─ 🟡 Improve proxy debugging (Effort: M, v0.15.7)           │
│                                                                 │
│ Done                                                            │
│ ├─ ✅ Agentic architectures guide (v0.15.4)                  │
│ ├─ ✅ Multi-agent examples (v0.15.4)                         │
│ └─ ✅ Fault injection testing (v0.15.3)                      │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## 🔄 Additional Automation (GitHub Actions)

You can add more automation if you wish. Options:

### Option A: Auto-label and auto-assign

```yaml
# In an additional workflow
- name: Auto-label changelog issues
  if: github.event.issue.title contains 'Daily Changelog'
  run: |
    gh issue edit ${{ github.event.issue.number }} \
      --add-label changelog,review-me \
      --add-assignee @bot-reviewer
```

### Option B: Weekly Summary Issue

```yaml
# Create a combined weekly issue
- name: Weekly roadmap sync
  if: github.event.schedule == '0 9 * * 1'  # Monday
  run: |
    # Create issue with summary of the week
```

### Option C: Auto-move based on labels

```yaml
- name: Auto-organize projects
  if: github.event.issue.labeled
  run: |
    # If label is "in-progress" → move to "In Progress"
```

## 📝 Configuration in `github/workflows/auto-projects.yml`

Here is an optional workflow to automate further:

```yaml
name: Auto-organize Projects

on:
  issues:
    types: [labeled, unlabeled, opened]

permissions:
  contents: read
  issues: write

jobs:
  auto_organize:
    runs-on: ubuntu-latest
    steps:
      - name: Move to 'To Review' if labeled 'changelog'
        if: contains(github.event.issue.labels.*.name, 'changelog')
        run: |
          gh issue edit ${{ github.event.issue.number }} \
            --add-project-v2-field-value=Status -v "To Review"
```

## 💡 Tips & Tricks

### Create filtered views

You can create multiple views of the same board:

- **View: "High Priority"** → Filter by Priority = High
- **View: "v0.16 Roadmap"** → Filter by Roadmap Version = v0.16
- **View: "To Review"** → Filter by Status = To Review

### Export roadmap

```bash
# Use GitHub CLI to export
gh project list --owner skaidan --repo aws-emulator-cli --format json

# Or access directly:
# https://github.com/users/skaidan/projects/X/views/X
```

### Integration with README

In your README.md, you can add a link:

```markdown
## 📋 Roadmap

See the [Development Roadmap](https://github.com/skaidan/aws-emulator-cli/projects/X) 
to follow progress.

Daily detected changes: [`#daily-changelog` label](https://github.com/skaidan/aws-emulator-cli/issues?q=label:changelog)
```

## 🎯 Complete Workflow

```
Day 1: Changes → Git → Workflow (09:00 UTC)
   ↓
Day 1: Script detects changes → Creates issue → Automates Projects
   ↓
Day 1-2: Team reviews on Projects board
   ↓
Day 2-N: Team moves issues between columns
   ↓
Week: Prepare release based on "Done" column
```

## ⚙️ Customization

### Change execution schedule

In `.github/workflows/daily-changelog.yml`:

```yaml
schedule:
  - cron: '30 8 * * *'  # 08:30 UTC
  - cron: '0 17 * * *'  # 17:00 UTC (run twice)
```

### Change frequency

```yaml
schedule:
  - cron: '0 9 * * 1'   # Mondays at 09:00 (weekly)
  - cron: '0 9 * * *'   # Daily at 09:00
```

### Filter changes to review

Edit `scripts/daily_changelog.py`:

```python
# Ignore changes in specific files
ignore_patterns = [
    "*.pyc",
    ".github/workflows/",
    "README.md"
]
```

## 🔗 Useful Resources

- [GitHub Projects Documentation](https://docs.github.com/en/issues/planning-and-tracking-with-projects)
- [GitHub Actions Scheduling](https://docs.github.com/en/actions/using-workflows/events-that-trigger-workflows#schedule)
- [GitHub CLI Issue Commands](https://cli.github.com/manual/gh_issue_create)

## ✅ Setup Checklist

- [ ] Create Projects board "Development Roadmap"
- [ ] Configure columns (Backlog, To Review, Planned, In Progress, Done)
- [ ] Enable auto-add of issues
- [ ] Create custom fields (Priority, Type, Effort, etc.)
- [ ] Verify workflow `daily-changelog.yml` is in `.github/workflows/`
- [ ] Verify script `scripts/daily_changelog.py` is available
- [ ] Run a manual test: `gh workflow run daily-changelog.yml`
- [ ] Verify issue is created automatically
- [ ] Verify issue appears on Projects board
- [ ] Configure notifications for new issues

Done! Your roadmap is automated. 🚀
