import base64
from uuid import UUID

from src.social.models import UserProfile


def default_profile(user_id: UUID) -> UserProfile:
    username = "u_" + base64.b32encode(user_id.bytes).decode("ascii").rstrip("=").lower()
    return UserProfile(
        user_id=user_id,
        username=username,
        display_name=f"Membro {username[-6:]}",
        is_private=True,
    )
