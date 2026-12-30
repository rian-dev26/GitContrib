"""Helper to score commits with the trained YES/NO commit quality classifier."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

import joblib
import pandas as pd

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_MODEL_PATH = _PROJECT_ROOT / "models" / "artifacts" / "commit_quality_classifier.joblib"
_DEFAULT_META_PATH = _PROJECT_ROOT / "models" / "artifacts" / "commit_quality_model_metadata.json"

_CACHE: Dict[str, object] = {
    "loaded": False,
    "mtime": None,
    "model": None,
    "metadata": None,
}

NUMERIC_COLS = [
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


def _load_model():
    """Lazily load (and auto-reload on file change) the commit quality classifier."""
    if not _DEFAULT_MODEL_PATH.exists():
        return None, None

    mtime = _DEFAULT_MODEL_PATH.stat().st_mtime
    if _CACHE["loaded"] and _CACHE["mtime"] == mtime:
        return _CACHE["model"], _CACHE["metadata"]

    try:
        model = joblib.load(_DEFAULT_MODEL_PATH)
        metadata: Dict = {}
        if _DEFAULT_META_PATH.exists():
            with open(_DEFAULT_META_PATH, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        _CACHE["loaded"] = True
        _CACHE["mtime"] = mtime
        _CACHE["model"] = model
        _CACHE["metadata"] = metadata
        logger.info("Loaded commit quality model from %s", _DEFAULT_MODEL_PATH)
        return model, metadata
    except Exception as exc:
        logger.warning("Failed to load commit quality model: %s", exc)
        return None, None


def _friendly_algorithm_name(raw_name: Optional[str]) -> str:
    if raw_name == "random_forest":
        return "Random Forest"
    if raw_name == "logistic_regression":
        return "Logistic Regression"
    return raw_name or "Machine Learning Classifier"


def attach_quality_predictions(commit_dicts: List[Dict]) -> List[Dict]:
    """Enrich serialized commit dicts with real `quality_label` and `confidence`."""
    if not commit_dicts:
        return commit_dicts

    model, metadata = _load_model()
    if model is None:
        return commit_dicts

    rows = []
    for cm in commit_dicts:
        msg = str(cm.get("message") or "")
        msg_lower = msg.lower()
        is_merge = msg_lower.startswith("merge ") or "merge pull request" in msg_lower or "merge branch" in msg_lower
        added = float(cm.get("lines_added") or 0)
        deleted = float(cm.get("lines_deleted") or 0)
        files_changed = float(cm.get("files_changed") or 0)

        row = {
            "message_subject": msg,
            "msg_length": float(len(msg)),
            "num_files_changed": files_changed,
            "lines_added_commit": added,
            "lines_deleted_commit": deleted,
            "is_merge": 1.0 if is_merge else 0.0,
            "has_code_files": float(bool(cm.get("has_code_files") or 0)),
            "num_code_files": float(cm.get("num_code_files") or 0),
            "has_test_files": float(bool(cm.get("has_test_files") or 0)),
            "num_test_files": float(cm.get("num_test_files") or 0),
            "has_doc_files": float(bool(cm.get("has_doc_files") or 0)),
            "num_doc_files": float(cm.get("num_doc_files") or 0),
            "has_config_files": float(bool(cm.get("has_config_files") or 0)),
            "num_config_files": float(cm.get("num_config_files") or 0),
            "has_generated_files": float(bool(cm.get("has_generated_files") or 0)),
            "num_generated_files": float(cm.get("num_generated_files") or 0),
            "is_whitespace_or_comment_only": float(bool(cm.get("is_whitespace_or_comment_only") or 0)),
        }
        expected_numeric = (metadata or {}).get("numeric_features") or NUMERIC_COLS
        filtered_row = {"message_subject": msg}
        for col in expected_numeric:
            filtered_row[col] = row.get(col, 0.0)
        rows.append(filtered_row)

    X = pd.DataFrame(rows)
    try:
        preds = model.predict(X)
        probs = model.predict_proba(X) if hasattr(model, "predict_proba") else None
        classes = list(model.classes_) if hasattr(model, "classes_") else []
        best_algo = _friendly_algorithm_name((metadata or {}).get("best_model"))
        model_version = f"commit-quality-{(metadata or {}).get('best_model', 'ml')}"

        for idx, cm in enumerate(commit_dicts):
            label = str(preds[idx])
            cm["quality_label"] = label
            if probs is not None and label in classes:
                cls_idx = classes.index(label)
                cm["confidence"] = round(float(probs[idx][cls_idx]), 4)
            cm["model_algorithm"] = best_algo
            cm["model_version"] = model_version
    except Exception as exc:
        logger.warning("Commit quality prediction failed: %s", exc)

    return commit_dicts
