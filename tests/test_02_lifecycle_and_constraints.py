import uuid
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/kaveri")

def cleanup_test_room(room_id: int):
    """Clean up bookings on the test room so reruns never collide."""
    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute("""
            DELETE FROM reviews WHERE booking_id IN (SELECT booking_id FROM bookings WHERE room_id = %s);
            DELETE FROM payments WHERE booking_id IN (SELECT booking_id FROM bookings WHERE room_id = %s);
            DELETE FROM bookings WHERE room_id = %s;
        """, (room_id, room_id, room_id))
    conn.commit()
    conn.close()

def test_booking_lifecycle_state_machine(client, guest_token, owner_token):
    target_room_id = 8  # Suite in Coorg
    cleanup_test_room(target_room_id)

    check_in_str = "2026-10-05"
    check_out_str = "2026-10-09"
    overlap_in_str = "2026-10-07"
    overlap_out_str = "2026-10-11"

    # 1. Create initial booking
    booking_res = client.post(
        "/bookings",
        headers={"Authorization": f"Bearer {guest_token}"},
        json={
            "room_id": target_room_id,
            "check_in": check_in_str,
            "check_out": check_out_str,
            "guests": 2
        }
    )
    assert booking_res.status_code == 201, f"Create failed: {booking_res.text}"
    booking_id = booking_res.json()["id"]
    total_amount = booking_res.json()["total_amount"]
    assert booking_res.json()["status"] == "confirmed"

    # 2. GiST Double-Booking Collision Guard -> 409 Conflict
    dup_res = client.post(
        "/bookings",
        headers={"Authorization": f"Bearer {guest_token}"},
        json={
            "room_id": target_room_id,
            "check_in": overlap_in_str,
            "check_out": overlap_out_str,
            "guests": 2
        }
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "room_unavailable"

    # 3. Premature Review Guard (Status: confirmed) -> 403 Forbidden
    early_review = client.post(
        f"/bookings/{booking_id}/review",
        headers={"Authorization": f"Bearer {guest_token}"},
        json={"rating": 5, "comment": "Premature review"}
    )
    assert early_review.status_code == 403

    # 4. Record Idempotent Payment
    idem_key = str(uuid.uuid4())
    pay_res = client.post(
        f"/bookings/{booking_id}/payments",
        headers={"Authorization": f"Bearer {guest_token}", "Idempotency-Key": idem_key},
        json={"amount": total_amount, "method": "upi"}
    )
    assert pay_res.status_code in (200, 201)

    # 5. Check-In Transition: confirmed -> checked_in
    checkin_res = client.post(f"/bookings/{booking_id}/check-in", headers={"Authorization": f"Bearer {owner_token}"})
    assert checkin_res.status_code == 200
    assert checkin_res.json()["status"] == "checked_in"

    # 6. Check-Out Transition: checked_in -> checked_out
    checkout_res = client.post(f"/bookings/{booking_id}/check-out", headers={"Authorization": f"Bearer {owner_token}"})
    assert checkout_res.status_code == 200
    assert checkout_res.json()["status"] == "checked_out"

    # 7. Post-Checkout Review Submission -> 201 Created
    review_res = client.post(
        f"/bookings/{booking_id}/review",
        headers={"Authorization": f"Bearer {guest_token}"},
        json={"rating": 5, "comment": "Automated test stay review"}
    )
    assert review_res.status_code == 201

    # 8. Duplicate Review Guard -> 409 Conflict
    dup_review = client.post(
        f"/bookings/{booking_id}/review",
        headers={"Authorization": f"Bearer {guest_token}"},
        json={"rating": 4, "comment": "Second review attempt"}
    )
    assert dup_review.status_code == 409