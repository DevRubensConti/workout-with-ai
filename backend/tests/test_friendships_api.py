from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.auth.models import User
from src.auth.utils import create_access_token
from src.social.models import Friendship, UserBlock, UserProfile
from src.social.profiles import default_profile
from src.workouts.exercises.models import Exercise


@pytest.fixture()
def members(session_factory):
    with session_factory() as session, session.begin():
        users = {}
        for username, private in (("ana", True), ("bruno", False), ("carla", True)):
            user = User(
                name=f"Nome privado {username}",
                email=f"{username}@example.com",
                password_hash="unused",
            )
            session.add(user)
            session.flush()
            profile = default_profile(user.id)
            profile.username = username
            profile.display_name = username.capitalize()
            profile.is_private = private
            session.add(profile)
            users[username] = user.id
        return users


def auth(user_id):
    token = create_access_token(data={"sub": str(user_id), "role": "user"})
    return {"Authorization": f"Bearer {token}"}


def send(client, sender, target):
    return client.post("/social/friendships", headers=auth(sender), json={"user_id": str(target)})


def test_social_endpoints_require_login(client):
    assert client.get("/social/profile").status_code == 401
    assert client.get("/social/members").status_code == 401
    assert client.get("/social/members/ana").status_code == 401
    assert client.get("/social/members/ana/plans").status_code == 401
    assert client.get("/social/friendships").status_code == 401
    assert client.post("/social/friendships", json={}).status_code == 401


def test_registration_creates_private_social_profile_without_account_details(client):
    response = client.post(
        "/auth/register",
        json={"name": "Nome do cadastro", "email": "new@example.com", "password": "segura-123456"},
    )
    assert response.status_code == 201
    profile = client.get("/social/profile")
    assert profile.status_code == 200
    assert profile.json()["user_id"] == response.json()["id"]
    assert profile.json()["is_private"] is True
    assert profile.json()["display_name"] != "Nome do cadastro"
    assert "email" not in profile.json()
    assert 3 <= len(profile.json()["username"]) <= 30


def test_profile_edit_normalizes_handle_and_checks_uniqueness(client, members):
    body = {"username": "  ANA_NOVA  ", "display_name": " Ana nova ", "is_private": False}
    response = client.put("/social/profile", headers=auth(members["ana"]), json=body)
    assert response.status_code == 200
    assert response.json()["username"] == "ana_nova"
    assert response.json()["display_name"] == "Ana nova"
    assert response.json()["is_private"] is False
    assert (
        client.put(
            "/social/profile",
            headers=auth(members["carla"]),
            json={**body, "username": "ana_nova"},
        ).status_code
        == 409
    )
    assert (
        client.put(
            "/social/profile",
            headers=auth(members["ana"]),
            json={**body, "username": "invalid handle!"},
        ).status_code
        == 422
    )


def test_search_discovers_headers_for_public_and_private_profiles(client, members):
    headers = auth(members["carla"])
    result = client.get("/social/members", headers=headers).json()
    assert [row["username"] for row in result["items"]] == ["ana", "bruno"]
    assert client.get("/social/members?q=an", headers=headers).json()["total"] == 1
    exact = client.get("/social/members?q=@ANA", headers=headers).json()
    assert exact["total"] == 1
    assert exact["items"][0]["username"] == "ana"
    assert exact["items"][0]["friendship_status"] == "none"
    assert set(exact["items"][0]) == {
        "user_id",
        "username",
        "display_name",
        "is_private",
        "friendship_id",
        "friendship_status",
    }
    assert client.get("/social/members?q=%", headers=headers).json()["total"] == 0
    assert client.get("/social/members?q=carla", headers=headers).json()["total"] == 0
    paged = client.get("/social/members?limit=1&offset=1", headers=headers).json()
    assert paged["total"] == 2
    assert [row["username"] for row in paged["items"]] == ["bruno"]


def test_private_request_needs_recipient_approval_and_becomes_mutual(client, members):
    ana, bruno, carla = (members[name] for name in ("ana", "bruno", "carla"))
    response = send(client, bruno, ana)
    assert response.status_code == 201
    request = response.json()
    assert request["status"] == "pending"
    assert request["accepted_at"] is None
    friendship_id = request["id"]
    assert send(client, bruno, ana).status_code == 409
    assert send(client, ana, bruno).status_code == 409
    assert (
        client.get("/social/friendships?kind=incoming", headers=auth(ana)).json()["items"][0][
            "member"
        ]["username"]
        == "bruno"
    )
    assert client.get("/social/friendships?kind=outgoing", headers=auth(bruno)).json()["total"] == 1
    assert (
        client.post(f"/social/friendships/{friendship_id}/accept", headers=auth(bruno)).status_code
        == 403
    )
    assert (
        client.post(f"/social/friendships/{friendship_id}/accept", headers=auth(carla)).status_code
        == 404
    )
    assert (
        client.delete(f"/social/friendships/{friendship_id}", headers=auth(carla)).status_code
        == 404
    )

    accepted = client.post(f"/social/friendships/{friendship_id}/accept", headers=auth(ana))
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["accepted_at"] is not None
    for user in (ana, bruno):
        friends = client.get("/social/friendships?kind=friends", headers=auth(user)).json()
        assert friends["total"] == 1
        assert friends["items"][0]["id"] == friendship_id
    assert client.get("/social/friendships?kind=incoming", headers=auth(ana)).json()["total"] == 0
    assert (
        client.post(f"/social/friendships/{friendship_id}/accept", headers=auth(ana)).status_code
        == 409
    )
    assert (
        client.delete(f"/social/friendships/{friendship_id}", headers=auth(ana)).status_code == 204
    )
    assert client.get("/social/friendships", headers=auth(bruno)).json()["total"] == 0


def test_public_member_also_requires_explicit_approval(client, members):
    response = send(client, members["ana"], members["bruno"])
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert response.json()["accepted_at"] is None
    for name in ("ana", "bruno"):
        assert (
            client.get("/social/friendships?kind=friends", headers=auth(members[name])).json()[
                "total"
            ]
            == 0
        )
    result = client.get("/social/members?q=bruno", headers=auth(members["ana"])).json()
    assert result["items"][0]["friendship_status"] == "outgoing"
    accepted = client.post(
        f"/social/friendships/{response.json()['id']}/accept", headers=auth(members["bruno"])
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"


@pytest.mark.parametrize("removed_by", ["ana", "bruno"])
def test_recipient_can_decline_and_sender_can_cancel(client, members, removed_by):
    request = send(client, members["bruno"], members["ana"]).json()
    assert (
        client.delete(
            f"/social/friendships/{request['id']}", headers=auth(members[removed_by])
        ).status_code
        == 204
    )
    assert send(client, members["bruno"], members["ana"]).status_code == 201


def test_privacy_change_does_not_accept_old_or_new_requests(client, members):
    old_request = send(client, members["bruno"], members["ana"]).json()
    updated = client.put(
        "/social/profile",
        headers=auth(members["ana"]),
        json={"username": "ana", "display_name": "Ana", "is_private": False},
    )
    assert updated.status_code == 200
    assert (
        client.get("/social/friendships?kind=incoming", headers=auth(members["ana"])).json()[
            "items"
        ][0]["id"]
        == old_request["id"]
    )
    assert send(client, members["carla"], members["ana"]).json()["status"] == "pending"


@pytest.mark.parametrize("reverse", [False, True])
def test_blocks_prevent_discovery_sending_and_accepting(client, session_factory, members, reverse):
    ana, bruno = members["ana"], members["bruno"]
    request = send(client, bruno, ana).json()
    with session_factory() as session, session.begin():
        session.add(
            UserBlock(blocker_id=bruno if reverse else ana, blocked_id=ana if reverse else bruno)
        )
    assert client.get("/social/members?q=ana", headers=auth(bruno)).json()["total"] == 0
    assert client.get("/social/members?q=bruno", headers=auth(ana)).json()["total"] == 0
    assert send(client, ana, bruno).status_code == 404
    assert client.get("/social/members/ana", headers=auth(bruno)).status_code == 404
    assert client.get("/social/members/bruno/plans", headers=auth(ana)).status_code == 404
    assert (
        client.post(f"/social/friendships/{request['id']}/accept", headers=auth(ana)).status_code
        == 404
    )
    assert client.get("/social/friendships?kind=incoming", headers=auth(ana)).json()["total"] == 0


def test_self_requests_and_inactive_members_rejected(client, session_factory, members):
    assert send(client, members["ana"], members["ana"]).status_code == 422
    with session_factory() as session, session.begin():
        session.get(User, members["bruno"]).is_active = False
    assert client.get("/social/members?q=bruno", headers=auth(members["ana"])).json()["total"] == 0
    assert send(client, members["ana"], members["bruno"]).status_code == 404
    assert client.get("/social/members/bruno", headers=auth(members["ana"])).status_code == 404


def test_bio_edit_is_validated_and_preserved_when_omitted(client, members):
    headers = auth(members["ana"])
    body = {"username": "ana", "display_name": "Ana", "is_private": True, "bio": "  Minha bio  "}
    updated = client.put("/social/profile", headers=headers, json=body)
    assert updated.status_code == 200
    assert updated.json()["bio"] == "Minha bio"
    assert client.get("/social/profile", headers=headers).json()["bio"] == "Minha bio"
    assert (
        client.put("/social/profile", headers=headers, json={**body, "bio": "a" * 301}).status_code
        == 422
    )
    del body["bio"]
    assert client.put("/social/profile", headers=headers, json=body).json()["bio"] == "Minha bio"
    assert (
        client.put("/social/profile", headers=headers, json={**body, "bio": " "}).json()["bio"]
        is None
    )


def test_profile_content_visibility_tracks_friendship_and_privacy(client, session_factory, members):
    ana, bruno = members["ana"], members["bruno"]
    with session_factory() as session, session.begin():
        for user_id in (ana, bruno):
            profile = session.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
            profile.bio = "Bio social"
    owner = client.get("/social/members/ana", headers=auth(ana)).json()
    assert owner["is_self"] is True
    assert owner["can_view_content"] is True
    assert owner["bio"] == "Bio social"

    def ana_profile():
        response = client.get("/social/members/ANA", headers=auth(bruno))
        assert response.status_code == 200
        return response.json()

    hidden = ana_profile()
    assert hidden["username"] == "ana"
    assert hidden["can_view_content"] is False
    assert hidden["bio"] is None
    assert hidden["published_plan_count"] is None
    assert hidden["friend_count"] == 0
    assert "email" not in hidden and "location" not in hidden
    public = client.get("/social/members/bruno", headers=auth(ana)).json()
    assert public["can_view_content"] is True and public["bio"] == "Bio social"
    request = send(client, bruno, ana).json()
    assert ana_profile()["bio"] is None
    assert (
        client.post(f"/social/friendships/{request['id']}/accept", headers=auth(ana)).status_code
        == 200
    )
    accepted = ana_profile()
    assert accepted["friendship_status"] == "friends"
    assert accepted["can_view_content"] is True and accepted["bio"] == "Bio social"
    assert accepted["friend_count"] == 1
    unrelated = client.get("/social/members/ana", headers=auth(members["carla"])).json()
    assert unrelated["can_view_content"] is False
    assert unrelated["bio"] is None
    assert (
        client.delete(f"/social/friendships/{request['id']}", headers=auth(bruno)).status_code
        == 204
    )
    assert ana_profile()["bio"] is None
    body = {"username": "ana", "display_name": "Ana", "is_private": False}
    assert client.put("/social/profile", headers=auth(ana), json=body).status_code == 200
    assert ana_profile()["bio"] == "Bio social"
    assert (
        client.put(
            "/social/profile", headers=auth(ana), json={**body, "is_private": True}
        ).status_code
        == 200
    )
    assert ana_profile()["can_view_content"] is False
    assert client.get("/social/members/does_not_exist", headers=auth(ana)).status_code == 404


def test_profile_grid_is_gated_but_workout_publication_is_independent(
    client, session_factory, members
):
    ana, bruno = members["ana"], members["bruno"]
    with session_factory() as session, session.begin():
        exercise = Exercise(name="Supino", muscle_group="chest")
        session.add(exercise)
        session.flush()
        exercise_id = str(exercise.id)
    published = []
    unpublished = None
    for owner, name, publish in (
        (ana, "Publicado A", True),
        (ana, "Publicado B", True),
        (ana, "Treino privado", False),
        (bruno, "Outro autor", True),
    ):
        response = client.post(
            "/workouts",
            headers=auth(owner),
            json={
                "name": name,
                "description": "Notas pessoais que nao devem aparecer",
                "days": [
                    {
                        "name": "A",
                        "exercises": [
                            {
                                "exercise_id": exercise_id,
                                "sets": 3,
                                "reps_min": 8,
                                "target_weight_kg": 40,
                            }
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 201
        plan_id = response.json()["id"]
        if publish:
            assert (
                client.patch(
                    f"/workouts/{plan_id}/publication",
                    headers=auth(owner),
                    json={"is_public": True},
                ).status_code
                == 200
            )
            if owner == ana:
                published.append(plan_id)
        else:
            unpublished = plan_id
    headers = auth(bruno)
    assert client.get("/social/members/ana/plans", headers=headers).status_code == 403
    assert client.get("/social/members/ana/plans", headers=auth(ana)).json()["total"] == 2
    assert client.get("/workouts/community", headers=headers).json()["total"] == 3
    assert client.get(f"/workouts/community/{published[0]}", headers=headers).status_code == 200
    assert client.get(f"/workouts/community/{unpublished}", headers=headers).status_code == 404
    request = send(client, bruno, ana).json()
    assert client.get("/social/members/ana/plans", headers=headers).status_code == 403
    assert (
        client.post(f"/social/friendships/{request['id']}/accept", headers=auth(ana)).status_code
        == 200
    )
    profile = client.get("/social/members/ana", headers=headers).json()
    assert profile["published_plan_count"] == 2
    assert (
        client.get("/social/members/ana/plans", headers=auth(members["carla"])).status_code == 403
    )
    page = client.get("/social/members/ana/plans?limit=1&offset=1", headers=headers).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert page["items"][0]["id"] in published
    assert "description" not in page["items"][0]
    assert "ai_metadata" not in page["items"][0]
    assert client.get("/social/members/bruno/plans", headers=auth(ana)).json()["total"] == 1
    assert client.delete(f"/social/friendships/{request['id']}", headers=headers).status_code == 204
    assert client.get("/social/members/ana/plans", headers=headers).status_code == 403
    assert client.get(f"/workouts/community/{published[0]}", headers=headers).status_code == 200
    assert (
        client.post(f"/workouts/community/{published[0]}/copy", headers=headers).status_code == 201
    )


def test_database_rejects_reversed_or_duplicate_friendships(client, session_factory, members):
    send(client, members["bruno"], members["ana"])
    low, high = sorted((members["ana"], members["bruno"]))
    with session_factory() as session:
        original = session.scalar(select(Friendship))
        assert original.user_low_id == low and original.user_high_id == high
        session.add(Friendship(user_low_id=low, user_high_id=high, requested_by_id=low))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(Friendship(user_low_id=high, user_high_id=low, requested_by_id=low))
        with pytest.raises(IntegrityError):
            session.commit()


def test_deleting_member_cascades_friendship(client, session_factory, members):
    created = send(client, members["ana"], members["bruno"]).json()
    with session_factory() as session, session.begin():
        session.delete(session.get(User, members["bruno"]))
    with session_factory() as session:
        assert session.get(Friendship, UUID(created["id"])) is None
