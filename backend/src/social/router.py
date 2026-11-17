from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from src.auth.dependencies import require_permissions
from src.auth.models import User
from src.database import get_session
from src.social import service
from src.social.schemas import (
    FriendshipIn,
    FriendshipOut,
    FriendshipPage,
    MemberPage,
    MemberProfileOut,
    SocialProfileIn,
    SocialProfileOut,
)
from src.workouts.plans.schemas import CommunityPlanPage

router = APIRouter()


@router.get("/profile", response_model=SocialProfileOut)
def read_profile(
    user: User = Depends(require_permissions("profile:read")),
    session: Session = Depends(get_session),
):
    try:
        return service.get_profile(session, user.id)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.put("/profile", response_model=SocialProfileOut)
def save_profile(
    body: SocialProfileIn,
    user: User = Depends(require_permissions("profile:write")),
    session: Session = Depends(get_session),
):
    try:
        return service.save_profile(session, user.id, body)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.get("/members", response_model=MemberPage)
def search_members(
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    user: User = Depends(require_permissions("profile:read")),
    session: Session = Depends(get_session),
):
    return service.search_members(session, user.id, q, limit, offset)


@router.get("/members/{username}", response_model=MemberProfileOut)
def read_member_profile(
    username: str,
    user: User = Depends(require_permissions("profile:read")),
    session: Session = Depends(get_session),
):
    try:
        return service.get_member_profile(session, user.id, username)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.get("/members/{username}/plans", response_model=CommunityPlanPage)
def read_member_plans(
    username: str,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    user: User = Depends(require_permissions("profile:read", "workouts:read")),
    session: Session = Depends(get_session),
):
    try:
        return service.get_member_plans(session, user.id, username, limit, offset)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.get("/friendships", response_model=FriendshipPage)
def list_friendships(
    kind: Literal["friends", "incoming", "outgoing"] = "friends",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    user: User = Depends(require_permissions("profile:read")),
    session: Session = Depends(get_session),
):
    return service.list_friendships(session, user.id, kind, limit, offset)


@router.post("/friendships", response_model=FriendshipOut, status_code=status.HTTP_201_CREATED)
def send_request(
    body: FriendshipIn,
    user: User = Depends(require_permissions("profile:write")),
    session: Session = Depends(get_session),
):
    try:
        return service.send_request(session, user.id, body.user_id)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.post("/friendships/{friendship_id}/accept", response_model=FriendshipOut)
def accept_request(
    friendship_id: UUID,
    user: User = Depends(require_permissions("profile:write")),
    session: Session = Depends(get_session),
):
    try:
        return service.accept_request(session, user.id, friendship_id)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.delete("/friendships/{friendship_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_friendship(
    friendship_id: UUID,
    user: User = Depends(require_permissions("profile:write")),
    session: Session = Depends(get_session),
):
    try:
        service.remove_friendship(session, user.id, friendship_id)
    except service.SocialError as error:
        raise HTTPException(error.status_code, str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
