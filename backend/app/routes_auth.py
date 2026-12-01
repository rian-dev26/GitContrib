"""Auth API routes integrated with MySQL users database and Google OAuth."""

from fastapi import APIRouter, HTTPException, Request, Depends, Header
from typing import Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
import bcrypt
import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor
import requests as http_requests
import urllib3.util.connection as urllib3_cn

# Hindari stall DNS/IPv6 di Windows saat memanggil googleapis.com
urllib3_cn.allowed_gai_family = lambda: socket.AF_INET

_http_session = http_requests.Session()

from app.auth import create_access_token, verify_token
from app.database import get_db
from app.models import User, AuditLog

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_CLIENT_ID = os.getenv(
    "GOOGLE_CLIENT_ID",
    "317705711877-nt8oc76b799ok9qt9a6n22maupqfqfnc.apps.googleusercontent.com",
)


class LoginRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None


class GoogleLoginRequest(BaseModel):
    access_token: Optional[str] = None
    credential: Optional[str] = None


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    department: Optional[str] = None
    company: Optional[str] = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str


def hash_password(plain_password: str) -> str:
    """Hash password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify password supporting bcrypt hash and legacy plaintext."""
    if not password_hash or not plain_password:
        return False
    if password_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
        except Exception:
            return False
    return plain_password == password_hash


def is_default_email_password(user: User) -> bool:
    """Return True if the user's password is still the default (same as their email)."""
    email = (user.email or "").strip()
    if not email:
        return False
    return verify_password(email, user.password_hash) or verify_password(email.lower(), user.password_hash)


def build_user_response(user: User) -> dict:
    """Format User model into standard frontend AuthUser structure."""
    words = [w for w in (user.name or "").split() if not w.endswith(".")]
    initials = "".join([w[0].upper() for w in words[:2]]) if words else "U"
    if not initials:
        initials = (user.name or "U")[:2].upper()

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "nidn": "",
        "department": user.company or "Teknik Informatika",
        "institution": "Politeknik Negeri Batam",
        "avatarInitials": initials,
        "avatarUrl": user.avatar_url,
        "provider": user.provider or "email",
        "role": (user.role or "dosen").capitalize(),
        "status": user.status,
        "needsPasswordChange": is_default_email_password(user),
        "lastLogin": user.last_login.isoformat() if user.last_login else datetime.utcnow().isoformat(),
    }


def _record_audit(db: Session, request: Request, user: User, activity: str, target: str):
    """Best-effort audit log insertion."""
    try:
        client_ip = request.client.host if request.client else "127.0.0.1"
        audit = AuditLog(
            id=f"aud-{int(datetime.utcnow().timestamp() * 1000)}",
            user_email=user.email,
            user_name=user.name,
            role=user.role,
            activity=activity,
            target=target,
            ip_address=client_ip,
            timestamp=datetime.utcnow(),
        )
        db.add(audit)
    except Exception as e:
        logger.warning(f"Audit log skipped: {e}")


def get_current_user_from_header(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> User:
    """Extract and verify user from Bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token autentikasi tidak ditemukan")
    token = authorization.split(" ")[1]
    payload = verify_token(token)
    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        user = db.query(User).filter(User.email == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")
    return user


def get_optional_current_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """Return current User if Bearer token is valid, otherwise None."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ")[1]
    try:
        payload = verify_token(token)
        user_id = payload.get("sub")
        if not user_id:
            return None
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            user = db.query(User).filter(User.email == user_id).first()
        return user
    except Exception:
        return None


@router.post("/login")
async def login(
    request: Request,
    db: Session = Depends(get_db),
    username: Optional[str] = None,
    password: Optional[str] = None,
):
    """
    Login endpoint verifying against MySQL users table.
    Supports JSON body, Form data, or query params.
    """
    user_identifier = username
    pwd = password

    try:
        data = await request.json()
        if isinstance(data, dict):
            user_identifier = user_identifier or data.get("email") or data.get("username")
            pwd = pwd or data.get("password")
    except Exception:
        pass

    if not user_identifier or not pwd:
        try:
            form = await request.form()
            user_identifier = user_identifier or form.get("email") or form.get("username")
            pwd = pwd or form.get("password")
        except Exception:
            pass

    if not user_identifier or not pwd:
        raise HTTPException(
            status_code=400,
            detail="Email/username dan kata sandi wajib diisi."
        )

    clean_identifier = str(user_identifier).strip().lower()

    user = db.query(User).filter(
        (func.lower(User.email) == clean_identifier) | (func.lower(User.id) == clean_identifier)
    ).first()

    if not user:
        logger.warning(f"Login failed: User not found ({clean_identifier})")
        raise HTTPException(status_code=401, detail="Email atau kata sandi salah.")

    if user.status != "active":
        logger.warning(f"Login failed: User inactive ({clean_identifier})")
        raise HTTPException(status_code=403, detail="Akun ini sedang dinonaktifkan atau belum aktif.")

    if not verify_password(str(pwd), user.password_hash):
        logger.warning(f"Login failed: Incorrect password ({clean_identifier})")
        raise HTTPException(status_code=401, detail="Email atau kata sandi salah.")

    user.last_login = datetime.utcnow()
    _record_audit(db, request, user, "login", "system_portal")
    db.commit()
    db.refresh(user)

    access_token = create_access_token(data={
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "name": user.name,
    })

    logger.info(f"User logged in successfully: {user.email} ({user.name})")
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": build_user_response(user),
    }


@router.post("/google")
async def google_login(
    body: GoogleLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Authenticate user via Google OAuth (access_token or ID token credential).
    Creates a new MySQL user if not registered yet, with default password equal to email.
    """
    if not body.access_token and not body.credential:
        raise HTTPException(status_code=400, detail="Token Google tidak ditemukan.")

    google_info = None
    try:
        if body.access_token:
            def _fetch_tokeninfo():
                return _http_session.get(
                    "https://www.googleapis.com/oauth2/v3/tokeninfo",
                    params={"access_token": body.access_token},
                    timeout=6,
                )

            def _fetch_userinfo():
                return _http_session.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {body.access_token}"},
                    timeout=6,
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                fut_token = pool.submit(_fetch_tokeninfo)
                fut_user = pool.submit(_fetch_userinfo)
                token_resp = fut_token.result()
                user_resp = fut_user.result()

            if token_resp.status_code != 200:
                raise HTTPException(status_code=401, detail="Token Google tidak valid atau kedaluwarsa.")
            token_data = token_resp.json()
            aud = token_data.get("aud") or token_data.get("azp")
            if GOOGLE_CLIENT_ID and aud and aud != GOOGLE_CLIENT_ID:
                raise HTTPException(status_code=401, detail="Google Client ID tidak sesuai.")

            if user_resp.status_code != 200:
                raise HTTPException(status_code=401, detail="Gagal mengambil profil pengguna dari Google.")
            google_info = user_resp.json()
        else:
            id_resp = _http_session.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": body.credential},
                timeout=6,
            )
            if id_resp.status_code != 200:
                raise HTTPException(status_code=401, detail="Google ID token tidak valid.")
            google_info = id_resp.json()
            if GOOGLE_CLIENT_ID and google_info.get("aud") != GOOGLE_CLIENT_ID:
                raise HTTPException(status_code=401, detail="Google Client ID tidak sesuai.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Google OAuth verification error: {e}")
        raise HTTPException(status_code=502, detail="Gagal memverifikasi akun ke server Google.")

    email = (google_info.get("email") or "").strip().lower()
    email_verified = str(google_info.get("email_verified", "")).lower() == "true" or google_info.get("email_verified") is True
    if not email or not email_verified:
        raise HTTPException(status_code=400, detail="Email Google belum terverifikasi.")

    name = (google_info.get("name") or email.split("@")[0]).strip()
    picture = google_info.get("picture")

    user = db.query(User).filter(func.lower(User.email) == email).first()

    if not user:
        user = User(
            id=f"usr-google-{int(datetime.utcnow().timestamp() * 1000)}",
            name=name,
            email=email,
            password_hash=hash_password(email),
            role="dosen",
            status="active",
            company="Departemen Akademik",
            avatar_url=picture,
            provider="google",
            registered_at=datetime.utcnow(),
            last_login=datetime.utcnow(),
        )
        db.add(user)
        logger.info(f"Created new Google user in MySQL: {email}")
    else:
        if user.status != "active":
            raise HTTPException(status_code=403, detail="Akun ini sedang dinonaktifkan atau belum aktif.")
        user.last_login = datetime.utcnow()
        if picture and not user.avatar_url:
            user.avatar_url = picture

    _record_audit(db, request, user, "login_google", "system_portal")
    db.commit()
    db.refresh(user)

    access_token = create_access_token(data={
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "name": user.name,
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": build_user_response(user),
    }


@router.get("/me")
async def get_me(user: User = Depends(get_current_user_from_header)):
    """Retrieve current logged in user profile from MySQL."""
    return {
        "user": build_user_response(user)
    }


@router.put("/profile")
async def update_profile(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Update user profile in MySQL."""
    if body.name and body.name.strip():
        user.name = body.name.strip()

    dept = body.department or body.company
    if dept and dept.strip():
        user.company = dept.strip()

    db.commit()
    db.refresh(user)
    return {
        "message": "Profil berhasil diperbarui di database.",
        "user": build_user_response(user)
    }


@router.put("/password")
async def change_password(
    body: PasswordChangeRequest,
    request: Request,
    user: User = Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    """Update user password in MySQL."""
    if not body.current_password:
        raise HTTPException(status_code=400, detail="Kata sandi saat ini wajib diisi.")
    if len(body.new_password or "") < 8:
        raise HTTPException(status_code=400, detail="Kata sandi baru minimal 8 karakter.")

    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Kata sandi saat ini tidak sesuai.")

    if body.new_password.strip().lower() == (user.email or "").strip().lower():
        raise HTTPException(
            status_code=400,
            detail="Kata sandi baru tidak boleh sama dengan alamat email Anda.",
        )

    user.password_hash = hash_password(body.new_password)
    _record_audit(db, request, user, "change_password", "account_security")
    db.commit()
    db.refresh(user)

    return {
        "message": "Kata sandi berhasil diperbarui.",
        "user": build_user_response(user),
    }


@router.post("/logout")
async def logout():
    """Logout endpoint (client removes token)."""
    return {"message": "Logged out successfully"}
