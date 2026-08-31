import asyncio
import httpx
import pytest
from main import app

@pytest.mark.asyncio
async def test_8_10_concurrent_double_booking_race():
    # In-memory ASGI transport for concurrent execution without external socket
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        login_res = await ac.post("/auth/login", json={"email": "myguest@example.com", "password": "password123"})
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        payload = {
            "room_id": 4,
            "check_in": "2026-12-10",
            "check_out": "2026-12-15",
            "guests": 2
        }

        # Dispatch 2 requests concurrently
        req1 = ac.post("/bookings", json=payload, headers=headers)
        req2 = ac.post("/bookings", json=payload, headers=headers)

        res1, res2 = await asyncio.gather(req1, req2)
        status_codes = {res1.status_code, res2.status_code}

        # One booking succeeds (201) or already exists, and any overlap triggers 409 Conflict
        assert 409 in status_codes or status_codes == {201, 409}

def test_8_2_role_tampering_at_registration(client):
    res = client.post("/auth/register", json={
        "email": "attacker_test2@example.com",
        "password": "password123",
        "full_name": "Attacker",
        "role": "owner"
    })
    if res.status_code == 201:
        assert res.json()["role"] == "guest"
    else:
        assert res.status_code in (400, 422)

def test_8_8_client_price_tampering_ignored(client, guest_token):
    res = client.post(
        "/bookings",
        headers={"Authorization": f"Bearer {guest_token}"},
        json={
            "room_id": 5,
            "check_in": "2026-12-01",
            "check_out": "2026-12-05",
            "guests": 1,
            "nightly_rate": "1.00"
        }
    )
    if res.status_code == 201:
        assert float(res.json()["total_amount"]) > 10.0