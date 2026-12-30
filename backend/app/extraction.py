"""Extract repository and format results."""

import sys
import tempfile
from pathlib import Path
import logging

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from gitcontrib_ml.extractor import extract_repository
from gitcontrib_ml.features import build_contributor_features, build_commit_features
from gitcontrib_ml.labeling import auto_label_commits
from app.ml_predictor import get_predictor

logger = logging.getLogger(__name__)


def analyze_repo(repo_path: Path, repo_name: str, limit: int = 0) -> dict:
    """Extract, analyze, predict."""
    logger.info(f"Extracting {repo_name}...")
    commits_df, files_df, identity_map = extract_repository(
        repo_path, Path(tempfile.gettempdir()), repo_name, limit=limit
    )

    logger.info("Building features...")
    contrib_features = build_contributor_features(commits_df, files_df)
    commit_features = build_commit_features(commits_df, files_df)

    logger.info("Labeling...")
    auto_label_commits(commits_df)

    logger.info("Predicting...")
    predictor = get_predictor()

    # Cluster
    import numpy as np
    cluster_used_fallback = False
    if predictor.models_loaded and predictor.kmeans is not None:
        try:
            expected_cols = list(getattr(predictor.scaler, "feature_names_in_", []))
            if expected_cols:
                X = contrib_features.reindex(columns=expected_cols, fill_value=0)
            else:
                cols = [c for c in contrib_features.columns if c not in ["repo_name", "author_id"]]
                X = contrib_features[cols]
            X = X.fillna(0).replace([np.inf, -np.inf], 0)
            X_scaled = predictor.scaler.transform(X)
            contrib_features["cluster"] = predictor.kmeans.predict(X_scaled)
        except Exception as cluster_err:
            logger.warning(f"Clustering prediction fallback: {cluster_err}")
            contrib_features["cluster"] = 0
            cluster_used_fallback = True
    else:
        # Heuristic cluster based on contribution
        contrib_features["cluster"] = 0
        cluster_used_fallback = True

    # Commit Type Classification
    type_used_fallback = False
    if predictor.models_loaded and predictor.classifier is not None:
        try:
            commit_features["predicted_type"] = predictor.classifier.predict(
                commit_features[["message_subject"]]
            )
        except Exception as pred_err:
            logger.warning(f"Classifier prediction fallback to conventional commits: {pred_err}")
            commit_features["predicted_type"] = commits_df["commit_type"].fillna("other")
            type_used_fallback = True
    else:
        # Rule-based conventional commit classification fallback
        commit_features["predicted_type"] = commits_df["commit_type"].fillna("other")
        type_used_fallback = True

    result = format_result(commits_df, contrib_features, commit_features, identity_map)
    result["model_fallback"] = {
        "clustering": cluster_used_fallback,
        "commit_type": type_used_fallback,
    }
    return result


def format_result(commits_df, contrib_features, commit_features, identity_map):
    """Format for API response."""
    contributors = []
    for _, row in contrib_features.iterrows():
        cid = row["author_id"]
        contributors.append({
            "author_id": cid,
            "name": identity_map.get(cid, {}).get("canonical_name", cid),
            "email": identity_map.get(cid, {}).get("canonical_email", ""),
            "cluster": int(row.get("cluster", 0)),
            "total_commits": int(row.get("total_commits", 0)),
            "active_days": int(row.get("active_days", 0)),
            "lines_added": int(row.get("lines_added", 0)),
            "lines_deleted": int(row.get("lines_deleted", 0)),
        })

    # Map SHA -> real git date (prefer author_date, fallback to commit_date)
    date_map = {}
    if "sha" in commits_df.columns:
        for _, c_row in commits_df.iterrows():
            raw_sha = str(c_row.get("sha", ""))
            raw_date = c_row.get("author_date") or c_row.get("commit_date") or ""
            if raw_sha and raw_date:
                date_str = str(raw_date)
                date_map[raw_sha] = date_str
                date_map[raw_sha[:8]] = date_str

    commits = []
    for _, row in commit_features.iterrows():
        author_id = row.get("author_id", "")
        author_name = identity_map.get(author_id, {}).get("canonical_name", author_id)
        full_sha = str(row["sha"])
        commit_date_str = date_map.get(full_sha) or date_map.get(full_sha[:8]) or None

        commits.append({
            "sha": full_sha[:8],
            "message": row.get("message_subject", ""),
            "author": author_name,
            "type": row.get("predicted_type", "unknown"),
            "lines_added": int(row.get("lines_added_commit", 0)),
            "lines_deleted": int(row.get("lines_deleted_commit", 0)),
            "files_changed": int(row.get("num_files_changed", 0)),
            "has_code_files": int(bool(row.get("has_code_files", False))),
            "num_code_files": int(row.get("num_code_files", 0)),
            "has_test_files": int(bool(row.get("has_test_files", False))),
            "num_test_files": int(row.get("num_test_files", 0)),
            "has_doc_files": int(bool(row.get("has_doc_files", False))),
            "num_doc_files": int(row.get("num_doc_files", 0)),
            "has_config_files": int(bool(row.get("has_config_files", False))),
            "num_config_files": int(row.get("num_config_files", 0)),
            "has_generated_files": int(bool(row.get("has_generated_files", False))),
            "num_generated_files": int(row.get("num_generated_files", 0)),
            "is_whitespace_or_comment_only": int(bool(row.get("is_whitespace_or_comment_only", False))),
            "commit_date": commit_date_str,
        })

    return {
        "repo_name": commits_df["repo_name"].iloc[0] if len(commits_df) > 0 else "?",
        "n_commits": len(commits_df),
        "n_contributors": len(contributors),
        "contributors": contributors,
        "commits": commits,
        "cluster_dist": contrib_features["cluster"].value_counts().to_dict(),
        "type_dist": commit_features["predicted_type"].value_counts().to_dict(),
    }
