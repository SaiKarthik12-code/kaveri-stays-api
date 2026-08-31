import pytest
from fastapi.testclient import TestClient
from main import app

@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c

@pytest.fixture(scope="session")
def guest_token(client):
    res = client.post("/auth/login", json={"email": "myguest@example.com", "password": "password123"})
    assert res.status_code == 200, f"Guest login failed: {res.text}"
    return res.json()["access_token"]

@pytest.fixture(scope="session")
def staff_coorg_token(client):
    res = client.post("/auth/login", json={"email": "staff.coorg@kaveristays.com", "password": "password123"})
    assert res.status_code == 200, f"Staff login failed: {res.text}"
    return res.json()["access_token"]

@pytest.fixture(scope="session")
def manager_coorg_token(client):
    res = client.post("/auth/login", json={"email": "manager.coorg@kaveristays.com", "password": "password123"})
    assert res.status_code == 200, f"Manager login failed: {res.text}"
    return res.json()["access_token"]

@pytest.fixture(scope="session")
def owner_token(client):
    res = client.post("/auth/login", json={"email": "owner@kaveristays.com", "password": "password123"})
    assert res.status_code == 200, f"Owner login failed: {res.text}"
    return res.json()["access_token"]