"""Check inter-annotator agreement (Cohen's kappa) between two labeled commit CSVs.

Usage:
  python scripts/check_label_agreement.py \
    --annotator-a data/labeling/labels_a.csv \
    --annotator-b data/labeling/labels_b.csv \
    --out-disagreements data/labeling/disagreements.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import cohen_kappa_score, confusion_matrix


def _normalize_label(val) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip().upper()
    if s in {"YES", "Y", "1", "TRUE"}:
        return "YES"
    if s in {"NO", "N", "0", "FALSE"}:
        return "NO"
    return ""


def interpret_kappa(kappa: float) -> str:
    if kappa < 0:
        return "Kurang dari kebetulan (aturan label perlu diperbaiki)"
    if kappa < 0.20:
        return "Slight (sangat rendah)"
    if kappa < 0.40:
        return "Fair (cukup rendah - perjelas aturan label)"
    if kappa < 0.60:
        return "Moderate (sedang - diskusikan commit yang beda)"
    if kappa < 0.80:
        return "Substantial (bagus - siap lanjut melabeli)"
    return "Almost perfect (sangat konsisten)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute Cohen's kappa for YES/NO commit labels.")
    parser.add_argument("--annotator-a", type=str, required=True, help="CSV labeled by annotator A.")
    parser.add_argument("--annotator-b", type=str, required=True, help="CSV labeled by annotator B.")
    parser.add_argument(
        "--out-disagreements",
        type=str,
        default="data/labeling/disagreements.csv",
        help="Where to write commits where annotators disagree.",
    )
    args = parser.parse_args()

    df_a = pd.read_csv(args.annotator_a)
    df_b = pd.read_csv(args.annotator_b)

    for name, df in [("A", df_a), ("B", df_b)]:
        if "sha" not in df.columns or "label" not in df.columns:
            print(f"ERROR: Annotator {name} CSV must contain 'sha' and 'label' columns.")
            return 1

    df_a = df_a.copy()
    df_b = df_b.copy()
    df_a["label_norm"] = df_a["label"].apply(_normalize_label)
    df_b["label_norm"] = df_b["label"].apply(_normalize_label)

    key_cols = ["repo_name", "sha"] if "repo_name" in df_a.columns and "repo_name" in df_b.columns else ["sha"]
    merged = df_a.merge(
        df_b[key_cols + ["label_norm"] + (["notes"] if "notes" in df_b.columns else [])],
        on=key_cols,
        suffixes=("_a", "_b"),
    )

    both = merged[(merged["label_norm_a"] != "") & (merged["label_norm_b"] != "")].copy()
    if len(both) == 0:
        print("ERROR: No overlapping labeled commits found (ensure 'label' uses YES or NO).")
        return 1

    y_a = both["label_norm_a"]
    y_b = both["label_norm_b"]

    agreement = (y_a == y_b).mean()
    kappa = cohen_kappa_score(y_a, y_b, labels=["NO", "YES"])
    cm = confusion_matrix(y_a, y_b, labels=["NO", "YES"])

    print("=" * 60)
    print("INTER-ANNOTATOR AGREEMENT (COHEN'S KAPPA)")
    print("=" * 60)
    print(f"Overlapping labeled commits : {len(both)}")
    print(f"Raw agreement               : {agreement * 100:.1f}%")
    print(f"Cohen's kappa               : {kappa:.4f}")
    print(f"Interpretation              : {interpret_kappa(kappa)}")
    print("\nConfusion Matrix (rows=A, cols=B; order=[NO, YES]):")
    print(cm)

    disagreements = both[both["label_norm_a"] != both["label_norm_b"]].copy()
    out_path = Path(args.out_disagreements)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    disagreements.to_csv(out_path, index=False, encoding="utf-8")

    print(f"\nDisagreements: {len(disagreements)} commit(s) saved to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
