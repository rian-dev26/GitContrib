r"""Batch-collect commits from multiple GitHub repos (shallow clone -> extract -> label -> cleanup)
and retrain GitContrib's commit quality classifier across repositories using GroupShuffleSplit.

Runs 100% locally using git CLI (no GitHub API token required).
Supports safe resume: already-processed repos in the output CSV are skipped automatically.

Usage (start small to test, e.g. 5 repos):
  .\.venv\Scripts\python.exe scripts\batch_collect_and_train.py --limit 5 --commits-per-repo 40

Usage (run all 100 repos):
  .\.venv\Scripts\python.exe scripts\batch_collect_and_train.py --limit 100 --commits-per-repo 40
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Set

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gitcontrib_ml.models.train_commit_quality import train_commit_quality_model
from scripts.export_commits_for_labeling import load_from_git_repo
from scripts.gitbro_label import _list_all_commits, classify_commit, _sanitize_reason


def _read_repo_urls(file_path: Path) -> List[str]:
    urls: List[str] = []
    for line in file_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        urls.append(line)
    return urls


def _repo_name_from_url(url: str) -> str:
    clean = url.rstrip("/")
    if clean.endswith(".git"):
        clean = clean[:-4]
    parts = clean.split("/")
    if len(parts) >= 2:
        return f"{parts[-2]}__{parts[-1]}"
    return parts[-1]


def _shallow_clone(url: str, target_dir: Path, depth: int, timeout: int = 120) -> bool:
    cmd = [
        "git",
        "clone",
        "--depth",
        str(depth),
        "--single-branch",
        "--no-tags",
        "--quiet",
        url,
        str(target_dir),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0:
            print(f"    [SKIP] clone failed: {proc.stderr.strip()[:160]}")
            return False
        return True
    except subprocess.TimeoutExpired:
        print(f"    [SKIP] clone timed out after {timeout}s")
        return False
    except Exception as exc:
        print(f"    [SKIP] clone error: {exc}")
        return False


def _remove_dir(path: Path) -> None:
    def _on_rm_error(func, p, _exc_info):
        try:
            Path(p).chmod(0o700)
            func(p)
        except Exception:
            pass

    if path.exists():
        shutil.rmtree(path, onerror=_on_rm_error)


def process_single_repo(url: str, max_commits: int, work_dir: Path) -> pd.DataFrame | None:
    repo_key = _repo_name_from_url(url)
    clone_dir = work_dir / repo_key
    _remove_dir(clone_dir)

    if not _shallow_clone(url, clone_dir, depth=max_commits):
        _remove_dir(clone_dir)
        return None

    try:
        feat_df = load_from_git_repo(clone_dir, max_commits=max_commits)
        if feat_df.empty:
            print("    [SKIP] no commits extracted")
            return None

        feat_df["repo_name"] = repo_key
        feat_df["sha"] = feat_df["sha"].astype(str).str.strip()

        # Run GitBro diff-based auto-labeling on the same cloned commits
        commits = _list_all_commits(clone_dir)
        commit_map = {c["hash"]: c for c in commits}
        labels = []
        categories = []
        confidences = []
        needs_reviews = []
        reasons = []
        for sha in feat_df["sha"]:
            c = commit_map.get(sha)
            if not c:
                labels.append("")
                categories.append("")
                confidences.append("")
                needs_reviews.append("true")
                reasons.append("")
                continue
            res = classify_commit(clone_dir, c)
            labels.append(res.get("gitbro_label", ""))
            categories.append(res.get("category", ""))
            confidences.append(res.get("confidence", ""))
            needs_reviews.append(res.get("needs_review", ""))
            reasons.append(_sanitize_reason(res.get("reason", "")))

        feat_df["gitbro_label"] = labels
        feat_df["category"] = categories
        feat_df["confidence"] = confidences
        feat_df["needs_review"] = needs_reviews
        feat_df["reason"] = reasons
        feat_df["label"] = labels
        feat_df["label_source"] = "gitbro_auto"
        feat_df = feat_df[feat_df["label"].isin(["YES", "NO"])].copy()
        return feat_df
    except Exception as exc:
        print(f"    [SKIP] processing failed: {exc}")
        return None
    finally:
        _remove_dir(clone_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch clone, extract, label, and retrain on multiple repos.")
    parser.add_argument("--repos-file", type=str, default="data/labeling/repos_100.txt")
    parser.add_argument("--output-csv", type=str, default="data/labeling/multi_repo_dataset.csv")
    parser.add_argument("--models-dir", type=str, default="models/artifacts")
    parser.add_argument("--limit", type=int, default=10, help="Max new repos to process in this run.")
    parser.add_argument("--commits-per-repo", type=int, default=40, help="Shallow clone depth & max commits per repo.")
    parser.add_argument("--no-train", action="store_true", help="Only collect dataset without retraining.")
    parser.add_argument("--include-local", action="store_true", default=True, help="Also merge local commits_final_from_gitbro.csv if present.")
    args = parser.parse_args()

    repos_file = Path(args.repos_file)
    if not repos_file.exists():
        print(f"ERROR: Repos list not found: {repos_file}")
        return 1

    urls = _read_repo_urls(repos_file)
    output_csv = Path(args.output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)

    existing_df = pd.read_csv(output_csv) if output_csv.exists() else pd.DataFrame()
    done_repos: Set[str] = set(existing_df["repo_name"].astype(str).unique()) if not existing_df.empty else set()

    pending_urls = [u for u in urls if _repo_name_from_url(u) not in done_repos]
    batch_urls = pending_urls[: args.limit]

    print(f"Total repos in list   : {len(urls)}")
    print(f"Already processed     : {len(done_repos)}")
    print(f"Processing this batch : {len(batch_urls)} repo(s) (depth={args.commits_per_repo})")

    work_dir = Path(tempfile.gettempdir()) / "gitcontrib_batch_clones"
    work_dir.mkdir(parents=True, exist_ok=True)

    collected_frames: List[pd.DataFrame] = []
    if not existing_df.empty:
        collected_frames.append(existing_df)

    ok_count = 0
    for idx, url in enumerate(batch_urls, start=1):
        name = _repo_name_from_url(url)
        print(f"\n[{idx}/{len(batch_urls)}] {name} ({url})")
        df_repo = process_single_repo(url, max_commits=args.commits_per_repo, work_dir=work_dir)
        if df_repo is not None and not df_repo.empty:
            ok_count += 1
            vc = df_repo["label"].value_counts().to_dict()
            print(f"    [OK] {len(df_repo)} commits ({vc})")
            collected_frames.append(df_repo)
            # Save incrementally after every repo so progress is never lost
            combined = pd.concat(collected_frames, ignore_index=True)
            combined = combined.drop_duplicates(subset=["repo_name", "sha"]).reset_index(drop=True)
            combined.to_csv(output_csv, index=False, encoding="utf-8")

    if not collected_frames:
        print("\nNo commits collected.")
        return 1

    full_df = pd.concat(collected_frames, ignore_index=True)
    full_df = full_df.drop_duplicates(subset=["repo_name", "sha"]).reset_index(drop=True)
    full_df.to_csv(output_csv, index=False, encoding="utf-8")

    print("\n" + "=" * 60)
    print("BATCH COLLECTION SUMMARY")
    print("=" * 60)
    print(f"Repos succeeded this batch : {ok_count}/{len(batch_urls)}")
    print(f"Total repos in dataset     : {full_df['repo_name'].nunique()}")
    print(f"Total commits in dataset   : {len(full_df)}")
    print(f"Label distribution         : {full_df['label'].value_counts().to_dict()}")
    print(f"Saved CSV                  : {output_csv}")

    if args.no_train:
        return 0

    train_frames = [full_df]
    local_csv = Path("data/labeling/commits_final_from_gitbro.csv")
    if args.include_local and local_csv.exists():
        train_frames.append(pd.read_csv(local_csv))
    train_df = pd.concat(train_frames, ignore_index=True)
    train_df = train_df.drop_duplicates(subset=["repo_name", "sha"]).reset_index(drop=True)

    print("\n" + "=" * 60)
    print("RETRAINING COMMIT QUALITY MODEL (CROSS-REPO)")
    print("=" * 60)
    train_commit_quality_model(
        train_df,
        output_dir=Path(args.models_dir),
        test_size=0.2,
        random_state=42,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
