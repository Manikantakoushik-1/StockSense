from datetime import datetime, timedelta, timezone
from uuid import uuid4
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.config import settings
from app.api.deps import get_db
from app.models import User, AuthSession, Dataset

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
# Verify a real hash even for unknown usernames to reduce timing leakage.
DUMMY_HASH = hasher.hash(uuid4().hex)
bearer = HTTPBearer(auto_error=False)

def utcnow():
    return datetime.now(timezone.utc)

def aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

def secret():
    if len(settings.jwt_secret.encode()) < 32:
        raise HTTPException(503, 'Authentication is not configured. Set JWT_SECRET in backend/.env.')
    return settings.jwt_secret

def invalid():
    return HTTPException(401, 'Sign in again to continue.', headers={'WWW-Authenticate':'Bearer'})

def verify_password(password, encoded):
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False

def issue_token(db, user):
    key = secret()
    now = utcnow(); expires = now + timedelta(minutes=max(1, min(settings.jwt_ttl_minutes, 1440)))
    session = AuthSession(id=str(uuid4()), user_id=user.id, expires_at=expires)
    db.add(session); db.commit()
    token = jwt.encode({'sub': user.id, 'jti': session.id, 'iat': now, 'exp': expires,
                        'iss':'stocksense', 'aud':'stocksense-api'}, key, algorithm='HS256')
    return token

def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                     db: Session = Depends(get_db)) -> User:
    if not credentials or len(credentials.credentials) > 4096:
        raise invalid()
    try:
        claims = jwt.decode(credentials.credentials, secret(), algorithms=['HS256'], issuer='stocksense',
                            audience='stocksense-api', options={'require':['sub','jti','exp','iat','iss','aud']})
        session = db.get(AuthSession, claims['jti'])
        if not session or session.user_id != claims['sub'] or aware(session.expires_at) <= utcnow():
            raise invalid()
        user = db.get(User, session.user_id)
        if not user or not user.active:
            raise invalid()
    except jwt.InvalidTokenError:
        raise invalid() from None
    request.state.session_id = session.id
    return user

def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != 'admin':
        raise HTTPException(403, 'Administrator role required.')
    return user

def require_dataset_owner(dataset_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    # Administrators do not bypass dataset ownership.
    if not dataset or dataset.owner_id != user.id:
        raise HTTPException(404, 'Dataset not found.')
    return dataset
