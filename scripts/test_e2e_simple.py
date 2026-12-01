"""Simple end-to-end test script to verify GitContrib application meets basic requirements."""

import sys
import tempfile
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from gitcontrib_ml.extractor import extract_repository
from gitcontrib_ml.features import build_contributor_features, build_commit_features
from gitcontrib_ml.labeling import auto_label_commits


def create_test_repo(repo_path: Path) -> None:
    """Create a comprehensive test git repository with various commit types."""
    repo_path.mkdir(parents=True, exist_ok=True)
    
    def run_cmd(cmd):
        subprocess.run(cmd, cwd=repo_path, shell=True, capture_output=True)
    
    # Initialize repo
    run_cmd("git init")
    run_cmd('git config user.email "test1@example.com"')
    run_cmd('git config user.name "Test Author"')
    
    # Initial commit - should be auto-labeled as 'feat'
    test_file = repo_path / "README.md"
    test_file.write_text("# Test Project\nInitial commit")
    run_cmd("git add README.md")
    run_cmd('git commit -m "feat: initial commit"')
    
    # Feature commit - should be auto-labeled as 'feat'
    test_file.write_text("# Test Project\nAdded feature X")
    (repo_path / "feature.py").write_text("def feature():\n    pass\n")
    run_cmd("git add .")
    run_cmd('git commit -m "feat: add feature module"')
    
    # Bug fix commit - should be auto-labeled as 'fix'
    (repo_path / "bugfix.py").write_text("def fix():\n    return True\n")
    run_cmd("git add bugfix.py")
    run_cmd('git commit -m "fix: resolve issue #123"')


def test_basic_functionality():
    """Test basic GitContrib functionality."""
    print("🚀 Starting GitContrib Basic Functionality Test")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_path = Path(tmpdir) / "test_repo"
        output_dir = Path(tmpdir) / "output"
        
        try:
            # Create test repository
            print("[1/3] Creating test repository...")
            create_test_repo(repo_path)
            
            # Extract data
            print("\n[2/3] Extracting commits and files...")
            commits_df, files_df, identity_map = extract_repository(
                repo_path, output_dir, repo_name="test_repo"
            )
            
            # Test feature engineering
            print("\n[3/3] Testing feature engineering...")
            contrib_features = build_contributor_features(commits_df, files_df)
            commit_features = build_commit_features(commits_df, files_df)
            
            # Test auto-labeling
            label_stats = auto_label_commits(commits_df)
            
            print(f"\n✓ Test PASSED!")
            print(f"  Extracted {len(commits_df)} commits and {len(files_df)} files")
            print(f"  Processed {len(contrib_features)} contributors and {len(commit_features)} commit features")
            print(f"  Auto-labeled {label_stats['labeled']} commits")
            print(f"  Label distribution: {label_stats['distribution']}")
            
            return True
            
        except Exception as e:
            print(f"\n✗ Test FAILED!")
            print(f"  Error: {e}")
            import traceback
            traceback.print_exc()
            return False


if __name__ == "__main__":
    success = test_basic_functionality()
    sys.exit(0 if success else 1)