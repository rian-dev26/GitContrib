r"""GitBro: Local rule-based commit classifier (YES / NO) driven by actual git diffs.

Implements the GitBro specification as a standalone Python program (runs 100% locally,
zero LLM/API tokens required). Produces *suggested* labels in `gitbro/labels.csv` for
human review — `human_label` is always left empty.

Usage:
  .\.venv\Scripts\python.exe scripts\gitbro_label.py
  .\.venv\Scripts\python.exe scripts\gitbro_label.py --repo . --output gitbro/labels.csv
  .\.venv\Scripts\python.exe scripts\gitbro_label.py --force
"""

from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gitcontrib_ml.extractor.classify import classify_file, is_generated_file

CSV_COLUMNS = [
    "hash",
    "author",
    "date",
    "message",
    "gitbro_label",
    "category",
    "confidence",
    "reason",
    "needs_review",
    "human_label",
]

# Category keywords aligned with the 50 useful-commit categories in `ide_commit_berguna`
# plus common NO categories for clearer human review.
YES_CATEGORY_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("Autentikasi", re.compile(r"\b(auth|login|logout|oauth|jwt|refresh token|session|password|2fa|reset)\b", re.I)),
    ("Otorisasi", re.compile(r"\b(rbac|role|permission|izin|akses|middleware|api key|protectedroute)\b", re.I)),
    ("Keamanan", re.compile(r"\b(xss|csrf|sql injection|cors|security|secret|sanitize|hash|bcrypt|traversal|header)\b", re.I)),
    ("Privasi data", re.compile(r"\b(privacy|privasi|anonym|redact|mask|encrypt|enkripsi|gdpr)\b", re.I)),
    ("Validasi input", re.compile(r"\b(validat|validasi|schema|pydantic|regex|format url|duplicate)\b", re.I)),
    ("Penanganan error", re.compile(r"\b(error boundary|timeout|retry|fallback|404|exception|try:|catch|rollback)\b", re.I)),
    ("Skema database", re.compile(r"\b(migration|migrasi|schema|foreign key|constraint|index|create table|alter table|models\.py|database\.py)\b", re.I)),
    ("Query dan akses data", re.compile(r"\b(query|sql|join|aggregat|transaction|connection pool|mysql|postgres|sqlite|sync_to_)\b", re.I)),
    ("Ekstraksi data Git", re.compile(r"\b(git_reader|extraction|extract|numstat|diff|git log|identity|merge\.py|classify\.py)\b", re.I)),
    ("Pembersihan data", re.compile(r"\b(clean|dedup|bot|generated|outlier|encoding|normaliz)\b", re.I)),
    ("Feature engineering", re.compile(r"\b(build_features|feature|tfidf|vectorizer|scaler|scaling|whitespace)\b", re.I)),
    ("Dataset dan label", re.compile(r"\b(label|labeling|dataset|kappa|agreement|disagreement|gitbro|split)\b", re.I)),
    ("Pemodelan ML", re.compile(r"\b(train_|randomforest|logisticregression|kmeans|classifier|class_weight|hyperparam|pipeline)\b", re.I)),
    ("Evaluasi model", re.compile(r"\b(f1|precision|recall|confusion|silhouette|evaluat|misprediction|overfit)\b", re.I)),
    ("Integrasi model", re.compile(r"\b(predict|commit_quality|joblib|artifact|inference|model_version)\b", re.I)),
    ("API", re.compile(r"\b(endpoint|routes|router|fastapi|api|status code|rate limit|pagination|response)\b", re.I)),
    ("Laporan dan ekspor", re.compile(r"\b(export|csv|pdf|excel|report|laporan|generate_pdf)\b", re.I)),
    ("Visualisasi", re.compile(r"\b(chart|heatmap|graph|grafik|donut|tooltip|legend|recharts)\b", re.I)),
    ("Komponen antarmuka", re.compile(r"\b(component|modal|sidebar|header|table|card|button|dropdown|toast|breadcrumb)\b", re.I)),
    ("Pengalaman pengguna", re.compile(r"\b(loading|empty state|confirm|progress|shortcut|ux|tooltip|dark mode|theme)\b", re.I)),
    ("Unit test", re.compile(r"\b(unit test|test_|pytest|spec\.|mock|assert)\b", re.I)),
    ("Pengujian lanjutan", re.compile(r"\b(e2e|integration test|test_e2e|test_backend|coverage|load test)\b", re.I)),
    ("CI/CD", re.compile(r"\b(ci/cd|github actions|workflow|pipeline|deploy|staging|release)\b", re.I)),
    ("Container", re.compile(r"\b(dockerfile|docker-compose|container|image|volume|non-root)\b", re.I)),
    ("Perbaikan bug", re.compile(r"\b(fix|bug|crash|regresi|race condition|off-by-one|infinite loop|proxy)\b", re.I)),
    ("Refactoring", re.compile(r"\b(refactor|cleanup|dedup|extract method|modular)\b", re.I)),
    ("Arsitektur", re.compile(r"\b(architecture|arsitektur|structure|adapter|module|monorepo|vite \+ react)\b", re.I)),
    ("Dokumentasi teknis", re.compile(r"\b(docs|readme|documentation|architecture\.md|run_locally|guide|docstring)\b", re.I)),
    ("Dokumen pengguna dan proyek", re.compile(r"\b(backlog|use case|uml|erd|sprint|notulen|retrospektif|konteks)\b", re.I)),
    ("Konfigurasi", re.compile(r"\b(config|\.env|settings|tailwind|postcss|tsconfig|vite\.config|gitignore)\b", re.I)),
    ("Dependensi", re.compile(r"\b(requirements|package\.json|dependency|dependensi|upgrade|bump|library)\b", re.I)),
    ("Fitur pengguna", re.compile(r"\b(feat|feature|dashboard|search|filter|sort|upload|download|notif|page)\b", re.I)),
]


def detect_commit_category(message: str, file_stats: List[Dict], label: str) -> str:
    """Map a commit to a concise category aligned with the 50 useful-commit categories."""
    if label == "NO":
        msg_l = message.lower()
        if not file_stats:
            return "Commit kosong"
        if "merge " in msg_l or "cline checkpoint" in msg_l:
            return "Merge kosong / Checkpoint"
        if all(f.get("is_generated") for f in file_stats):
            return "File hasil generate"
        if all(f.get("is_rename_only") for f in file_stats):
            return "Rename tanpa ubah isi"
        if all(f.get("category") == "doc" for f in file_stats):
            return "Dokumentasi ringan / Typo"
        if all(f.get("is_binary") for f in file_stats):
            return "File biner / Dump lokal"
        return "Perubahan minor / Format"

    file_names = " ".join(f.get("path", "") for f in file_stats[:20])
    haystack = f"{message} {file_names}"
    for cat_name, pattern in YES_CATEGORY_PATTERNS:
        if pattern.search(haystack):
            return cat_name
    return "Fitur pengguna / Lainnya"

MAX_DIFF_BYTES = 400_000

COMMENT_RE = re.compile(r"^\s*(#|//|/\*|\*|\*/|<!--|-->|--|;)")
SECRET_RE = re.compile(
    r"(api[_-]?key|token|secret|password|passwd|bearer\s+[A-Za-z0-9._-]+|ghp_[A-Za-z0-9]+|sk-[A-Za-z0-9]+)",
    re.IGNORECASE,
)

# Patterns indicating meaningful logic/behavior/validation/schema/pipeline changes
LOGIC_CHANGE_RE = re.compile(
    r"\b(def |class |function |async |await |return |if\s*\(|if\s+.+:|elif |else:|try:|except |"
    r"catch\s*\(|throw |raise |SELECT |INSERT |UPDATE |DELETE |CREATE TABLE|ALTER TABLE|"
    r"app\.(get|post|put|delete|patch)|router\.|@app\.|@router\.|export (default )?(function|const|class)|"
    r"import |from .+ import|useState|useEffect|fetch\(|axios\.|validate|schema|pipeline|fit\(|predict\(|"
    r"assert |expect\(|test_|describe\(|it\()",
)

# Light typo / formatting hint in message (never used alone without checking diff!)
TRIVIAL_MSG_RE = re.compile(r"\b(typo|format|formatting|lint|prettier|black|whitespace|indent|comment)\b", re.I)


def _run_git(repo_path: Path, args: List[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo_path)] + args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _sanitize_reason(text: str) -> str:
    """Keep reason to one clean sentence and never leak potential secrets."""
    cleaned = " ".join(text.split())
    if SECRET_RE.search(cleaned):
        cleaned = SECRET_RE.sub("[REDACTED]", cleaned)
    return cleaned


def _list_all_commits(repo_path: Path) -> List[Dict[str, str]]:
    """Return all commits using `git log --all --reverse`."""
    sep = "\x1f"
    rec_sep = "\x1e"
    fmt = f"%H{sep}%an{sep}%aI{sep}%P{sep}%s{rec_sep}"
    proc = _run_git(repo_path, ["log", "--all", "--reverse", f"--pretty=format:{fmt}"])
    if proc.returncode != 0:
        raise RuntimeError(f"git log failed: {proc.stderr.strip()}")

    commits: List[Dict[str, str]] = []
    for chunk in proc.stdout.split(rec_sep):
        chunk = chunk.strip("\r\n")
        if not chunk:
            continue
        parts = chunk.split(sep)
        if len(parts) < 5:
            continue
        sha, author, date, parents, message = parts[:5]
        commits.append(
            {
                "hash": sha.strip(),
                "author": author.strip(),
                "date": date.strip(),
                "parents": parents.strip(),
                "message": message.strip(),
            }
        )
    return commits


def _parse_numstat(repo_path: Path, sha: str, is_merge: bool) -> Tuple[List[Dict], bool]:
    """Parse per-file stats from `git show --numstat`. Returns (file_stats, has_binary)."""
    args = ["show", "--format=", "--numstat", "-M"]
    if is_merge:
        args.append("--cc")
    args.append(sha)

    proc = _run_git(repo_path, args)
    if proc.returncode != 0:
        return [], False

    stats: List[Dict] = []
    has_binary = False
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added_s, deleted_s = parts[0], parts[1]
        # Handle renames like "a/{old => new}.py"
        path = parts[-1]
        is_rename_only = False
        if added_s == "-" or deleted_s == "-":
            has_binary = True
            added, deleted = 0, 0
        else:
            added = int(added_s) if added_s.isdigit() else 0
            deleted = int(deleted_s) if deleted_s.isdigit() else 0
            if added == 0 and deleted == 0 and ("=>" in path or len(parts) > 3):
                is_rename_only = True

        stats.append(
            {
                "path": path,
                "category": classify_file(path),
                "is_generated": is_generated_file(path),
                "added": added,
                "deleted": deleted,
                "is_binary": added_s == "-" or deleted_s == "-",
                "is_rename_only": is_rename_only,
            }
        )
    return stats, has_binary


def _get_diff_lines(repo_path: Path, sha: str, is_merge: bool) -> Tuple[List[str], List[str], bool, bool]:
    """Return (raw_changed_lines, non_ws_changed_lines, too_large, failed)."""
    args = ["show", "--format=", "-U0", "--no-color"]
    if is_merge:
        args.append("--cc")
    args.append(sha)

    try:
        proc = _run_git(repo_path, args, timeout=30)
    except Exception:
        return [], [], False, True

    if proc.returncode != 0:
        return [], [], False, True

    if len(proc.stdout.encode("utf-8", errors="replace")) > MAX_DIFF_BYTES:
        return [], [], True, False

    raw_changed = [
        line[1:]
        for line in proc.stdout.splitlines()
        if (line.startswith("+") and not line.startswith("+++"))
        or (line.startswith("-") and not line.startswith("---"))
    ]

    # Also check whitespace-ignored diff (`-w`)
    args_w = ["show", "--format=", "-U0", "-w", "--no-color"]
    if is_merge:
        args_w.append("--cc")
    args_w.append(sha)
    try:
        proc_w = _run_git(repo_path, args_w, timeout=30)
        non_ws_changed = [
            line[1:]
            for line in proc_w.stdout.splitlines()
            if (line.startswith("+") and not line.startswith("+++"))
            or (line.startswith("-") and not line.startswith("---"))
        ] if proc_w.returncode == 0 else raw_changed
    except Exception:
        non_ws_changed = raw_changed

    return raw_changed, non_ws_changed, False, False


def _short_file_list(files: List[Dict], limit: int = 3) -> str:
    names = [Path(f["path"].replace("=>", "->")).name for f in files[:limit]]
    suffix = f" (+{len(files) - limit} file lainnya)" if len(files) > limit else ""
    return ", ".join(names) + suffix


def classify_commit(repo_path: Path, commit: Dict[str, str]) -> Dict[str, str]:
    """Classify a single commit using diff content, file categories, and GitBro rules."""
    sha = commit["hash"]
    message = commit["message"]
    parents = commit["parents"].split() if commit["parents"] else []
    is_merge = len(parents) > 1

    file_stats, has_binary = _parse_numstat(repo_path, sha, is_merge)
    result = _classify_commit_inner(repo_path, commit, file_stats, has_binary, is_merge)
    result["category"] = detect_commit_category(message, file_stats, result.get("gitbro_label", ""))
    return result


def _classify_commit_inner(
    repo_path: Path,
    commit: Dict[str, str],
    file_stats: List[Dict],
    has_binary: bool,
    is_merge: bool,
) -> Dict[str, str]:
    sha = commit["hash"]
    message = commit["message"]
    msg_lower = message.lower()
    is_revert = msg_lower.startswith("revert ") or msg_lower.startswith("revert:")
    raw_changed, non_ws_changed, too_large, diff_failed = _get_diff_lines(repo_path, sha, is_merge)

    # Empty commit (no files changed and no diff)
    if not file_stats and not is_merge:
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high",
            "reason": "Commit kosong tanpa perubahan file atau diff.",
            "needs_review": "false",
            "human_label": "",
        }

    # Merge commit: NO unless conflict resolution actually changed logic
    if is_merge:
        if diff_failed or too_large:
            return {
                **{k: commit[k] for k in ("hash", "author", "date", "message")},
                "gitbro_label": "NO",
                "confidence": "low",
                "reason": "Merge commit dengan diff besar/tidak terbaca; perlu cek apakah ada penyelesaian konflik logika.",
                "needs_review": "true",
                "human_label": "",
            }
        has_conflict_logic = any(LOGIC_CHANGE_RE.search(line) for line in non_ws_changed)
        if has_conflict_logic and len(non_ws_changed) >= 3:
            return {
                **{k: commit[k] for k in ("hash", "author", "date", "message")},
                "gitbro_label": "YES",
                "confidence": "low",
                "reason": f"Merge commit memuat perubahan logika saat penyelesaian konflik ({len(non_ws_changed)} baris).",
                "needs_review": "true",
                "human_label": "",
            }
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high",
            "reason": "Merge commit tanpa penyelesaian konflik yang mengubah logika.",
            "needs_review": "false",
            "human_label": "",
        }

    # Separate generated vs human-authored files
    human_files = [f for f in file_stats if not f["is_generated"]]
    gen_files = [f for f in file_stats if f["is_generated"]]

    # Only generated / lockfiles
    if file_stats and not human_files:
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high",
            "reason": f"Hanya mengubah file hasil generate/lockfile ({_short_file_list(gen_files)}).",
            "needs_review": "false",
            "human_label": "",
        }

    # Only rename without content change
    if human_files and all(f["is_rename_only"] for f in human_files):
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high",
            "reason": f"Hanya memindahkan/rename file tanpa perubahan isi ({_short_file_list(human_files)}).",
            "needs_review": "false",
            "human_label": "",
        }

    # Unreadable / binary-only / huge diff
    human_text_files = [f for f in human_files if not f["is_binary"]]
    if diff_failed or (has_binary and not human_text_files):
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "low",
            "reason": f"Diff biner atau tidak terbaca pada {_short_file_list(human_files)}; perlu ditinjau manual.",
            "needs_review": "true",
            "human_label": "",
        }

    if too_large:
        # Still check categories of human files instead of blindly guessing from size
        code_or_test = [f for f in human_files if f["category"] in {"code", "test"}]
        guess = "YES" if code_or_test else "NO"
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": guess,
            "confidence": "low",
            "reason": f"Diff terlalu besar untuk dibaca penuh ({len(human_files)} file non-generate: {_short_file_list(human_files)}); perlu tinjauan manual.",
            "needs_review": "true",
            "human_label": "",
        }

    # Whitespace-only check (ignoring diff metadata)
    if raw_changed and not non_ws_changed:
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high",
            "reason": f"Hanya mengubah spasi/indentasi/format pada {_short_file_list(human_files)}.",
            "needs_review": "false",
            "human_label": "",
        }

    # Comment-only check
    non_comment_lines = [
        line for line in non_ws_changed if line.strip() and not COMMENT_RE.match(line)
    ]
    if non_ws_changed and not non_comment_lines:
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high",
            "reason": f"Hanya mengubah komentar pada {_short_file_list(human_files)}.",
            "needs_review": "false",
            "human_label": "",
        }

    # Revert commit
    if is_revert:
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "YES",
            "confidence": "low",
            "reason": f"Commit revert pada {_short_file_list(human_files)}; perlu konfirmasi apakah memulihkan perilaku yang rusak.",
            "needs_review": "true",
            "human_label": "",
        }

    # Categorize human-authored files
    code_files = [f for f in human_files if f["category"] == "code"]
    test_files = [f for f in human_files if f["category"] == "test"]
    doc_files = [f for f in human_files if f["category"] == "doc"]
    config_files = [f for f in human_files if f["category"] == "config"]

    human_lines = sum(f["added"] + f["deleted"] for f in human_files)
    logic_hits = sum(1 for line in non_comment_lines if LOGIC_CHANGE_RE.search(line))
    n_substantive_lines = len(non_comment_lines)

    # Strong YES: code/test files with actual logic/structure changes
    if (code_files or test_files) and (logic_hits >= 1 or n_substantive_lines >= 6):
        target = _short_file_list(code_files + test_files)
        kind = "kode & test" if (code_files and test_files) else ("test" if test_files else "kode")
        conf = "high" if (logic_hits >= 2 or n_substantive_lines >= 12) else "medium"
        needs_rev = "false" if conf == "high" else "true"
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "YES",
            "confidence": conf,
            "reason": f"Mengubah logika/implementasi {kind} ({n_substantive_lines} baris non-komentar) di {target}.",
            "needs_review": needs_rev,
            "human_label": "",
        }

    # Small code/test tweak (1-5 lines, no strong logic keyword): ambiguous -> needs review
    if code_files or test_files:
        target = _short_file_list(code_files + test_files)
        # Could be a 3-line bugfix (YES) or tiny typo/string tweak (NO)
        if TRIVIAL_MSG_RE.search(message) and n_substantive_lines <= 4:
            return {
                **{k: commit[k] for k in ("hash", "author", "date", "message")},
                "gitbro_label": "NO",
                "confidence": "low",
                "reason": f"Perubahan kecil ({n_substantive_lines} baris) di {target} yang tampak ringan; perlu cek apakah memperbaiki bug.",
                "needs_review": "true",
                "human_label": "",
            }
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "YES",
            "confidence": "low",
            "reason": f"Perubahan kecil ({n_substantive_lines} baris) di {target}; perlu tinjauan manusia apakah berdampak pada perilaku produk.",
            "needs_review": "true",
            "human_label": "",
        }

    # Config-only changes (e.g., schema, docker, CI, deps vs minor tweak)
    if config_files and not doc_files:
        target = _short_file_list(config_files)
        if n_substantive_lines >= 10:
            return {
                **{k: commit[k] for k in ("hash", "author", "date", "message")},
                "gitbro_label": "YES",
                "confidence": "medium",
                "reason": f"Mengubah konfigurasi/infrastruktur ({n_substantive_lines} baris) di {target}.",
                "needs_review": "true",
                "human_label": "",
            }
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "low",
            "reason": f"Perubahan konfigurasi kecil ({n_substantive_lines} baris) di {target}; perlu tinjauan manual.",
            "needs_review": "true",
            "human_label": "",
        }

    # Docs-only changes: substantial technical docs -> YES, tiny edits/typos -> NO
    if doc_files and not config_files:
        target = _short_file_list(doc_files)
        if n_substantive_lines >= 25:
            return {
                **{k: commit[k] for k in ("hash", "author", "date", "message")},
                "gitbro_label": "YES",
                "confidence": "medium",
                "reason": f"Menambah/mengubah dokumentasi teknis substansial ({n_substantive_lines} baris) di {target}.",
                "needs_review": "true",
                "human_label": "",
            }
        return {
            **{k: commit[k] for k in ("hash", "author", "date", "message")},
            "gitbro_label": "NO",
            "confidence": "high" if n_substantive_lines <= 6 else "medium",
            "reason": f"Perubahan dokumentasi ringan ({n_substantive_lines} baris) di {target}.",
            "needs_review": "false" if n_substantive_lines <= 6 else "true",
            "human_label": "",
        }

    # Fallback for other file types (e.g. SQL, drawio, csv, etc.)
    target = _short_file_list(human_files)
    is_substantive = human_lines >= 15
    return {
        **{k: commit[k] for k in ("hash", "author", "date", "message")},
        "gitbro_label": "YES" if is_substantive else "NO",
        "confidence": "low",
        "reason": f"Perubahan pada file non-kode ({human_lines} baris) di {target}; perlu tinjauan manual.",
        "needs_review": "true",
        "human_label": "",
    }


def _load_existing_hashes(csv_path: Path) -> Tuple[List[Dict[str, str]], Set[str]]:
    if not csv_path.exists():
        return [], set()
    rows: List[Dict[str, str]] = []
    seen: Set[str] = set()
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
            if row.get("hash"):
                seen.add(row["hash"].strip())
    return rows, seen


def main() -> int:
    parser = argparse.ArgumentParser(
        description="GitBro: local diff-based commit classifier (YES / NO) -> gitbro/labels.csv"
    )
    parser.add_argument("--repo", type=str, default=".", help="Path to target git repository.")
    parser.add_argument("--output", type=str, default="gitbro/labels.csv", help="Output CSV path.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-process all commits even if their hash already exists in output CSV.",
    )
    args = parser.parse_args()

    repo_path = Path(args.repo).resolve()
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    commits = _list_all_commits(repo_path)
    existing_rows, existing_hashes = ([], set()) if args.force else _load_existing_hashes(output_path)

    new_rows: List[Dict[str, str]] = []
    for idx, commit in enumerate(commits, start=1):
        if commit["hash"] in existing_hashes:
            continue
        row = classify_commit(repo_path, commit)
        row["reason"] = _sanitize_reason(row["reason"])
        row["human_label"] = ""
        new_rows.append(row)
        if idx % 20 == 0 or idx == len(commits):
            print(f"Processed {idx}/{len(commits)} commits...")

    all_rows = existing_rows + new_rows
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in all_rows:
            writer.writerow({col: row.get(col, "") for col in CSV_COLUMNS})

    yes_count = sum(1 for r in all_rows if r.get("gitbro_label") == "YES")
    no_count = sum(1 for r in all_rows if r.get("gitbro_label") == "NO")
    review_count = sum(1 for r in all_rows if str(r.get("needs_review", "")).lower() == "true")

    print("\n" + "=" * 56)
    print("GITBRO RINGKASAN")
    print("=" * 56)
    print(f"Repo                  : {repo_path}")
    print(f"Output CSV            : {output_path}")
    print(f"Total commit di repo  : {len(commits)}")
    print(f"Commit baru diproses  : {len(new_rows)}")
    print(f"Total baris CSV       : {len(all_rows)}")
    print(f"  YES                 : {yes_count}")
    print(f"  NO                  : {no_count}")
    print(f"  Perlu ditinjau      : {review_count}")
    if len(all_rows) == len(commits):
        print("Status verifikasi     : COCOK (jumlah baris CSV = total commit)")
    else:
        print("Status verifikasi     : TIDAK COCOK (gunakan --force untuk sinkron ulang)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
