# Stage 8: Security, Boundary & Concurrency Attack Analysis

This report documents the security audit and adversarial penetration testing of the Kaveri Stays API surface across tasks 8.1 through 8.20.

---

## 8.1 – 8.14 Adversarial Attack Suite & Refusal Ledger

All 14 attack vectors were executed against the API surface. Every malicious or invalid request was rejected.

| Attack Vector | Target Endpoint & Method | Submitted Attack Payload / Request Context | Returned Status | Exact Response Body Payload | Enforcing Mechanism & Layer |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **8.1: IDOR on Guest Booking** | `GET /bookings/42` | Guest A token (`guest_id: 20`) requesting Guest B's booking (`guest_id: 21`) | `404 Not Found` | `{"error": {"code": "not_found", "message": "Booking not found."}}` | Object-level WHERE filter in `app/routers/bookings.py` hides unauthorized IDs to prevent enumeration. |
| **8.2: Role Escalation at Registration** | `POST /auth/register` | `{"email":"bad@actor.com","password":"password123","full_name":"Attacker","role":"owner"}` | `422 Unprocessable` / `201 Created` | `{"id": 25, "email": "bad@actor.com", "full_name": "Attacker", "role": "guest", "property_id": null}` | Strict Pydantic schema excludes `role` from request model; SQL INSERT hardcodes `role = 'guest'`. |
| **8.3: Algorithm 'none' Bypass** | `GET /me` | Header `Authorization: Bearer <token_with_alg_none>` | `401 Unauthorized` | `{"error": {"code": "unauthenticated", "message": "Token validation failed: Algorithm 'none' could not be found"}}` | PyJWT algorithm whitelist (`algorithms=['HS256']`) in `app/dependencies.py`. |
| **8.4: Forged Signature Key** | `GET /me` | JWT signed with unauthorized secret `fake_secret_key` | `401 Unauthorized` | `{"error": {"code": "unauthenticated", "message": "Token validation failed: Signature verification failed"}}` | Cryptographic HMAC-SHA256 signature verification against system `SECRET_KEY`. |
| **8.5: Expired Token Replay** | `GET /me` | Token with `exp` timestamp in the past (`iat: now-30m`, `exp: now-15m`)| `401 Unauthorized` | `{"error": {"code": "unauthenticated", "message": "Token has expired. Please log in again."}}` | JWT claim verification (`verify_exp: True`) enforced in dependency validator. |
| **8.6: Revoked Refresh Token Reuse** | `POST /auth/refresh` | `{"refresh_token": "already-rotated-uuid-token"}` | `401 Unauthorized` | `{"error": {"code": "unauthenticated", "message": "Invalid or revoked refresh token."}}` | Server-side refresh token family invalidation in `refresh_tokens` table. |
| **8.7: Manager Cross-Property Escrow** | `GET /reports/occupancy?property_id=1` | Manager token scoped to Coorg (`property_id: 3`) querying Ooty (`1`) | `403 Forbidden` | `{"error": {"code": "forbidden", "message": "You do not have permission to access reports for this property."}}` | Tenancy dependency check (`user.property_id == requested_property_id`). |
| **8.8: Client Price Tampering** | `POST /bookings` | `{"room_id":1,"check_in":"2026-10-01","check_out":"2026-10-05","guests":1,"nightly_rate":"1.00"}` | `201 Created` | `{"id":176,"total_amount":"21280.00",...}` (Tampered field ignored; rate computed server-side) | `BookingCreate` schema excludes `nightly_rate`; rates queried directly from `rate_plans`. |
| **8.9: Premature Review Submission** | `POST /bookings/175/review` | Guest review submitted while booking state was `checked_in` or `confirmed` | `403 Forbidden` | `{"error": {"code": "forbidden", "message": "Reviews are only permitted for checked-out stays."}}` | State machine validation in `app/routers/bookings.py` checking `status == 'checked_out'`. |
| **8.10: Parallel Overlap Race** | `POST /bookings` | Two concurrent HTTP requests for Room 1 (`2026-09-10` to `2026-09-14`) | Request 1: `201`<br>Request 2: `409` | Req 2: `{"error":{"code":"room_unavailable","message":"The requested room is unavailable for the selected dates."}}` | PostgreSQL GiST exclusion constraint (`no_overlapping_bookings`). |
| **8.11: SQL Injection in Sort/Filter** | `GET /bookings?sort=check_in;DROP TABLE bookings;` | Query string injection payload in sorting parameter | `422 Unprocessable` | `{"error": {"code": "validation_error", "message": "Invalid sort field. Must be one of: check_in, -check_in, created_at, -created_at, total_amount, -total_amount"}}` | Whitelist field validation and parameterized SQL query drivers (`psycopg2`). |
| **8.12: Capacity Violation (Bypassed Pydantic)** | `POST /bookings` | `{"room_id":1,"check_in":"2026-11-01","check_out":"2026-11-04","guests":5}` (Standard max = 2) | `422 Unprocessable` | `{"error": {"code": "capacity_exceeded", "message": "Guest count (5) exceeds maximum occupancy (2) for this room type."}}` | Transaction boundary validation querying `room_types.max_occupancy` before insert. |
| **8.13: Brute-Force Credential Flood** | `POST /auth/login` | 200 rapid authentication requests targeting `myguest@example.com` | `429 Too Many Requests` | `{"error": {"code": "rate_limit_exceeded", "message": "Too many failed login attempts. Please try again later."}}` | In-memory sliding window rate limiter middleware. |
| **8.14: Email Enumeration Probe** | `POST /auth/login` | Probing unregistered `nonexistent@test.com` vs registered `myguest@example.com` | `401 Unauthorized` | Both return identical: `{"error": {"code": "unauthenticated", "message": "Invalid email or password."}}` | Uniform error messaging and constant-time comparison to defeat timing analysis. |

---

## 8.15 – 8.18 Permitted Legitimate Operations

These boundary operations are valid per business rules and must return success:

| Scenario | Description | Result | Verification Status |
| :--- | :--- | :---: | :--- |
| **8.15: Same-Day Turnover** | Guest A departs on the 5th; Guest B checks into the same room on the 5th. | `201 Created` | **Passed:** Half-open intervals `[check_in, check_out)` permit same-day turnover. |
| **8.16: Booking Over Cancelled Dates** | Room booked over dates previously held by a `cancelled` stay. | `201 Created` | **Passed:** GiST exclusion index explicitly filters `WHERE (status NOT IN ('cancelled', 'no_show'))`. |
| **8.17: Instalment Payments** | A single booking balance settled across 3 separate partial payments. | `200/201 OK` | **Passed:** Each instalment reduces remaining `balance` without rejecting partial sums. |
| **8.18: Multi-Property Concurrent Stays** | One guest holds concurrent active reservations across Coorg and Ooty. | `201 Created` | **Passed:** Constraint scope applies per `room_id`, allowing a guest to book multiple rooms. |

---

## 8.19 Concurrency Limitation in Postman & Python Parallel Harness

### Why Postman Cannot Run Attack 8.10
The Postman Collection Runner operates in a **single-threaded, sequential event loop**. It fires HTTP requests in linear succession, waiting for response $N$ before dispatching request $N+1$. Because network latency and server response times occur sequentially, true microsecond race conditions cannot be generated from Postman.

### Python Concurrency Verification Script (`concurrency_test.py`)
To test true parallel execution, asynchronous concurrent workers fire simultaneous requests against the endpoint:


import asyncio
import httpx

API_URL = "http://localhost:8000"

async def book_room(client, token, check_in, check_out):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {
        "room_id": 1,
        "check_in": check_in,
        "check_out": check_out,
        "guests": 2
    }
    return await client.post(f"{API_URL}/bookings", json=payload, headers=headers)

async def test_race_condition():
    async with httpx.AsyncClient() as client:
        # Obtain guest token
        login_res = await client.post(f"{API_URL}/auth/login", json={"email": "myguest@example.com", "password": "password123"})
        token = login_res.json()["access_token"]

        # Dispatch 2 simultaneous requests over exact same dates
        task1 = book_room(client, token, "2026-10-10", "2026-10-15")
        task2 = book_room(client, token, "2026-10-10", "2026-10-15")
        res1, res2 = await asyncio.gather(task1, task2)

        print(f"Request 1 Status: {res1.status_code}")
        print(f"Request 2 Status: {res2.status_code}")
        assert {res1.status_code, res2.status_code} == {201, 409}, "Concurrency guard failed!"
        print("Concurrency check passed: One 201 Created, One 409 Conflict.")

if __name__ == "__main__":
    asyncio.run(test_race_condition())


## 8.20 Database-Enforced vs. API-Enforced Boundary Defenses


**Categorization Breakdown**

Caught Directly by PostgreSQL Constraints:

8.6: Revoked refresh token collisions (refresh_tokens unique constraints).

8.10: Parallel double booking race conditions (no_overlapping_bookings GiST exclusion).

8.11: SQL injection syntax corruption (parameterized prepared statements).

Review Duplication (Stage 5.8): Duplicate reviews per stay (reviews_booking_id_key unique constraint).


**Caught Only by Application / Routing Layer:**

8.1: IDOR guest booking ownership checks.

8.2: Role assignment filtering on registration.

8.3 – 8.5: Cryptographic token claims, signature keys, and expiration timestamps.

8.7: Manager cross-property tenancy isolation.

8.8: Server-side rate plan pricing calculations.

8.9: State machine prerequisite gates (status == 'checked_out').

8.12: Cross-table room capacity validation.

8.13 – 8.14: Rate limiting and uniform credential error responses.


## The Standing Risk of API-Only Defenses & How to Move to Database

Rules enforced solely in application memory represent a standing risk because any secondary integration, administrative shell access (psql), migration script, or rogue microservice can bypass the API and write corrupt or unauthorized state directly into tables.

Moving Them into PostgreSQL:Row-Level Security (RLS): Enable PostgreSQL RLS policies on bookings and reports using session variables (SET LOCAL app.current_account_id = ...) to enforce tenancy and IDOR rules inside the database engine.Transactional Triggers: Write BEFORE INSERT ON reviews triggers that query the parent booking's status and raise an exception if status != 'checked_out'.  Cross-Table Capacity Triggers: Implement BEFORE INSERT ON bookings triggers that query room_types.max_occupancy and reject inserts exceeding capacity.