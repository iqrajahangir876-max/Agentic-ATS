from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ...audit.audit import log_event
from ...auth.deps import get_current_user
from ...auth.security import create_access_token, hash_password, verify_password
from ...db import get_db
from ...errors import APIError
from ...models import User
from ...schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ...security.ratelimit import limiter

router = APIRouter(prefix="/auth", tags=["auth"])


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.email, user.role), user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit("10/minute")
def register(request: Request, body: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise APIError(409, "conflict", "Email already registered")
    user = User(email=body.email.lower(), full_name=body.full_name, hashed_password=hash_password(body.password),
                role="recruiter")
    db.add(user)
    db.commit()
    log_event(db, user, "register", "user", user.id)
    return _token(user)


@router.post("/login", response_model=TokenOut)
@limiter.limit("20/minute")
def login(request: Request, body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise APIError(401, "invalid_credentials", "Incorrect email or password")
    log_event(db, user, "login", "user", user.id)
    return _token(user)


@router.post("/token", response_model=TokenOut, include_in_schema=True)
@limiter.limit("20/minute")
def token(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """OAuth2 password flow (used by the Swagger 'Authorize' button)."""
    user = db.query(User).filter(User.email == form.username.lower()).first()
    if not user or not verify_password(form.password, user.hashed_password):
        raise APIError(401, "invalid_credentials", "Incorrect email or password")
    return _token(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
