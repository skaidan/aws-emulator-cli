"""
Daily changelog analyzer - Detects changes in the last 24 hours and creates GitHub issues
Run by: .github/workflows/daily-changelog.yml
"""
import os
import json
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
from typing import List, Dict, Tuple
import sys


class ChangelogAnalyzer:
    """Analyzes git commits and creates categorized summaries"""
    
    def __init__(self):
        self.repo_root = Path(os.getcwd())
        self.hours_lookback = 24
    
    def get_recent_commits(self) -> List[Dict]:
        """Get commits from the last N hours"""
        since = f"{self.hours_lookback} hours ago"
        
        # git log --since="24 hours ago" --format="%H|%s|%b|%an|%aI|%D"
        result = subprocess.run(
            ["git", "log", f"--since={since}", "--format=%H|%s|%b|%an|%aI|%D"],
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            print("Error getting git log:", result.stderr)
            return []
        
        commits = []
        for line in result.stdout.strip().split("\n"):
            if not line:
                continue
            
            parts = line.split("|", 5)
            if len(parts) >= 5:
                commits.append({
                    "hash": parts[0][:7],
                    "message": parts[1],
                    "body": parts[2] if len(parts) > 2 else "",
                    "author": parts[3],
                    "timestamp": parts[4],
                    "refs": parts[5] if len(parts) > 5 else "",
                })
        
        return commits
    
    def get_changed_files(self, commits: List[Dict]) -> Dict[str, List[str]]:
        """Get files changed in commits"""
        changed_files = {
            "docs": [],
            "examples": [],
            "src": [],
            "tests": [],
            "other": [],
        }
        
        for commit in commits:
            # Get files for this commit
            result = subprocess.run(
                ["git", "show", "--name-status", "--format=", commit["hash"]],
                capture_output=True,
                text=True
            )
            
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                
                parts = line.split("\t")
                if len(parts) >= 2:
                    status, filepath = parts[0], parts[1]
                    
                    if "docs/" in filepath:
                        changed_files["docs"].append(filepath)
                    elif "examples/" in filepath:
                        changed_files["examples"].append(filepath)
                    elif "src/" in filepath:
                        changed_files["src"].append(filepath)
                    elif "tests/" in filepath:
                        changed_files["tests"].append(filepath)
                    else:
                        changed_files["other"].append(filepath)
        
        # Deduplicate
        for key in changed_files:
            changed_files[key] = list(set(changed_files[key]))
        
        return changed_files
    
    def categorize_changes(self, commits: List[Dict], files: Dict[str, List[str]]) -> Dict:
        """Categorize changes by type"""
        categories = {
            "features": [],
            "docs": [],
            "examples": [],
            "bug_fixes": [],
            "refactoring": [],
            "other": [],
        }
        
        keywords = {
            "docs": ["docs:", "documentation", "readme", "guide"],
            "examples": ["examples:", "example", "add example"],
            "bug_fixes": ["fix:", "fixed", "bug", "issue"],
            "features": ["feat:", "feature", "add", "new"],
            "refactoring": ["refactor:", "refactor", "cleanup"],
        }
        
        for commit in commits:
            msg = commit["message"].lower()
            categorized = False
            
            for category, keywords_list in keywords.items():
                for keyword in keywords_list:
                    if keyword in msg:
                        categories[category].append(commit)
                        categorized = True
                        break
                if categorized:
                    break
            
            if not categorized:
                categories["other"].append(commit)
        
        return categories
    
    def generate_issue_body(
        self,
        commits: List[Dict],
        categories: Dict,
        files: Dict[str, List[str]],
    ) -> Tuple[str, str, List[str]]:
        """Generate GitHub issue title, body, and labels"""
        
        total_commits = len(commits)
        timestamp = datetime.now().strftime("%Y-%m-%d")
        title = f"📋 Daily Changelog - {timestamp} ({total_commits} commits)"
        
        # Build issue body
        body = f"""## Daily Change Summary
Automated daily review of changes to track roadmap items.

**Period:** Last 24 hours  
**Commits:** {total_commits}  
**Author:** Changelog Bot

---

## 📊 Changes by Category
"""
        
        # Categories section
        for category, commits_list in categories.items():
            if commits_list:
                display_name = {
                    "features": "✨ Features",
                    "docs": "📚 Documentation",
                    "examples": "🔧 Examples",
                    "bug_fixes": "🐛 Bug Fixes",
                    "refactoring": "♻️ Refactoring",
                    "other": "📦 Other",
                }
                
                body += f"\n### {display_name.get(category, category)} ({len(commits_list)})\n"
                for commit in commits_list[:5]:  # Show top 5
                    body += f"- `{commit['hash']}` {commit['message']} (@{commit['author']})\n"
                
                if len(commits_list) > 5:
                    body += f"- ... and {len(commits_list) - 5} more\n"
        
        # Files changed section
        body += "\n## 📁 Files Changed by Area\n"
        for area, files_list in files.items():
            if files_list:
                body += f"\n**{area.upper()}** ({len(files_list)} files)\n"
                for file in files_list[:3]:
                    body += f"- {file}\n"
                if len(files_list) > 3:
                    body += f"- ... and {len(files_list) - 3} more\n"
        
        # Suggested actions
        body += "\n## 🎯 Next Steps\n"
        body += "- [ ] Review changes above\n"
        body += "- [ ] Update roadmap if needed\n"
        body += "- [ ] Check for items affecting current milestones\n"
        body += "- [ ] Label related issues/PRs\n"
        
        # Labels to apply
        labels = ["changelog", "bot"]
        
        if any(c["message"].lower().startswith("feat") for c in commits):
            labels.append("feature")
        if any(c["message"].lower().startswith("fix") for c in commits):
            labels.append("bug")
        if any(c["message"].lower().startswith("docs") for c in commits):
            labels.append("documentation")
        
        return title, body, labels
    
    def analyze(self) -> Tuple[str, str, List[str], bool]:
        """Main analysis method"""
        commits = self.get_recent_commits()
        
        if not commits:
            print("No commits found in the last 24 hours")
            return "", "", [], False
        
        print(f"Found {len(commits)} commits")
        
        files = self.get_changed_files(commits)
        categories = self.categorize_changes(commits, files)
        
        title, body, labels = self.generate_issue_body(commits, categories, files)
        
        return title, body, labels, True


def create_github_issue(title: str, body: str, labels: List[str]):
    """Create a GitHub issue using GitHub CLI or API"""
    
    # Using GitHub CLI (gh) if available
    if os.environ.get("GITHUB_TOKEN"):
        print("Creating issue with GitHub CLI...")
        cmd = [
            "gh", "issue", "create",
            "--title", title,
            "--body", body,
        ]
        
        for label in labels:
            cmd.extend(["--label", label])
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"✅ Issue created: {result.stdout.strip()}")
            return True
        else:
            print(f"❌ Error creating issue: {result.stderr}")
            return False
    else:
        print("❌ GITHUB_TOKEN not set, cannot create issue")
        print("\nIssue content that would be created:")
        print(f"Title: {title}")
        print(f"Body:\n{body}")
        print(f"Labels: {labels}")
        return False


def main():
    """Main entry point"""
    print("🤖 Daily Changelog Analyzer")
    print("=" * 60)
    
    analyzer = ChangelogAnalyzer()
    title, body, labels, success = analyzer.analyze()
    
    if not success:
        print("No changes to report")
        return 0
    
    print(f"\n✅ Analysis complete")
    print(f"   Title: {title}")
    print(f"   Labels: {', '.join(labels)}")
    print(f"   Body length: {len(body)} chars")
    
    # Create the issue
    if create_github_issue(title, body, labels):
        print("\n✅ Changelog issue created successfully!")
        return 0
    else:
        print("\n⚠️  Could not create issue (but analysis was successful)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
