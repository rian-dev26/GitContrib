"""Comprehensive End-to-End Test Suite for GitContrib Application Requirements.

Tests all key functional stages:
1. Git repository setup with multi-author & conventional commits
2. Commit and file data extraction (gitcontrib_ml.extractor)
3. Contributor & commit feature engineering (gitcontrib_ml.features)
4. Conventional commit auto-labeling (gitcontrib_ml.labeling)
5. ML Analysis & Prediction pipeline (backend.app.extraction / MLPredictor)
6. Authentication & JWT security (backend.app.auth)
7. CSV report export (backend.app.export_csv)
8. PDF report export with fallback check (backend.app.export_pdf)
"""

import sys
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any

# Configure project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

from gitcontrib_ml.extractor import extract_repository
from gitcontrib_ml.features import build_contributor_features, build_commit_features
from gitcontrib_ml.labeling import auto_label_commits


class GitContribE2ETester:
    """Comprehensive end-to-end tester for GitContrib application requirements."""

    def __init__(self):
        self.test_results: List[Dict[str, Any]] = []
        self.start_time = datetime.now()

    def log_test(self, test_name: str, status: str, details: str = "", error: Exception = None):
        """Log test result with formatted output."""
        result = {
            "test_name": test_name,
            "status": status,
            "details": details,
            "error": str(error) if error else None,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)

        status_icon = "✓" if status == "PASSED" else "✗" if status == "FAILED" else "!"
        print(f"{status_icon} [{status}] {test_name}")
        if details:
            print(f"   Details: {details}")
        if error:
            print(f"   Error: {error}")

    def create_test_repo(self, repo_path: Path) -> None:
        """Create a comprehensive test git repository with multiple authors and commit types."""
        repo_path.mkdir(parents=True, exist_ok=True)

        def run_cmd(cmd: str):
            res = subprocess.run(
                cmd,
                cwd=repo_path,
                shell=True,
                capture_output=True,
                text=True
            )
            if res.returncode != 0:
                raise RuntimeError(f"Command failed: {cmd}\nStderr: {res.stderr}")

        # Initialize repository
        run_cmd("git init")
        run_cmd('git config user.email "alice@example.com"')
        run_cmd('git config user.name "Alice Dev"')

        # Commit 1: Initial commit (feat) by Alice
        (repo_path / "README.md").write_text("# Test Project\nInitial commit documentation.\n")
        run_cmd("git add README.md")
        run_cmd('git commit -m "feat: initial repository setup"')

        # Commit 2: Feature module (feat) by Alice
        (repo_path / "app.py").write_text("def main():\n    print('Hello World')\n\nif __name__ == '__main__':\n    main()\n")
        run_cmd("git add app.py")
        run_cmd('git commit -m "feat: implement main application entrypoint"')

        # Commit 3: Bug fix (fix) by Bob
        run_cmd('git config user.email "bob@example.com"')
        run_cmd('git config user.name "Bob Fixer"')
        (repo_path / "app.py").write_text("def main():\n    # Fixed bug in greeting\n    print('Hello GitContrib!')\n\nif __name__ == '__main__':\n    main()\n")
        run_cmd("git add app.py")
        run_cmd('git commit -m "fix: resolve incorrect greeting output in main"')

        # Commit 4: Documentation (docs) by Charlie
        run_cmd('git config user.email "charlie@example.com"')
        run_cmd('git config user.name "Charlie Writer"')
        (repo_path / "CONTRIBUTING.md").write_text("# Contributing Guide\n1. Fork\n2. Branch\n3. PR\n")
        run_cmd("git add CONTRIBUTING.md")
        run_cmd('git commit -m "docs: add comprehensive contribution guide"')

        # Commit 5: Refactor (refactor) by Alice
        run_cmd('git config user.email "alice@example.com"')
        run_cmd('git config user.name "Alice Dev"')
        (repo_path / "utils.py").write_text("def format_name(name: str) -> str:\n    return name.strip().title()\n")
        run_cmd("git add utils.py")
        run_cmd('git commit -m "refactor: extract string helper into utils"')

    def run_all_tests(self) -> bool:
        """Run complete test suite and display summary."""
        print("=" * 70)
        print("🚀 GITCONTRIB FULL END-TO-END VERIFICATION SUITE")
        print("=" * 70)

        with tempfile.TemporaryDirectory() as tmpdir:
            temp_path = Path(tmpdir)
            repo_path = temp_path / "sample_git_repo"
            output_dir = temp_path / "output_artifacts"

            # 1. Test Repo Creation
            try:
                self.create_test_repo(repo_path)
                self.log_test(
                    "Repository Setup",
                    "PASSED",
                    f"Created repository with 5 commits across 3 authors at {repo_path.name}"
                )
            except Exception as e:
                self.log_test("Repository Setup", "FAILED", error=e)
                return False

            # 2. Test Extraction Pipeline
            commits_df = None
            files_df = None
            identity_map = None
            try:
                commits_df, files_df, identity_map = extract_repository(
                    repo_path,
                    output_dir,
                    repo_name="test_sample_repo"
                )
                assert len(commits_df) == 5, f"Expected 5 commits, got {len(commits_df)}"
                assert len(files_df) >= 5, f"Expected at least 5 file changes, got {len(files_df)}"
                assert len(identity_map) == 3, f"Expected 3 unique authors, got {len(identity_map)}"

                self.log_test(
                    "Data Extraction Pipeline",
                    "PASSED",
                    f"Extracted {len(commits_df)} commits, {len(files_df)} file changes, {len(identity_map)} contributors"
                )
            except Exception as e:
                self.log_test("Data Extraction Pipeline", "FAILED", error=e)
                return False

            # 3. Test Feature Engineering
            contrib_features = None
            commit_features = None
            try:
                contrib_features = build_contributor_features(commits_df, files_df)
                commit_features = build_commit_features(commits_df, files_df)

                assert len(contrib_features) == 3, f"Expected 3 contributor feature rows, got {len(contrib_features)}"
                assert len(commit_features) == 5, f"Expected 5 commit feature rows, got {len(commit_features)}"

                required_contrib_cols = ["author_id", "total_commits", "lines_added", "lines_deleted"]
                for col in required_contrib_cols:
                    assert col in contrib_features.columns, f"Missing contributor column: {col}"

                self.log_test(
                    "Feature Engineering",
                    "PASSED",
                    f"Built features for {len(contrib_features)} contributors & {len(commit_features)} commits"
                )
            except Exception as e:
                self.log_test("Feature Engineering", "FAILED", error=e)
                return False

            # 4. Test Auto-Labeling
            try:
                label_stats = auto_label_commits(commits_df)
                assert label_stats["total"] == 5, f"Expected total 5 commits, got {label_stats['total']}"
                assert label_stats["labeled"] == 5, f"Expected 5 labeled commits, got {label_stats['labeled']}"

                dist = label_stats["distribution"]
                assert dist.get("feat") == 2, f"Expected 2 'feat' commits, got {dist.get('feat')}"
                assert dist.get("fix") == 1, f"Expected 1 'fix' commit, got {dist.get('fix')}"
                assert dist.get("docs") == 1, f"Expected 1 'docs' commit, got {dist.get('docs')}"
                assert dist.get("refactor") == 1, f"Expected 1 'refactor' commit, got {dist.get('refactor')}"

                self.log_test(
                    "Commit Auto-Labeling",
                    "PASSED",
                    f"100% labeled ({label_stats['labeled']}/5 commits). Distribution: {dist}"
                )
            except Exception as e:
                self.log_test("Commit Auto-Labeling", "FAILED", error=e)
                return False

            # 5. Test Backend ML Analysis Pipeline
            analysis_result = None
            try:
                from backend.app.extraction import analyze_repo
                analysis_result = analyze_repo(
                    repo_path=repo_path,
                    repo_name="test_sample_repo"
                )

                assert "n_commits" in analysis_result and analysis_result["n_commits"] == 5
                assert "contributors" in analysis_result and len(analysis_result["contributors"]) == 3
                assert "commits" in analysis_result and len(analysis_result["commits"]) == 5

                self.log_test(
                    "ML Analysis & Prediction Pipeline",
                    "PASSED",
                    f"Analysis output formatted correctly with {analysis_result['n_contributors']} contributors and {analysis_result['n_commits']} commits"
                )
            except Exception as e:
                self.log_test("ML Analysis & Prediction Pipeline", "FAILED", error=e)
                return False

            # 6. Test Authentication & JWT Handling
            try:
                from backend.app.auth import create_access_token, verify_token
                token = create_access_token(data={"sub": "test_user", "role": "admin"})
                assert isinstance(token, str) and len(token) > 20, "Invalid JWT token generated"

                payload = verify_token(token)
                assert payload.get("sub") == "test_user", "Token payload subject mismatch"

                self.log_test(
                    "Authentication & JWT Security",
                    "PASSED",
                    f"Created and verified JWT token for user '{payload.get('sub')}'"
                )
            except Exception as e:
                self.log_test("Authentication & JWT Security", "FAILED", error=e)

            # Unified data structure for export tests
            export_payload = {
                "repo_name": "test_sample_repo",
                "summary": {
                    "total_commits": 5,
                    "total_contributors": 3,
                    "total_lines_added": int(contrib_features["lines_added"].sum()) if contrib_features is not None else 20,
                    "total_lines_deleted": int(contrib_features["lines_deleted"].sum()) if contrib_features is not None else 0,
                },
                "contributors": analysis_result.get("contributors", []),
                "commits": analysis_result.get("commits", [])
            }

            # 7. Test CSV Export
            try:
                from backend.app.export_csv import export_to_csv
                csv_bytes = export_to_csv(export_payload)
                assert isinstance(csv_bytes, (bytes, str)), "Expected bytes or str output from CSV exporter"
                csv_str = csv_bytes.decode("utf-8") if isinstance(csv_bytes, bytes) else csv_bytes
                assert "GitContrib Analysis Report" in csv_str
                assert "CONTRIBUTORS" in csv_str
                assert "Alice Dev" in csv_str or "Bob Fixer" in csv_str

                self.log_test(
                    "CSV Report Export",
                    "PASSED",
                    f"Generated valid CSV output ({len(csv_str)} characters)"
                )
            except Exception as e:
                self.log_test("CSV Report Export", "FAILED", error=e)

            # 8. Test PDF Export & Fallback Mechanism
            try:
                import importlib.util
                reportlab_installed = importlib.util.find_spec("reportlab") is not None

                from backend.app.export_pdf import export_to_pdf
                pdf_output = export_to_pdf(export_payload)
                assert isinstance(pdf_output, (bytes, bytearray)), "Expected bytes output from PDF exporter"

                if reportlab_installed:
                    assert pdf_output.startswith(b"%PDF"), "Generated file does not have valid PDF header"
                    self.log_test(
                        "PDF Report Export",
                        "PASSED",
                        f"Generated valid binary PDF document ({len(pdf_output)} bytes)"
                    )
                else:
                    # Graceful fallback to CSV when reportlab is not present
                    csv_preview = pdf_output[:50].decode("utf-8", errors="ignore")
                    assert "GitContrib Analysis Report" in csv_preview or len(pdf_output) > 50
                    self.log_test(
                        "PDF Report Export (Fallback)",
                        "PASSED",
                        f"reportlab not installed; gracefully fell back to CSV format ({len(pdf_output)} bytes)"
                    )
            except Exception as e:
                self.log_test("PDF Report Export", "FAILED", error=e)

        self.print_summary()
        all_passed = all(t["status"] == "PASSED" for t in self.test_results)
        return all_passed

    def print_summary(self):
        """Print test execution summary table."""
        duration = (datetime.now() - self.start_time).total_seconds()
        passed_count = sum(1 for t in self.test_results if t["status"] == "PASSED")
        failed_count = sum(1 for t in self.test_results if t["status"] == "FAILED")
        total_count = len(self.test_results)

        print("\n" + "=" * 70)
        print("📊 TEST SUMMARY REPORT")
        print("=" * 70)
        print(f"Total Tests : {total_count}")
        print(f"Passed      : {passed_count}")
        print(f"Failed      : {failed_count}")
        print(f"Duration    : {duration:.2f}s")
        print("-" * 70)

        for res in self.test_results:
            icon = "✓" if res["status"] == "PASSED" else "✗"
            print(f" {icon} {res['test_name']:<35} : {res['status']}")

        print("=" * 70)
        if failed_count == 0:
            print("🎉 ALL REQUIREMENTS & E2E PIPELINE TESTS PASSED!")
        else:
            print(f"⚠️  {failed_count} TEST(S) FAILED. Please review the details above.")
        print("=" * 70 + "\n")


if __name__ == "__main__":
    tester = GitContribE2ETester()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)
