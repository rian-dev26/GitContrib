"""API routes."""

from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional, List
import uuid
from pathlib import Path
import tempfile
import subprocess
import logging
from datetime import datetime
from urllib.parse import urlparse
import re

from app.schemas import AnalyzeRepoRequest, AnalysisJobResponse
from app.database import get_db
from app.models import AnalysisJob, AnalysisResult, Contributor, Commit, User
from app.routes_auth import get_optional_current_user
from app.extraction import analyze_repo
from app.commit_quality import attach_quality_predictions

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def _validate_repo_url(repo_url: str) -> str:
    """Validate repository URL to allow only safe http(s) git URLs."""
    url = (repo_url or "").strip()
    if not url or url.startswith("-"):
        raise HTTPException(status_code=400, detail="URL repository tidak valid.")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="URL repository harus menggunakan protokol http:// atau https:// yang valid.",
        )
    if re.search(r"[\s\x00-\x1f]", url):
        raise HTTPException(status_code=400, detail="URL repository mengandung karakter tidak valid.")
    return url


def _parse_repo_full_name(repo_url: Optional[str], fallback_name: str) -> str:
    """Extract owner/repo from GitHub or generic git URL."""
    if not repo_url:
        return fallback_name
    cleaned = repo_url.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    parsed = urlparse(cleaned)
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 2:
        return f"{parts[-2]}/{parts[-1]}"
    return fallback_name


def _serialize_commit_dicts(commits: List[Commit], repo_by_result: Optional[dict] = None, contrib_id_map: Optional[dict] = None) -> List[dict]:
    """Serialize Commit ORM objects and attach ML quality predictions."""
    raw = []
    for c in commits:
        item = {
            "sha": c.sha,
            "message": c.message_subject or "",
            "type": c.predicted_type,
            "author": c.author_name,
            "author_id": c.author_id,
            "lines_added": c.lines_added or 0,
            "lines_deleted": c.lines_deleted or 0,
            "files_changed": c.files_changed or 0,
            "has_code_files": c.has_code_files or 0,
            "num_code_files": c.num_code_files or 0,
            "has_test_files": c.has_test_files or 0,
            "num_test_files": c.num_test_files or 0,
            "has_doc_files": c.has_doc_files or 0,
            "num_doc_files": c.num_doc_files or 0,
            "has_config_files": c.has_config_files or 0,
            "num_config_files": c.num_config_files or 0,
            "has_generated_files": c.has_generated_files or 0,
            "num_generated_files": c.num_generated_files or 0,
            "is_whitespace_or_comment_only": c.is_whitespace_or_comment_only or 0,
            "commit_date": _iso_utc(c.commit_date),
        }
        if repo_by_result is not None:
            item["repositoryId"] = repo_by_result.get(c.result_id, "repo")
        if contrib_id_map is not None:
            key = (c.result_id, (c.author_name or "").strip().lower())
            item["contributorId"] = contrib_id_map.get(key)
        raw.append(item)
    return attach_quality_predictions(raw)


@router.post("/analyze", response_model=AnalysisJobResponse)
async def analyze(
    req: AnalyzeRepoRequest,
    bg: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Start analysis job."""
    validated_url = _validate_repo_url(req.repo_url)
    repo_name = validated_url.rstrip("/").split("/")[-1].replace(".git", "")
    job_id = str(uuid.uuid4())
    job = AnalysisJob(
        job_id=job_id,
        user_id=current_user.id if current_user else None,
        repo_url=validated_url,
        repo_name=repo_name,
    )
    db.add(job)
    db.commit()
    
    bg.add_task(_analyze_bg, job_id, validated_url, req.limit or 0)
    
    return AnalysisJobResponse(
        job_id=job_id, repo_url=validated_url, repo_name=job.repo_name,
        status="pending", progress=0.0, created_at=job.created_at,
    )


@router.get("/jobs/{job_id}", response_model=AnalysisJobResponse)
async def status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Get job status."""
    clean_id = job_id.replace("job-", "")
    query = db.query(AnalysisJob).filter(AnalysisJob.job_id == clean_id)
    if current_user:
        query = query.filter(AnalysisJob.user_id == current_user.id)
    job = query.first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return AnalysisJobResponse(
        job_id=job.job_id, repo_url=job.repo_url, repo_name=job.repo_name,
        status=job.status, progress=job.progress, error_message=job.error_message,
        created_at=job.created_at, completed_at=job.completed_at,
    )


def _parse_iso_datetime(val: Optional[str]) -> Optional[datetime]:
    """Parse ISO-8601 datetime string from git log safely into naive UTC datetime."""
    if not val:
        return None
    try:
        from datetime import timezone
        text = str(val).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """Serialize naive UTC datetime as ISO-8601 string with Z suffix."""
    if not dt:
        return None
    return dt.isoformat() + ("Z" if dt.tzinfo is None else "")


def _commit_date_range_by_author(commits: List[Commit]):
    """Build dict mapping (result_id, author_name_lower) -> (min_dt, max_dt) from real commit_date."""
    ranges = {}
    for cm in commits:
        if not cm.commit_date:
            continue
        key = (cm.result_id, (cm.author_name or "").strip().lower())
        entry = ranges.get(key)
        if entry is None:
            ranges[key] = [cm.commit_date, cm.commit_date]
        else:
            if cm.commit_date < entry[0]:
                entry[0] = cm.commit_date
            if cm.commit_date > entry[1]:
                entry[1] = cm.commit_date
    return ranges


@router.get("/results/{job_id}")
async def results(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Get analysis result."""
    clean_id = job_id.replace("job-", "")
    query = db.query(AnalysisResult).filter(
        (AnalysisResult.job_id == clean_id) | 
        (AnalysisResult.result_id == clean_id)
    )
    if current_user:
        query = query.filter(AnalysisResult.user_id == current_user.id)
    res = query.first()
    if not res:
        raise HTTPException(status_code=404, detail="Result not found")
    
    contribs = db.query(Contributor).filter(Contributor.result_id == res.result_id).all()
    commits = db.query(Commit).filter(Commit.result_id == res.result_id).order_by(
        Commit.commit_date.desc(), Commit.created_at.desc()
    ).all()
    date_ranges = _commit_date_range_by_author(commits)
    contrib_id_map = {
        (c.result_id, (c.name or c.author_id or "").strip().lower()): c.contributor_id
        for c in contribs
    }
    
    return {
        "repo_name": res.repo_name,
        "summary": res.summary,
        "contributors": [{
            "id": c.contributor_id,
            "author_id": c.author_id,
            "name": c.name,
            "cluster": c.cluster,
            "commits": c.total_commits,
            "lines_added": c.lines_added or 0,
            "lines_deleted": c.lines_deleted or 0,
            "first_commit_date": _iso_utc(date_ranges.get((c.result_id, (c.name or c.author_id or "").strip().lower()), [None, None])[0]),
            "last_commit_date": _iso_utc(date_ranges.get((c.result_id, (c.name or c.author_id or "").strip().lower()), [None, None])[1]),
        } for c in contribs],
        "commits": _serialize_commit_dicts(commits, contrib_id_map=contrib_id_map),
    }


def _get_latest_results(db: Session, user_id: Optional[str]) -> List[AnalysisResult]:
    """Return only the latest AnalysisResult per repo_name (scoped to user_id if provided)."""
    query = db.query(AnalysisResult)
    if user_id:
        query = query.filter(AnalysisResult.user_id == user_id)
    all_results = query.order_by(AnalysisResult.created_at.desc()).all()
    latest = []
    seen = set()
    for r in all_results:
        if r.repo_name not in seen:
            seen.add(r.repo_name)
            latest.append(r)
    return latest


@router.get("/repositories")
async def list_repositories(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """List analyzed repositories from database, scoped to current user when authenticated."""
    results = _get_latest_results(db, current_user.id if current_user else None)
    repos = []
    for r in results:
        job = db.query(AnalysisJob).filter(AnalysisJob.job_id == r.job_id).first()
        repo_url = job.repo_url if job else f"https://github.com/{r.repo_name}"
        repos.append({
            "id": f"job-{r.job_id}",
            "name": r.repo_name,
            "fullName": _parse_repo_full_name(repo_url, r.repo_name),
            "url": repo_url,
            "defaultBranch": "main",
            "isPrivate": False,
            "createdAt": r.created_at.isoformat() if r.created_at else datetime.utcnow().isoformat(),
            "lastAnalyzedAt": r.created_at.isoformat() if r.created_at else datetime.utcnow().isoformat(),
            "stats": {
                "totalCommits": r.n_commits or 0,
                "totalContributors": r.n_contributors or 0,
                "branchesCount": 1,
            }
        })
    return repos


@router.get("/repositories/{repo_id}")
async def get_repository_detail(
    repo_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Get single repository with full contributors and commits."""
    clean_id = repo_id.replace("job-", "")
    query = db.query(AnalysisResult).filter(
        (AnalysisResult.job_id == clean_id) | 
        (AnalysisResult.result_id == clean_id) | 
        (AnalysisResult.repo_name == repo_id)
    )
    if current_user:
        query = query.filter(AnalysisResult.user_id == current_user.id)
    res = query.order_by(AnalysisResult.created_at.desc()).first()
    
    if not res:
        raise HTTPException(status_code=404, detail="Repository not found")
    
    job = db.query(AnalysisJob).filter(AnalysisJob.job_id == res.job_id).first()
    repo_url = job.repo_url if job else f"https://github.com/{res.repo_name}"
    contribs = db.query(Contributor).filter(Contributor.result_id == res.result_id).all()
    commits = db.query(Commit).filter(Commit.result_id == res.result_id).order_by(
        Commit.commit_date.desc(), Commit.created_at.desc()
    ).all()
    date_ranges = _commit_date_range_by_author(commits)
    contrib_id_map = {
        (c.result_id, (c.name or c.author_id or "").strip().lower()): c.contributor_id
        for c in contribs
    }
    
    return {
        "id": f"job-{res.job_id}",
        "name": res.repo_name,
        "fullName": _parse_repo_full_name(repo_url, res.repo_name),
        "url": repo_url,
        "defaultBranch": "main",
        "createdAt": res.created_at.isoformat() if res.created_at else datetime.utcnow().isoformat(),
        "lastAnalyzedAt": res.created_at.isoformat() if res.created_at else datetime.utcnow().isoformat(),
        "stats": {
            "totalCommits": res.n_commits or len(commits),
            "totalContributors": res.n_contributors or len(contribs),
            "branchesCount": 1,
        },
        "contributors": [{
            "id": c.contributor_id,
            "author_id": c.author_id,
            "name": c.name,
            "cluster": c.cluster,
            "commits": c.total_commits,
            "lines_added": c.lines_added or 0,
            "lines_deleted": c.lines_deleted or 0,
            "first_commit_date": _iso_utc(date_ranges.get((c.result_id, (c.name or c.author_id or "").strip().lower()), [None, None])[0]),
            "last_commit_date": _iso_utc(date_ranges.get((c.result_id, (c.name or c.author_id or "").strip().lower()), [None, None])[1]),
        } for c in contribs],
        "commits": _serialize_commit_dicts(commits, contrib_id_map=contrib_id_map),
    }


@router.get("/contributors")
async def list_contributors(
    repositoryId: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """List contributors, optionally filtered by repositoryId (job-UUID or result_id) and scoped to current user's latest analysis per repo."""
    clean_id = (repositoryId or "").replace("job-", "")
    user_id = current_user.id if current_user else None

    if clean_id and clean_id.lower() != "all":
        res_query = db.query(AnalysisResult).filter(
            (AnalysisResult.job_id == clean_id) |
            (AnalysisResult.result_id == clean_id) |
            (AnalysisResult.repo_name == clean_id)
        )
        if user_id:
            res_query = res_query.filter(AnalysisResult.user_id == user_id)
        res = res_query.order_by(AnalysisResult.created_at.desc()).first()
        if not res:
            return []
        target_results = [res]
    else:
        target_results = _get_latest_results(db, user_id)
        if not target_results:
            return []

    target_result_ids = [r.result_id for r in target_results]
    repo_by_result = {r.result_id: f"job-{r.job_id}" for r in target_results}

    contribs = db.query(Contributor).filter(Contributor.result_id.in_(target_result_ids)).all()
    commits = db.query(Commit).filter(Commit.result_id.in_(target_result_ids)).all()

    # Score commits with the same ML commit quality classifier used by /api/commits
    scored_commits = attach_quality_predictions([{
        "result_id": cm.result_id,
        "author": cm.author_name,
        "message": cm.message_subject or "",
        "type": cm.predicted_type,
        "lines_added": cm.lines_added or 0,
        "lines_deleted": cm.lines_deleted or 0,
        "files_changed": cm.files_changed or 0,
        "has_code_files": cm.has_code_files or 0,
        "num_code_files": cm.num_code_files or 0,
        "has_test_files": cm.has_test_files or 0,
        "num_test_files": cm.num_test_files or 0,
        "has_doc_files": cm.has_doc_files or 0,
        "num_doc_files": cm.num_doc_files or 0,
        "has_config_files": cm.has_config_files or 0,
        "num_config_files": cm.num_config_files or 0,
        "has_generated_files": cm.has_generated_files or 0,
        "num_generated_files": cm.num_generated_files or 0,
        "is_whitespace_or_comment_only": cm.is_whitespace_or_comment_only or 0,
    } for cm in commits])

    yes_types = {"feat", "fix", "refactor", "test", "perf"}
    counts_by_author = {}
    for cm in scored_commits:
        key = (cm["result_id"], (cm.get("author") or "").strip().lower())
        q_label = (cm.get("quality_label") or "").upper()
        if q_label in ("YES", "NO"):
            is_yes = q_label == "YES"
        else:
            is_yes = (cm.get("type") or "").lower() in yes_types
        entry = counts_by_author.setdefault(key, {"yes": 0, "no": 0})
        if is_yes:
            entry["yes"] += 1
        else:
            entry["no"] += 1

    date_ranges = _commit_date_range_by_author(commits)

    output = []
    for c in contribs:
        name = c.name or c.author_id
        total = c.total_commits or 0
        stat = counts_by_author.get((c.result_id, (name or "").strip().lower()))
        dr = date_ranges.get((c.result_id, (name or "").strip().lower()), [None, None])
        if stat and (stat["yes"] + stat["no"]) > 0:
            sample_total = stat["yes"] + stat["no"]
            yes_count = stat["yes"] if sample_total == total else round(total * (stat["yes"] / sample_total))
            no_count = max(0, total - yes_count)
        else:
            yes_count = 0
            no_count = 0

        output.append({
            "id": c.contributor_id,
            "author_id": c.author_id,
            "name": name,
            "repositoryId": repo_by_result.get(c.result_id, "repo"),
            "cluster": c.cluster,
            "commits": total,
            "yes_count": yes_count,
            "no_count": no_count,
            "lines_added": c.lines_added or 0,
            "lines_deleted": c.lines_deleted or 0,
            "first_commit_date": _iso_utc(dr[0]),
            "last_commit_date": _iso_utc(dr[1]),
        })
    return output


@router.get("/commits")
async def list_commits(
    repositoryId: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """List commits, optionally filtered by repositoryId and scoped to current user's latest analysis per repo."""
    clean_id = (repositoryId or "").replace("job-", "")
    user_id = current_user.id if current_user else None

    if clean_id and clean_id.lower() != "all":
        res_query = db.query(AnalysisResult).filter(
            (AnalysisResult.job_id == clean_id) |
            (AnalysisResult.result_id == clean_id) |
            (AnalysisResult.repo_name == clean_id)
        )
        if user_id:
            res_query = res_query.filter(AnalysisResult.user_id == user_id)
        res = res_query.order_by(AnalysisResult.created_at.desc()).first()
        if not res:
            return []
        target_results = [res]
    else:
        target_results = _get_latest_results(db, user_id)
        if not target_results:
            return []

    target_result_ids = [r.result_id for r in target_results]
    repo_by_result = {r.result_id: f"job-{r.job_id}" for r in target_results}

    contribs = db.query(Contributor).filter(Contributor.result_id.in_(target_result_ids)).all()
    contrib_id_map = {
        (c.result_id, (c.name or c.author_id or "").strip().lower()): c.contributor_id
        for c in contribs
    }

    commits = (
        db.query(Commit)
        .filter(Commit.result_id.in_(target_result_ids))
        .order_by(Commit.commit_date.desc(), Commit.created_at.desc())
        .limit(2000)
        .all()
    )
    return _serialize_commit_dicts(commits, repo_by_result=repo_by_result, contrib_id_map=contrib_id_map)


def _analyze_bg(job_id: str, url: str, limit: int):
    """Background analysis task (runs synchronously in thread pool to prevent blocking async loop)."""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        job = db.query(AnalysisJob).filter(AnalysisJob.job_id == job_id).first()
        job.status = "processing"
        job.progress = 20.0
        db.commit()
        
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            subprocess.run(["git", "clone", "--quiet", "--", url, str(repo)], check=True, timeout=300)
            job.progress = 40.0
            db.commit()
            
            data = analyze_repo(repo, job.repo_name, limit)
            job.progress = 80.0
            db.commit()
            
            rid = str(uuid.uuid4())
            result = AnalysisResult(
                result_id=rid,
                job_id=job_id,
                user_id=job.user_id,
                repo_name=job.repo_name,
                n_commits=data["n_commits"],
                n_contributors=data["n_contributors"],
                summary={"date": str(datetime.now())},
            )
            db.add(result)
            
            for c in data["contributors"]:
                db.add(Contributor(
                    contributor_id=f"{rid}_{c['author_id']}",
                    result_id=rid,
                    author_id=c["author_id"],
                    name=c["name"],
                    cluster=c.get("cluster", 0),
                    total_commits=c["total_commits"],
                    lines_added=c.get("lines_added", 0),
                    lines_deleted=c.get("lines_deleted", 0),
                    active_days=c.get("active_days", 0),
                ))
            
            for cm in data["commits"]:
                db.add(Commit(
                    commit_id=f"{rid}_{cm['sha']}",
                    result_id=rid,
                    sha=cm["sha"],
                    message_subject=cm.get("message", ""),
                    author_name=cm["author"],
                    predicted_type=cm["type"],
                    lines_added=cm.get("lines_added", 0),
                    lines_deleted=cm.get("lines_deleted", 0),
                    files_changed=cm.get("files_changed", 0),
                    has_code_files=cm.get("has_code_files", 0),
                    num_code_files=cm.get("num_code_files", 0),
                    has_test_files=cm.get("has_test_files", 0),
                    num_test_files=cm.get("num_test_files", 0),
                    has_doc_files=cm.get("has_doc_files", 0),
                    num_doc_files=cm.get("num_doc_files", 0),
                    has_config_files=cm.get("has_config_files", 0),
                    num_config_files=cm.get("num_config_files", 0),
                    has_generated_files=cm.get("has_generated_files", 0),
                    num_generated_files=cm.get("num_generated_files", 0),
                    is_whitespace_or_comment_only=cm.get("is_whitespace_or_comment_only", 0),
                    commit_date=_parse_iso_datetime(cm.get("commit_date")),
                ))
            
            db.commit()
            job.status = "completed"
            job.progress = 100.0
            job.completed_at = datetime.utcnow()
            db.commit()
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        job = db.query(AnalysisJob).filter(AnalysisJob.job_id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()
