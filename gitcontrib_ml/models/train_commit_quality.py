"""Train binary commit quality classifier (YES = meaningful effort, NO = trivial/noise).

Uses a ColumnTransformer combining TF-IDF on `message_subject` with informative
numeric/boolean commit features, grouped train/test split per repository
(GroupShuffleSplit), class balancing, and saves mispredictions for error analysis.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import GroupShuffleSplit, StratifiedShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

# Features available consistently at BOTH training and API inference time
# (matches the columns stored in `commits` table and sent by `backend/app/commit_quality.py`).
NUMERIC_FEATURE_COLS: List[str] = [
    "msg_length",
    "num_files_changed",
    "lines_added_commit",
    "lines_deleted_commit",
    "is_merge",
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
]

_NOISE_MSG_RE = r"(?i)(^index on |^on .+: cline checkpoint|^cline checkpoint session=|^untracked files on cline checkpoint)"


def _normalize_label(val) -> str | None:
    if pd.isna(val):
        return None
    s = str(val).strip().upper()
    if s in {"YES", "Y", "1", "TRUE"}:
        return "YES"
    if s in {"NO", "N", "0", "FALSE"}:
        return "NO"
    return None


def _to_float_series(series: pd.Series) -> pd.Series:
    """Safely convert booleans, bool strings, and numbers into float 0/1 or numeric values."""
    def _conv(val):
        if pd.isna(val):
            return 0.0
        if isinstance(val, bool):
            return 1.0 if val else 0.0
        if isinstance(val, str):
            s = val.strip().lower()
            if s in {"true", "yes", "y", "1"}:
                return 1.0
            if s in {"false", "no", "n", "0", ""}:
                return 0.0
        try:
            return float(val)
        except Exception:
            return 0.0

    return series.map(_conv).astype(float)


def prepare_commit_quality_features(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Ensure all expected text and numeric feature columns exist and are clean."""
    X = pd.DataFrame(index=df.index)
    X["message_subject"] = df.get("message_subject", pd.Series("", index=df.index)).fillna("").astype(str)

    used_numeric: List[str] = []
    for col in NUMERIC_FEATURE_COLS:
        if col in df.columns:
            X[col] = _to_float_series(df[col])
        else:
            X[col] = 0.0
        used_numeric.append(col)

    return X, used_numeric


def build_commit_quality_pipeline(
    model_name: str = "random_forest",
    numeric_cols: List[str] | None = None,
    random_state: int = 42,
) -> Pipeline:
    """Build sklearn pipeline combining TF-IDF commit subject + numeric features."""
    if numeric_cols is None:
        numeric_cols = NUMERIC_FEATURE_COLS

    if model_name == "random_forest":
        preprocessor = ColumnTransformer(
            transformers=[
                (
                    "tfidf",
                    TfidfVectorizer(
                        max_features=300,
                        ngram_range=(1, 2),
                        lowercase=True,
                        min_df=1,
                    ),
                    "message_subject",
                ),
                ("num", "passthrough", numeric_cols),
            ],
            remainder="drop",
        )
        clf = RandomForestClassifier(
            n_estimators=200,
            class_weight="balanced",
            random_state=random_state,
        )
    elif model_name == "logistic_regression":
        preprocessor = ColumnTransformer(
            transformers=[
                (
                    "tfidf",
                    TfidfVectorizer(
                        max_features=300,
                        ngram_range=(1, 2),
                        lowercase=True,
                        min_df=1,
                    ),
                    "message_subject",
                ),
                ("num", StandardScaler(with_mean=False), numeric_cols),
            ],
            remainder="drop",
        )
        clf = LogisticRegression(
            class_weight="balanced",
            max_iter=500,
            random_state=random_state,
        )
    else:
        raise ValueError(f"Unsupported model_name: {model_name}")

    return Pipeline(
        steps=[
            ("features", preprocessor),
            ("classifier", clf),
        ]
    )


def train_commit_quality_model(
    labeled_df: pd.DataFrame,
    output_dir: Path,
    test_size: float = 0.2,
    random_state: int = 42,
    label_col: str = "label",
    group_col: str = "repo_name",
) -> Dict:
    """Train and evaluate RandomForest vs LogisticRegression for YES/NO commit quality."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    df = labeled_df.copy()
    if label_col not in df.columns:
        raise ValueError(f"Column '{label_col}' not found in dataset.")

    # Filter out IDE checkpoint noise commits (e.g. Cline checkpoints) so TF-IDF doesn't overfit them
    if "message_subject" in df.columns:
        before = len(df)
        mask_noise = df["message_subject"].fillna("").astype(str).str.contains(_NOISE_MSG_RE, regex=True)
        df = df[~mask_noise].copy()
        dropped = before - len(df)
        if dropped > 0:
            print(f"      Filtered out {dropped} IDE checkpoint noise commit(s).")

    df["_label"] = df[label_col].apply(_normalize_label)
    df = df[df["_label"].notna()].reset_index(drop=True)

    if len(df) < 10:
        raise ValueError(f"Too few labeled commits ({len(df)}). Need at least 10 labeled rows.")

    y = df["_label"]
    if y.nunique() < 2:
        raise ValueError(f"Need both YES and NO labels to train; found: {y.value_counts().to_dict()}")

    X, used_numeric = prepare_commit_quality_features(df)

    print("[1/4] Dataset summary")
    print(f"      Total labeled commits : {len(df)}")
    print(f"      Label distribution    : {y.value_counts().to_dict()}")

    unique_groups = df[group_col].nunique() if group_col in df.columns else 0
    if unique_groups >= 2:
        split_strategy = f"GroupShuffleSplit(by={group_col})"
        splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=random_state)
        train_idx, test_idx = next(splitter.split(X, y, groups=df[group_col]))
        # Ensure test set has both classes if possible; warn if not
        print(f"      Split strategy        : {split_strategy} ({unique_groups} repos)")
        print(f"      Train repos           : {sorted(df.iloc[train_idx][group_col].unique().tolist())}")
        print(f"      Test repos            : {sorted(df.iloc[test_idx][group_col].unique().tolist())}")
    else:
        split_strategy = "StratifiedShuffleSplit (single repo fallback)"
        splitter = StratifiedShuffleSplit(n_splits=1, test_size=test_size, random_state=random_state)
        train_idx, test_idx = next(splitter.split(X, y))
        print(f"      WARNING: Only {unique_groups} repo found. Using {split_strategy}.")

    X_train, y_train = X.iloc[train_idx], y.iloc[train_idx]
    X_test, y_test = X.iloc[test_idx], y.iloc[test_idx]

    print(f"      Train rows: {len(X_train)} | Test rows: {len(X_test)}")

    print("\n[2/4] Training and evaluating candidate models...")
    results: Dict[str, Dict] = {}
    fitted_models: Dict[str, Pipeline] = {}

    for name in ["random_forest", "logistic_regression"]:
        pipe = build_commit_quality_pipeline(
            model_name=name,
            numeric_cols=used_numeric,
            random_state=random_state,
        )
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        macro_f1 = float(f1_score(y_test, preds, average="macro", zero_division=0))
        report = classification_report(
            y_test, preds, labels=["NO", "YES"], zero_division=0, output_dict=True
        )
        report_text = classification_report(
            y_test, preds, labels=["NO", "YES"], zero_division=0
        )
        print(f"\n--- {name} (macro F1 = {macro_f1:.4f}) ---")
        print(report_text)

        results[name] = {
            "macro_f1": macro_f1,
            "classification_report": report,
        }
        fitted_models[name] = pipe

    best_name = max(results.keys(), key=lambda k: results[k]["macro_f1"])
    best_model = fitted_models[best_name]
    best_preds = best_model.predict(X_test)
    best_probs = (
        best_model.predict_proba(X_test)[:, list(best_model.classes_).index("YES")]
        if hasattr(best_model, "predict_proba")
        else np.full(len(X_test), np.nan)
    )

    print(f"\n[3/4] Saving error analysis for best model ({best_name})...")
    eval_df = df.iloc[test_idx].copy()
    eval_df["true_label"] = y_test.values
    eval_df["predicted_label"] = best_preds
    eval_df["prob_yes"] = best_probs
    mispred_df = eval_df[eval_df["true_label"] != eval_df["predicted_label"]].copy()
    mispred_path = output_dir / "commit_quality_mispredictions.csv"
    mispred_df.to_csv(mispred_path, index=False, encoding="utf-8")
    print(f"      Mispredictions: {len(mispred_df)} / {len(eval_df)} -> {mispred_path}")

    print("\n[4/4] Refitting best model on full labeled dataset and saving artifacts...")
    best_model.fit(X, y)

    model_path = output_dir / "commit_quality_classifier.joblib"
    metadata_path = output_dir / "commit_quality_model_metadata.json"

    joblib.dump(best_model, model_path)

    metadata = {
        "task": "binary_commit_quality_yes_no",
        "best_model": best_name,
        "split_strategy": split_strategy,
        "n_samples": int(len(df)),
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "label_distribution": {str(k): int(v) for k, v in y.value_counts().to_dict().items()},
        "numeric_features": used_numeric,
        "candidates": results,
        "mispredictions_count": int(len(mispred_df)),
        "mispredictions_csv": str(mispred_path),
    }

    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    print(f"      Model    : {model_path}")
    print(f"      Metadata : {metadata_path}")
    return metadata
