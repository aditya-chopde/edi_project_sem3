import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.database import get_session
from app.routers import auth, chats


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override_session():
        with Session(engine) as session:
            yield session

    app = FastAPI()
    app.include_router(auth.router)
    app.include_router(chats.router)
    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def register(client: TestClient, username: str) -> str:
    response = client.post(
        "/api/auth/register",
        json={"username": username, "password": "valid-password-123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_registration_login_and_password_hashing(client: TestClient):
    registration = client.post(
        "/api/auth/register",
        json={"username": "Researcher_1", "password": "valid-password-123"},
    )
    assert registration.status_code == 201
    token = registration.json()["access_token"]
    assert registration.json()["user"]["username"] == "researcher_1"

    session_generator = client.app.dependency_overrides[get_session]()
    session = next(session_generator)
    try:
        from app.models import User

        user = session.get(User, registration.json()["user"]["id"])
        assert user is not None
        assert user.password_hash != "valid-password-123"
        assert user.password_hash.startswith("scrypt$")
    finally:
        session_generator.close()

    login = client.post(
        "/api/auth/login",
        json={"username": "RESEARCHER_1", "password": "valid-password-123"},
    )
    assert login.status_code == 200
    assert client.get(
        "/api/auth/me", headers=auth_header(token)
    ).json()["username"] == "researcher_1"

    assert client.post(
        "/api/auth/login",
        json={"username": "researcher_1", "password": "incorrect-password"},
    ).status_code == 401
    assert client.post(
        "/api/auth/register",
        json={"username": "researcher_1", "password": "another-password-123"},
    ).status_code == 409
    assert client.post(
        "/api/auth/register",
        json={"username": "bad", "password": "short"},
    ).status_code == 422


def test_chats_are_persistent_and_private_to_each_user(client: TestClient):
    owner_token = register(client, "owner")
    other_token = register(client, "other")
    payload = {
        "title": "Arjuna research",
        "pinned": True,
        "saved": False,
        "timestamp": 1_800_000_000_000,
        "messages": [
            {
                "id": "message-1",
                "conversationId": "chat-1",
                "role": "user",
                "content": "Who was Arjuna's wife?",
                "timestamp": 1_800_000_000_001,
                "status": "completed",
                "sources": [],
                "language": "English",
            },
            {
                "id": "message-2",
                "conversationId": "chat-1",
                "role": "assistant",
                "content": "The source identifies Subhadra.",
                "timestamp": 1_800_000_000_002,
                "status": "completed",
                "sources": [],
                "language": "English",
            },
        ],
    }

    saved = client.put(
        "/api/chats/chat-1", json=payload, headers=auth_header(owner_token)
    )
    assert saved.status_code == 200
    assert saved.json()["messages"][0]["content"] == "Who was Arjuna's wife?"
    assert client.get(
        "/api/chats", headers=auth_header(owner_token)
    ).json()[0]["id"] == "chat-1"
    assert client.get("/api/chats", headers=auth_header(other_token)).json() == []
    assert client.get("/api/chats").status_code == 401
    assert client.put(
        "/api/chats/chat-1", json=payload, headers=auth_header(other_token)
    ).status_code == 404
    assert client.delete(
        "/api/chats/chat-1", headers=auth_header(other_token)
    ).status_code == 404

    updated = {**payload, "title": "Updated title"}
    assert client.put(
        "/api/chats/chat-1", json=updated, headers=auth_header(owner_token)
    ).json()["title"] == "Updated title"

    assert client.post(
        "/api/auth/logout", headers=auth_header(owner_token)
    ).status_code == 204
    assert client.get("/api/chats", headers=auth_header(owner_token)).status_code == 401
