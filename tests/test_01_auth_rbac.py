def test_unauthenticated_requests_rejected(client):
    res = client.get("/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthenticated"

def test_guest_me_profile(client, guest_token):
    res = client.get("/me", headers={"Authorization": f"Bearer {guest_token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["role"] == "guest"
    assert data["email"] == "myguest@example.com"
    assert "password_hash" not in data

def test_manager_property_scoping(client, manager_coorg_token):
    # Determine the manager's assigned property ID from /me
    me_res = client.get("/me", headers={"Authorization": f"Bearer {manager_coorg_token}"})
    assert me_res.status_code == 200
    mgr_prop = me_res.json().get("property_id")

    # Own property -> 200 OK
    res_own = client.get(f"/properties/{mgr_prop}/rooms", headers={"Authorization": f"Bearer {manager_coorg_token}"})
    assert res_own.status_code == 200

    # Cross property (different ID) -> 403 Forbidden
    other_prop = 2 if mgr_prop != 2 else 1
    res_other = client.get(f"/properties/{other_prop}/rooms", headers={"Authorization": f"Bearer {manager_coorg_token}"})
    assert res_other.status_code == 403
    assert res_other.json()["error"]["code"] == "forbidden"

def test_owner_cross_property_revenue(client, manager_coorg_token, owner_token):
    res_mgr = client.get("/reports/revenue?from=2026-01-01&to=2026-12-31", headers={"Authorization": f"Bearer {manager_coorg_token}"})
    assert res_mgr.status_code == 403

    res_owner = client.get("/reports/revenue?from=2026-01-01&to=2026-12-31", headers={"Authorization": f"Bearer {owner_token}"})
    assert res_owner.status_code == 200
    assert "items" in res_owner.json()