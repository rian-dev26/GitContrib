r"""Build a training-ready commit quality dataset by joining `gitbro/labels.csv`
with full commit-level features extracted from the git repository.

By default, uses `human_label` whenever present. Pass `--include-unverified`
to fall back to `gitbro_label` for rows where `human_label` is still empty
(marked explicitly with `label_source = gitbro_unverified`).

Usage:
  .\.venv\Scripts\python.exe scripts\build_dataset_from_gitbro.py --include-unverified
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.export_commits_for_labeling import load_from_git_repo


def _norm_label(val) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip().upper()
    return s if s in {"YES", "NO"} else ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build final training CSV from gitbro/labels.csv.")
    parser.add_argument("--repo", type=str, default=".", help="Path to target git repo.")
    parser.add_argument("--gitbro-csv", type=str, default="gitbro/labels.csv", help="Path to gitbro/labels.csv.")
    parser.add_argument(
        "--output",
        type=str,
        default="data/labeling/commits_final_from_gitbro.csv",
        help="Output training CSV path.",
    )
    parser.add_argument(
        "--include-unverified",
        action="store_true",
        help="Fall back to gitbro_label when human_label is blank (flagged as gitbro_unverified).",
    )
    parser.add_argument(
        "--exclude-needs-review",
        action="store_true",
        help="Drop rows where needs_review=true (useful for cleaner initial training).",
    )
    args = parser.parse_args()

    repo_path = Path(args.repo).resolve()
    gitbro_path = Path(args.gitbro_csv)
    if not gitbro_path.exists():
        print(f"ERROR: {gitbro_path} not found. Run scripts/gitbro_label.py first.")
        return 1

    gitbro_df = pd.read_csv(gitbro_path)
    gitbro_df["hash"] = gitbro_df["hash"].astype(str).str.strip()
    gitbro_df["human_label_norm"] = gitbro_df.get("human_label", pd.Series("", index=gitbro_df.index)).apply(_norm_label)
    gitbro_df["gitbro_label_norm"] = gitbro_df.get("gitbro_label", pd.Series("", index=gitbro_df.index)).apply(_norm_label)

    # Extract full commit-level features for all commits in the repo
    max_commits = max(len(gitbro_df) + 50, 500)
    feat_df = load_from_git_repo(repo_path, max_commits=max_commits)
    feat_df["sha"] = feat_df["sha"].astype(str).str.strip()

    merged = gitbro_df.merge(
        feat_df,
        left_on="hash",
        right_on="sha",
        how="inner",
        suffixes=("_gitbro", ""),
    )

    labels = []
    sources = []
    for _, row in merged.iterrows():
        if row["human_label_norm"]:
            labels.append(row["human_label_norm"])
            sources.append("human_verified")
        elif args.include_unverified and row["gitbro_label_norm"]:
            labels.append(row["gitbro_label_norm"])
            sources.append("gitbro_unverified")
        else:
            labels.append("")
            sources.append("missing")

    merged["label"] = labels
    merged["label_source"] = sources

    if args.exclude_needs_review and "needs_review" in merged.columns:
        merged = merged[merged["needs_review"].astype(str).str.lower() != "true"].copy()

    # Keep only rows that have a label
    final_df = merged[merged["label"].isin(["YES", "NO"])].copy()

    # Drop temporary helper columns
    final_df = final_df.drop(columns=["human_label_norm", "gitbro_label_norm"], errors="ignore")

    # Organize clean column order (metadata + features + label)
    priority_cols = [
        "sha",
        "repo_name",
        "author_name",
        "author_id",
        "date",
        "message_subject",
        "message_body",
        "msg_length",
        "has_body",
        "num_files_changed",
        "lines_added_commit",
        "lines_deleted_commit",
        "is_merge",
        "is_bot",
        "has_code_files",
        "num_code_files",
        "has_test_files",
        "num_test_files",
        "has_doc_files",
        "num_doc_files",
        "has_config_files",
        "num_config_files",
        "has_generated_files",
        "num_generated_files",
        "is_whitespace_or_comment_only",
        "gitbro_label",
        "confidence",
        "needs_review",
        "reason",
        "human_label",
        "label_source",
        "label",
    ]
    ordered_cols = [c for c in priority_cols if c in final_df.columns]
    extra_cols = [c for c in final_df.columns if c not in ordered_cols]
    final_df = final_df[ordered_cols + extra_cols]

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final_df.to_csv(output_path, index=False, encoding="utf-8")

    print("=" * 56)
    print("FINAL DATASET GENERATED")
    print("=" * 56)
    print(f"GitBro rows       : {len(gitbro_df)}")
    print(f"Matched features  : {len(merged)}")
    print(f"Final labeled rows: {len(final_df)}")
    print(f"Label distribution: {final_df['label'].value_counts().to_dict()}")
    print(f"Label sources     : {final_df['label_source'].value_counts().to_dict()}")
    print(f"Output CSV        : {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
