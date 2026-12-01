from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque
from threading import Lock
from time import monotonic

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.config import settings
from app.db.models import Setting
from app.db.session import get_db
from sqlalchemy.orm import Session
from pydantic import Field
from secrets import token_hex

router = APIRouter(prefix="/api/auth", tags=["auth"])
password_hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)
COOKIE_NAME = "export_session"
SESSION_HOURS = 12
_login_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempt_lock = Lock()
LOGIN_LIMIT = 8
LOGIN_WINDOW_SECONDS = 60


class LoginRequest(BaseModel):
    username: str
    password: str


def account(db):
    row = db.get(Setting,"auth:account")
    return row.value if row else {"username":settings.login_username,"hash":settings.login_password_hash,"version":""}


def _token(username: str, version: str = "") -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": username, "version":version, "iat": now, "exp": now + timedelta(hours=SESSION_HOURS)},
                      settings.jwt_secret, algorithm="HS256")


def current_user(request: Request,
                 credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> str:
    token = request.cookies.get(COOKIE_NAME) or (credentials.credentials if credentials else None)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in required")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        username = payload.get("sub")
        saved = account(db)
        if not username or username != saved["username"] or payload.get("version","") != saved["version"]:
            raise HTTPException(status_code=401, detail="Invalid session")
        return username
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    forwarded_ip = request.headers.get("x-forwarded-for", "").split(",", maxsplit=1)[0].strip()
    attempt_key = forwarded_ip or (request.client.host if request.client else "unknown")
    now = monotonic()
    with _attempt_lock:
        attempts = _login_attempts[attempt_key]
        while attempts and now - attempts[0] > LOGIN_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= LOGIN_LIMIT:
            raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again in one minute.")
        attempts.append(now)
    saved = account(db)
    password_hash = saved["hash"]
    if not password_hash:
        raise HTTPException(status_code=503, detail="Set ADMIN_PASSWORD_HASH before enabling login")
    if body.username != saved["username"]:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    try:
        password_hasher.verify(password_hash, body.password)
    except (VerifyMismatchError, VerificationError, InvalidHashError) as exc:
        raise HTTPException(status_code=401, detail="Invalid username or password") from exc
    response.set_cookie(COOKIE_NAME, _token(body.username,saved["version"]), httponly=True,
                        secure=settings.app_base_url.lower().startswith("https://"),
                        samesite="lax", max_age=SESSION_HOURS * 3600, path="/")
    return {"username": body.username}


class AccountUpdate(BaseModel):
    username: str = Field(min_length=1,max_length=100)
    current_password: str
    new_password: str | None = Field(default=None,min_length=8,max_length=256)


@router.put("/account")
def update_account(body: AccountUpdate,response: Response,user: str=Depends(current_user),db: Session=Depends(get_db)):
    saved = account(db)
    try:
        password_hasher.verify(saved["hash"],body.current_password)
    except (VerificationError,InvalidHashError) as exc:
        raise HTTPException(403,"Current password is incorrect") from exc
    name = body.username.strip()
    if not name:
        raise HTTPException(422,"Username is required")
    db.merge(Setting(key="auth:account",value={"username":name,"version":token_hex(16),
             "hash":password_hasher.hash(body.new_password) if body.new_password else saved["hash"]}))
    db.commit()
    response.delete_cookie(COOKIE_NAME,path="/")
    return {"username":name}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"status": "ok"}


@router.get("/me")
def me(username: str = Depends(current_user)):
    return {"username": username}


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


if __name__ == "__main__":
    import getpass

    print(hash_password(getpass.getpass("New admin password: ")))
