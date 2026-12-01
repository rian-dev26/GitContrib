"""GitContrib End-to-End Test

Simple test to verify GitContrib meets basic requirements.
"""

import sys
import tempfile
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from gitcontrib_ml.extractor import extract_repository
from gitcontrib_ml.features import build_contributor_features, build_commit_features
from gitcontrib_ml.labeling import auto_label_commits


def create_test_repo(repo_path: Path) -> None:
    """Create a test git repository."""
    repo_path.mkdir(parents=True, exist_ok=True)
    
    def run_cmd(cmd):
        subprocess.run(cmd, cwd=repo_path, shell=True, capture_output=True)
    
    # Initialize repo
    run_cmd("git init")
    run_cmd('git config user.email "test1@example.com"')
    run_cmd('git config user.name "Test Author"')
    
    # Create commits
    (repo_path / "README.md").write_text("# Test Project\n")
    run_cmd("git add README.md")
    run_cmd('git commit -m "feat: initial commit"')
    
    (repo_path / "feature.py").write_text("def feature():\n    pass\n")
    run_cmd("git add feature.py")
    run_cmd('git commit -m "feat: add feature module"')
    
    (repo_path / "bugfix.py").write_text("def fix():\n    return True\n")
    run_cmd("git add bugfix.py")
    run_cmd('git commit -m "fix: resolve issue"')


def main():
    """Run end-to-end test."""
    print("🚀 GitContrib End-to-End Test")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_path = Path(tmpdir) / "test_repo"
        output_dir = Path(tmpdir) / "output"
        
        try:
            # Create test repo
            print("[1/3] Creating test repository...")
            create_test_repo(repo_path)
            
            # Extract data
            print("\n[2/3] Extracting data...")
            commits_df, files_df, identity_map = extract_repository(
                repo_path, output_dir, repo_name="test_repo"
            )
            
            # Build features
            print("\n[3/3] Building features...")
            contrib_features = build_contributor_features(commits_df, files_df)
            commit_features = build_commit_features(commits_df, files_df)
            
            # Auto-label
            label_stats = auto_label_commits(commits_df)
            
            print(f"\n✓ TEST PASSED!")
            print(f"  - Extracted {len(commits_df)} commits")
            print(f"  - Built features for {len(contrib_features)} contributors")
            print(f"  - Auto-labeled {label_stats['labeled']} commits")
            print(f"  - Labels: {label_stats['distribution']}")
            
            return True
            
        except Exception as e:
            print(f"\n✗ TEST FAILED!")
            print(f"  Error: {e}")
            import traceback
            traceback.print_exc()
            return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)