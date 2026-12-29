import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.asyncio

# --- 1. HAPPY PATHS ---

async def test_web_signup_and_login_happy_path(client):
    signup_res = await client.post(
        "/signup",
        data={
            "username": "zeeshan",
            "email": "zeeshan@example.com",
            "password": "password123",
            "role": "member"
        }
    )
    assert signup_res.status_code == 302
    assert signup_res.headers["location"] == "/login"

    login_res = await client.post(
        "/login",
        data={
            "username": "zeeshan",
            "password": "password123"
        }
    )
    assert login_res.status_code == 302
    assert login_res.headers["location"] == "/"
    assert "access_token" in login_res.cookies

#  2. ERROR CASES

async def test_duplicate_signup_error(client):
    user_data = {
        "username": "zeeshan",
        "email": "zeeshan@example.com",
        "password": "password123"
    }
    await client.post("/signup", data=user_data)
    res = await client.post("/signup", data=user_data)
    assert res.status_code == 200
    assert "already exists" in res.text

async def test_wrong_password_login_error(client):
    await client.post(
        "/signup",
        data={
            "username": "zeeshan",
            "email": "zeeshan@example.com",
            "password": "password123"
        }
    )
    res = await client.post(
        "/login",
        data={
            "username": "zeeshan",
            "password": "wrongpassword"
        }
    )
    assert res.status_code == 200
    assert "Wrong username ya password" in res.text

async def test_unauthorized_api_access_401(client):
    res = await client.get("/api/v1/workspaces/")
    assert res.status_code == 401
