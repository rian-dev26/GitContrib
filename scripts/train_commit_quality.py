"""CLI wrapper to train the binary YES/NO commit quality classifier.

Usage:
  python scripts/train_commit_quality.py \
    --data data/labeling/commits_labeled.csv \
    --models-dir models/artifacts
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gitcontrib_ml.models.train_commit_quality import train_commit_quality_model


def main() -> int:
    parser = argparse.ArgumentParser(description="Train YES/NO commit quality classifier.")
    parser.add_argument(
        "--data",
        type=str,
        default="data/labeling/commits_final_from_gitbro.csv",
        help="Path to labeled commits CSV (default: data/labeling/commits_final_from_gitbro.csv).",
    )
    parser.add_argument(
        "--models-dir",
        type=str,
        default="models/artifacts",
        help="Output directory for model artifacts and error analysis CSV.",
    )
    parser.add_argument("--test-size", type=float, default=0.2, help="Test split fraction.")
    parser.add_argument("--label-col", type=str, default="label", help="Label column name.")
    parser.add_argument("--group-col", type=str, default="repo_name", help="Repo group column.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    data_path = Path(args.data)
    if not data_path.exists():
        print(f"ERROR: Labeled CSV not found: {data_path}")
        return 1

    df = pd.read_csv(data_path)
    train_commit_quality_model(
        df,
        output_dir=Path(args.models_dir),
        test_size=args.test_size,
        random_state=args.seed,
        label_col=args.label_col,
        group_col=args.group_col,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
