import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.database import get_session
from app.models import User
from app.schemas import AuthTokenOut, Credentials, UserOut
from app.services.auth import (
    get_current_user,
    hash_password,
    issue_token,
    new_user_id,
    revoke_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
_logout_bearer = HTTPBearer()


@router.post(
    "/register",
    response_model=AuthTokenOut,
    status_code=status.HTTP_201_CREATED,
)
def register(
    credentials: Credentials, session: Session = Depends(get_session)
) -> AuthTokenOut:
    username = credentials.username.casefold()
    user = User(
        id=new_user_id(),
        username=username,
        password_hash=hash_password(credentials.password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken.",
        ) from error

    token = issue_token(session, user)
    logger.info("Account registered (user_id=%s)", user.id)
    return AuthTokenOut(
        access_token=token,
        user=UserOut(id=user.id, username=user.username),
    )


@router.post("/login", response_model=AuthTokenOut)
def login(
    credentials: Credentials, session: Session = Depends(get_session)
) -> AuthTokenOut:
    user = session.exec(
        select(User).where(User.username == credentials.username.casefold())
    ).first()
    if user is None or not verify_password(
        credentials.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = issue_token(session, user)
    logger.info("User signed in (user_id=%s)", user.id)
    return AuthTokenOut(
        access_token=token,
        user=UserOut(id=user.id, username=user.username),
    )


@router.get("/me", response_model=UserOut)
def current_user(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(id=user.id, username=user.username)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(_logout_bearer),
    current: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    revoke_token(session, credentials.credentials)
    logger.info("User signed out (user_id=%s)", current.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
