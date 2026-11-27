from collections import OrderedDict
from threading import Lock
from time import monotonic
from uuid import uuid4
import re
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.models import User, AuthSession
from app.core.security import (DUMMY_HASH, get_current_user, require_admin, hasher, verify_password, issue_token, utcnow, secret)

router = APIRouter(prefix='/auth', tags=['Authentication'])
class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)
class NewUser(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=12, max_length=128)
class UserRead(BaseModel):
    id: str
    username: str
    role: str
class TokenRead(BaseModel):
    access_token: str
    token_type: str = 'bearer'
    user: UserRead

# Small, bounded, single-process login throttle; deployment still needs edge limits.
_attempts = OrderedDict()
_lock = Lock()
def throttle(request):
    ip = request.client.host if request.client else 'unknown'
    now = monotonic()
    with _lock:
        start, count = _attempts.get(ip, (now, 0))
        if now - start >= 60: start, count = now, 0
        if count >= 15: raise HTTPException(429, 'Too many login attempts. Try again in a minute.', headers={'Retry-After':'60'})
        _attempts[ip] = (start, count + 1); _attempts.move_to_end(ip)
        if len(_attempts) > 4096: _attempts.popitem(last=False)

def create_user(db, username, password, role='member'):
    username = username.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.@-]{2,79}', username):
        raise HTTPException(422, 'Use 3–80 letters, digits or . _ @ - in the username.')
    if not 12 <= len(password) <= 128:
        raise HTTPException(422, 'Password must be 12–128 characters.')
    user = User(id=str(uuid4()), username=username, password_hash=hasher.hash(password), role=role, active=True)
    db.add(user)
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'Username already exists.') from None
    return user

@router.post('/login', response_model=TokenRead)
def login(payload: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    secret(); throttle(request)
    user = db.scalar(select(User).where(User.username == payload.username.strip().lower()))
    valid = verify_password(payload.password, user.password_hash if user else DUMMY_HASH)
    if not valid or not user or not user.active:
        raise HTTPException(401, 'Invalid username or password.', headers={'WWW-Authenticate':'Bearer'})
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= utcnow()))
    token = issue_token(db, user)
    response.headers['Cache-Control'] = 'no-store'
    return {'access_token':token, 'user':UserRead.model_validate(user, from_attributes=True)}

@router.get('/me', response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return UserRead.model_validate(user, from_attributes=True)

@router.post('/logout', status_code=204)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(AuthSession).where(AuthSession.id == request.state.session_id, AuthSession.user_id == user.id))
    db.commit()
    return Response(status_code=204)

@router.post('/users', response_model=UserRead, status_code=201)
def add_member(payload: NewUser, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = create_user(db, payload.username, payload.password)
    return UserRead.model_validate(user, from_attributes=True)
