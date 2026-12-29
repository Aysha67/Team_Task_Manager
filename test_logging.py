import logging
import pytest
from httpx import AsyncClient, ASGITransport
from main import app

@pytest.mark.asyncio
async def test_failed_login_creates_warning_log(caplog):
    with caplog.at_level(logging.WARNING, logger="task_manager"):
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/login",
                data={"username": "wrong_user", "password": "wrongpassword"}
            )

    assert response.status_code == 200

    assert "Failed login attempt for username: 'wrong_user'" in caplog.text
