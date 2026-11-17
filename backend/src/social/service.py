from typing import Literal
from uuid import UUID

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, lazyload

from src.auth.models import User, utcnow
from src.social.models import Friendship, UserBlock, UserProfile
from src.social.schemas import (
    FriendshipOut,
    FriendshipPage,
    MemberOut,
    MemberPage,
    MemberProfileOut,
    ProfileHeader,
    SocialProfileIn,
    SocialProfileOut,
)
from src.workouts.plans.models import WorkoutPlan
from src.workouts.plans.schemas import CommunityPlanPage
from src.workouts.plans.service import list_community_plans


class SocialError(ValueError):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise SocialError(
            "Os dados mudaram ou já estão em uso. Atualize a página e tente novamente."
        ) from error


def _profile_header(profile: UserProfile) -> ProfileHeader:
    return ProfileHeader(
        user_id=profile.user_id,
        username=profile.username,
        display_name=profile.display_name,
        is_private=profile.is_private,
    )


def _profile_out(profile: UserProfile) -> SocialProfileOut:
    return SocialProfileOut(**_profile_header(profile).model_dump(), bio=profile.bio)


def _not_blocked(user_id: UUID):
    return ~exists(
        select(UserBlock.id).where(
            or_(
                and_(
                    UserBlock.blocker_id == user_id,
                    UserBlock.blocked_id == UserProfile.user_id,
                ),
                and_(
                    UserBlock.blocked_id == user_id,
                    UserBlock.blocker_id == UserProfile.user_id,
                ),
            )
        )
    )


def _profile(session: Session, user_id: UUID) -> UserProfile:
    profile = session.scalar(
        select(UserProfile)
        .options(lazyload(UserProfile.location))
        .where(UserProfile.user_id == user_id)
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if profile is None:
        raise SocialError("Perfil social indisponível. Aplique as migrações pendentes do backend.")
    return profile


def get_profile(session: Session, user_id: UUID) -> SocialProfileOut:
    return _profile_out(_profile(session, user_id))


def save_profile(session: Session, user_id: UUID, body: SocialProfileIn) -> SocialProfileOut:
    profile = _profile(session, user_id)
    if session.scalar(
        select(UserProfile.id).where(
            UserProfile.username == body.username, UserProfile.user_id != user_id
        )
    ):
        raise SocialError("Este @usuário já está em uso.")
    profile.username = body.username
    profile.display_name = body.display_name
    profile.is_private = body.is_private
    if "bio" in body.model_fields_set:
        profile.bio = body.bio or None
    _commit(session)
    return _profile_out(profile)


def _available_member(session: Session, viewer_id: UUID, user_id: UUID) -> UserProfile:
    profile = session.scalar(
        select(UserProfile)
        .join(User, User.id == UserProfile.user_id)
        .options(lazyload(UserProfile.location))
        .where(
            UserProfile.user_id == user_id,
            User.is_active.is_(True),
            _not_blocked(viewer_id),
        )
    )
    if profile is None:
        raise SocialError("Membro não encontrado.", 404)
    return profile


def search_members(
    session: Session, user_id: UUID, query: str, limit: int, offset: int
) -> MemberPage:
    term = query.strip().lstrip("@").lower()
    filters = [
        UserProfile.user_id != user_id,
        User.is_active.is_(True),
        _not_blocked(user_id),
    ]
    if term:
        filters.append(
            or_(
                UserProfile.username.contains(term, autoescape=True),
                UserProfile.display_name.icontains(term, autoescape=True),
            ),
        )
    base = select(UserProfile).join(User, User.id == UserProfile.user_id).where(*filters)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    profiles = session.scalars(
        base.options(lazyload(UserProfile.location))
        .order_by(UserProfile.username)
        .limit(limit)
        .offset(offset)
    ).all()
    peer_ids = [profile.user_id for profile in profiles]
    connections = (
        session.scalars(
            select(Friendship).where(
                or_(
                    and_(Friendship.user_low_id == user_id, Friendship.user_high_id.in_(peer_ids)),
                    and_(Friendship.user_high_id == user_id, Friendship.user_low_id.in_(peer_ids)),
                )
            )
        ).all()
        if peer_ids
        else []
    )
    by_peer = {
        row.user_high_id if row.user_low_id == user_id else row.user_low_id: row
        for row in connections
    }
    items = [_member_out(profile, by_peer.get(profile.user_id), user_id) for profile in profiles]
    return MemberPage(items=items, total=total)


def _member_out(profile: UserProfile, connection: Friendship | None, viewer_id: UUID) -> MemberOut:
    relationship = "none"
    if connection:
        relationship = (
            "friends"
            if connection.status == "accepted"
            else "outgoing"
            if connection.requested_by_id == viewer_id
            else "incoming"
        )
    return MemberOut(
        **_profile_header(profile).model_dump(),
        friendship_id=connection.id if connection else None,
        friendship_status=relationship,
    )


def _connection(session: Session, user_id: UUID, peer_id: UUID) -> Friendship | None:
    low, high = sorted((user_id, peer_id))
    return session.scalar(
        select(Friendship).where(Friendship.user_low_id == low, Friendship.user_high_id == high)
    )


def get_member_profile(session: Session, viewer_id: UUID, username: str) -> MemberProfileOut:
    profile = session.scalar(
        select(UserProfile)
        .join(User, User.id == UserProfile.user_id)
        .options(lazyload(UserProfile.location))
        .where(
            UserProfile.username == username.lower(),
            User.is_active.is_(True),
            _not_blocked(viewer_id),
        )
    )
    if profile is None:
        raise SocialError("Membro não encontrado.", 404)
    member = _member_out(profile, _connection(session, viewer_id, profile.user_id), viewer_id)
    is_self = profile.user_id == viewer_id
    can_view = is_self or not profile.is_private or member.friendship_status == "friends"
    friend_count = list_friendships(session, profile.user_id, "friends", 1, 0).total
    plan_count = (
        session.scalar(
            select(func.count())
            .select_from(WorkoutPlan)
            .where(WorkoutPlan.user_id == profile.user_id, WorkoutPlan.is_public.is_(True))
        )
        if can_view
        else None
    )
    return MemberProfileOut(
        **member.model_dump(),
        bio=profile.bio if can_view else None,
        is_self=is_self,
        can_view_content=can_view,
        friend_count=friend_count,
        published_plan_count=plan_count,
    )


def get_member_plans(
    session: Session, viewer_id: UUID, username: str, limit: int, offset: int
) -> CommunityPlanPage:
    profile = get_member_profile(session, viewer_id, username)
    if not profile.can_view_content:
        raise SocialError("Este perfil é privado. Envie uma solicitação de amizade.", 403)
    return list_community_plans(session, None, limit, offset, author_id=profile.user_id)


def _friendship_out(row: Friendship, profile: UserProfile, viewer_id: UUID) -> FriendshipOut:
    return FriendshipOut(
        id=row.id,
        member=_profile_header(profile),
        status=row.status,
        direction="outgoing" if row.requested_by_id == viewer_id else "incoming",
        created_at=row.created_at,
        accepted_at=row.accepted_at,
    )


def list_friendships(
    session: Session,
    user_id: UUID,
    kind: Literal["friends", "incoming", "outgoing"],
    limit: int,
    offset: int,
) -> FriendshipPage:
    peer_id = case(
        (Friendship.user_low_id == user_id, Friendship.user_high_id),
        else_=Friendship.user_low_id,
    )
    filters = [
        or_(Friendship.user_low_id == user_id, Friendship.user_high_id == user_id),
        Friendship.status == ("accepted" if kind == "friends" else "pending"),
        User.is_active.is_(True),
        _not_blocked(user_id),
    ]
    if kind == "incoming":
        filters.append(Friendship.requested_by_id != user_id)
    elif kind == "outgoing":
        filters.append(Friendship.requested_by_id == user_id)
    query = (
        select(Friendship, UserProfile)
        .join(UserProfile, UserProfile.user_id == peer_id)
        .join(User, User.id == UserProfile.user_id)
        .where(*filters)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.options(lazyload(UserProfile.location))
        .order_by(Friendship.created_at.desc(), Friendship.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return FriendshipPage(
        items=[_friendship_out(row, profile, user_id) for row, profile in rows], total=total
    )


def send_request(session: Session, user_id: UUID, target_id: UUID) -> FriendshipOut:
    if user_id == target_id:
        raise SocialError("Você não pode enviar um convite para si mesmo.", 422)
    target = _available_member(session, user_id, target_id)
    low, high = sorted((user_id, target_id))
    if _connection(session, user_id, target_id):
        raise SocialError("Já existe uma amizade ou solicitação entre vocês.")
    row = Friendship(
        user_low_id=low,
        user_high_id=high,
        requested_by_id=user_id,
        status="pending",
        accepted_at=None,
    )
    session.add(row)
    _commit(session)
    return _friendship_out(row, target, user_id)


def _owned_friendship(session: Session, user_id: UUID, friendship_id: UUID) -> Friendship:
    row = session.scalar(
        select(Friendship)
        .where(
            Friendship.id == friendship_id,
            or_(Friendship.user_low_id == user_id, Friendship.user_high_id == user_id),
        )
        .with_for_update()
    )
    if row is None:
        raise SocialError("Solicitação ou amizade não encontrada.", 404)
    return row


def accept_request(session: Session, user_id: UUID, friendship_id: UUID) -> FriendshipOut:
    row = _owned_friendship(session, user_id, friendship_id)
    if row.requested_by_id == user_id:
        raise SocialError("Somente o destinatário pode aceitar a solicitação.", 403)
    if row.status != "pending":
        raise SocialError("Esta solicitação já foi respondida.")
    peer_id = row.user_high_id if row.user_low_id == user_id else row.user_low_id
    peer = _available_member(session, user_id, peer_id)
    row.status = "accepted"
    row.accepted_at = utcnow()
    _commit(session)
    return _friendship_out(row, peer, user_id)


def remove_friendship(session: Session, user_id: UUID, friendship_id: UUID) -> None:
    row = _owned_friendship(session, user_id, friendship_id)
    session.delete(row)
    _commit(session)
