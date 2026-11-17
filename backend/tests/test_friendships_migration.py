import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, func, select

from src.auth.models import User
from src.social.models import Friendship, UserProfile


def test_friendship_migration_backfills_profiles_and_preserves_existing_profiles(tmp_path):
    database = tmp_path / "friendship-migration.sqlite"
    url = f"sqlite:///{database}"
    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "DATABASE_URL": url, "ENVIRONMENT": "testing"}

    def migrate(*args):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=backend,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    migrate("upgrade", "0016")
    engine = create_engine(url)
    missing_id, existing_id = uuid4(), uuid4()
    with engine.begin() as connection:
        connection.execute(
            User.__table__.insert(),
            [
                {
                    "id": missing_id,
                    "name": "Nome privado",
                    "email": "missing@example.com",
                    "password_hash": "unused",
                },
                {
                    "id": existing_id,
                    "name": "Nome antigo",
                    "email": "existing@example.com",
                    "password_hash": "unused",
                },
            ],
        )
        connection.execute(
            UserProfile.__table__.insert().values(
                user_id=existing_id,
                username="perfil_antigo",
                display_name="Perfil antigo",
                is_private=False,
            )
        )

    migrate("upgrade", "head")
    with engine.connect() as connection:
        profiles = (
            connection.execute(select(UserProfile.__table__).order_by(UserProfile.username))
            .mappings()
            .all()
        )
        assert len(profiles) == 2
        by_user = {profile["user_id"]: profile for profile in profiles}
        assert by_user[missing_id]["is_private"] is True
        assert by_user[missing_id]["display_name"] != "Nome privado"
        assert len(by_user[missing_id]["username"]) <= 30
        assert by_user[existing_id]["username"] == "perfil_antigo"
        assert by_user[existing_id]["is_private"] is False
        assert connection.scalar(select(func.count()).select_from(Friendship)) == 0

    migrate("downgrade", "0016")
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(UserProfile)) == 2
    migrate("upgrade", "head")
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(UserProfile)) == 2
    engine.dispose()
