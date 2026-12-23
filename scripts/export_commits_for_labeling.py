"""Export commits from local git repos, parquet, or SQLite into a labeling CSV.

Supports:
  --repo <path> [<path> ...]   Read directly from one or more local git repositories
                               (computes exact file categories, generated-file flags,
                               and whitespace/comment-only diff flag).
  --sqlite <path>              Read from GitContrib SQLite database (e.g. gitcontrib.db).
  --commits <path> --files <path>  Read from extracted parquet files.

The output CSV includes all informative features plus empty `label` (YES/NO) and
`notes` columns for manual annotation.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import List

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gitcontrib_ml.extractor.classify import classify_file, is_bot_author
from gitcontrib_ml.features.build_features import build_commit_features

COMMENT_LINE_RE = re.compile(
    r"^\s*(#|//|/\*|\*|\*/|<!--|-->|--|;|\'|\"\"\")"
)


def _is_whitespace_or_comment_only_diff(repo_path: Path, sha: str, is_merge: bool) -> bool:
    """Return True if all added/deleted lines in a non-merge commit are blank or comments."""
    if is_merge:
        return False
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_path), "show", "--format=", "-U0", "-w", "--no-color", sha],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except Exception:
        return False

    if proc.returncode != 0:
        return False

    diff_lines = [
        line[1:]
        for line in proc.stdout.splitlines()
        if (line.startswith("+") and not line.startswith("+++"))
        or (line.startswith("-") and not line.startswith("---"))
    ]
    if not diff_lines:
        # `-w` suppressed all changes -> whitespace-only change
        return True

    non_comment = [
        line for line in diff_lines if line.strip() and not COMMENT_LINE_RE.match(line)
    ]
    return len(non_comment) == 0


def load_from_git_repo(repo_path: Path, max_commits: int = 300) -> pd.DataFrame:
    """Extract commits and commit-level features directly from a local git repository."""
    repo_path = repo_path.resolve()
    repo_name = repo_path.name
    sep = "\x1f"
    rec_sep = "\x1e"

    fmt = f"{rec_sep}%H{sep}%an{sep}%ae{sep}%aI{sep}%P{sep}%s{sep}%b{sep}"
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo_path),
            "log",
            "--all",
            f"-n{max_commits}",
            f"--pretty=format:{fmt}",
            "--numstat",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git log failed for {repo_path}: {proc.stderr.strip()}")

    commits_rows = []
    files_rows = []

    for chunk in proc.stdout.split(rec_sep):
        chunk = chunk.strip("\r\n")
        if not chunk:
            continue
        parts = chunk.split(sep)
        if len(parts) < 8:
            continue
        sha, author_name, author_email, author_date, parents, subject, body = parts[:7]
        stat_block = parts[7]
        is_merge = len(parents.strip().split()) > 1
        is_bot = is_bot_author(author_name, author_email)

        for stat in stat_block.splitlines():
            stat = stat.strip()
            if not stat:
                continue
            stat_parts = stat.split("\t")
            if len(stat_parts) < 3:
                continue
            added_s, deleted_s, fpath = stat_parts[0], stat_parts[1], stat_parts[2]
            added = int(added_s) if added_s.isdigit() else 0
            deleted = int(deleted_s) if deleted_s.isdigit() else 0
            files_rows.append(
                {
                    "sha": sha,
                    "repo_name": repo_name,
                    "author_id": author_email,
                    "file_path": fpath,
                    "file_category": classify_file(fpath),
                    "lines_added": added,
                    "lines_deleted": deleted,
                }
            )

        ws_or_comment = _is_whitespace_or_comment_only_diff(repo_path, sha, is_merge)
        commits_rows.append(
            {
                "sha": sha,
                "repo_name": repo_name,
                "author_id": author_email,
                "author_name": author_name,
                "author_date": author_date,
                "message_subject": subject,
                "message_body": body,
                "is_merge": is_merge,
                "is_bot": is_bot,
                "is_whitespace_or_comment_only": ws_or_comment,
            }
        )

    commits_df = pd.DataFrame(commits_rows)
    files_df = pd.DataFrame(files_rows)
    if commits_df.empty:
        return commits_df
    return build_commit_features(commits_df, files_df)


def load_from_sqlite(sqlite_path: Path) -> pd.DataFrame:
    """Load commits from GitContrib SQLite database."""
    conn = sqlite3.connect(str(sqlite_path))
    query = """
        SELECT
            c.sha AS sha,
            COALESCE(r.repo_name, 'unknown_repo') AS repo_name,
            COALESCE(c.author_id, '') AS author_id,
            COALESCE(c.author_name, '') AS author_name,
            COALESCE(c.message_subject, '') AS message_subject,
            '' AS message_body,
            LENGTH(COALESCE(c.message_subject, '')) AS msg_length,
            0 AS has_body,
            COALESCE(c.files_changed, 0) AS num_files_changed,
            COALESCE(c.lines_added, 0) AS lines_added_commit,
            COALESCE(c.lines_deleted, 0) AS lines_deleted_commit,
            CASE WHEN LOWER(COALESCE(c.message_subject, '')) LIKE 'merge %' THEN 1 ELSE 0 END AS is_merge,
            0 AS is_bot,
            0 AS has_code_files, 0 AS num_code_files,
            0 AS has_test_files, 0 AS num_test_files,
            0 AS has_doc_files, 0 AS num_doc_files,
            0 AS has_config_files, 0 AS num_config_files,
            0 AS has_generated_files, 0 AS num_generated_files,
            0 AS is_whitespace_or_comment_only
        FROM commits c
        LEFT JOIN analysis_results r ON c.result_id = r.result_id
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    for col in [
        "has_body",
        "is_merge",
        "is_bot",
        "has_code_files",
        "has_test_files",
        "has_doc_files",
        "has_config_files",
        "has_generated_files",
        "is_whitespace_or_comment_only",
    ]:
        df[col] = df[col].astype(bool)
    return df


def sample_with_hard_cases(df: pd.DataFrame, sample_size: int, seed: int = 42) -> pd.DataFrame:
    """Sample commits while ensuring small and large (edge-case) commits are included."""
    if sample_size <= 0 or len(df) <= sample_size:
        return df.copy().reset_index(drop=True)

    df = df.copy()
    df["_total_lines"] = df["lines_added_commit"].fillna(0) + df["lines_deleted_commit"].fillna(0)

    # Split into small (<=10 lines), medium (11-200), large (>200)
    small = df[df["_total_lines"] <= 10]
    medium = df[(df["_total_lines"] > 10) & (df["_total_lines"] <= 200)]
    large = df[df["_total_lines"] > 200]

    target_small = int(sample_size * 0.35)
    target_large = int(sample_size * 0.25)
    target_medium = sample_size - target_small - target_large

    picked = []
    for bucket, target in [(small, target_small), (medium, target_medium), (large, target_large)]:
        n = min(len(bucket), target)
        if n > 0:
            picked.append(bucket.sample(n=n, random_state=seed))

    sampled = pd.concat(picked, ignore_index=True) if picked else pd.DataFrame()
    if len(sampled) < sample_size:
        remaining = df[~df["sha"].isin(sampled["sha"])]
        need = min(len(remaining), sample_size - len(sampled))
        if need > 0:
            sampled = pd.concat(
                [sampled, remaining.sample(n=need, random_state=seed)], ignore_index=True
            )

    return sampled.drop(columns=["_total_lines"], errors="ignore").reset_index(drop=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export commits for manual YES/NO labeling.")
    parser.add_argument("--repo", nargs="+", type=str, help="One or more local git repo paths.")
    parser.add_argument("--sqlite", type=str, help="Path to gitcontrib.db SQLite file.")
    parser.add_argument("--commits", type=str, help="Path to commits parquet file.")
    parser.add_argument("--files", type=str, help="Path to files parquet file.")
    parser.add_argument("--max-per-repo", type=int, default=300, help="Max commits per git repo.")
    parser.add_argument(
        "--sample-size",
        type=int,
        default=0,
        help="Optional total sample size (0 = export all). Includes small & large edge cases.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/labeling/commits_to_label.csv",
        help="Output CSV path.",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    frames: List[pd.DataFrame] = []

    if args.repo:
        for repo in args.repo:
            print(f"Reading git repo: {repo}")
            frames.append(load_from_git_repo(Path(repo), max_commits=args.max_per_repo))

    if args.sqlite:
        print(f"Reading SQLite DB: {args.sqlite}")
        frames.append(load_from_sqlite(Path(args.sqlite)))

    if args.commits and args.files:
        print(f"Reading parquet: {args.commits} + {args.files}")
        commits_df = pd.read_parquet(args.commits)
        files_df = pd.read_parquet(args.files)
        frames.append(build_commit_features(commits_df, files_df))

    if not frames:
        parser.error("Provide at least one source: --repo, --sqlite, or --commits + --files.")

    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates(subset=["repo_name", "sha"]).reset_index(drop=True)

    if args.sample_size > 0:
        df = sample_with_hard_cases(df, args.sample_size, seed=args.seed)

    # Add blank human-labeling columns
    df["label"] = ""
    df["notes"] = ""

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8")

    print(f"\nExported {len(df)} commits from {df['repo_name'].nunique()} repo(s) -> {output_path}")
    print("Repos:", df["repo_name"].value_counts().to_dict())
    print("Fill the 'label' column with YES or NO (and optional 'notes').")
    return 0


if __name__ == "__main__":
    sys.exit(main())
