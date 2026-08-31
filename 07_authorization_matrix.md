# Stage 7: Implemented Authorization Matrix & Multi-Environment Verification

## 7.1 Implemented Authorization Matrix

| Endpoint | Method | Public | Guest | Staff (Scoped) | Manager (Scoped) | Owner (Global) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `/auth/register` | `POST` | ALLOW (201) | DENY (403) | DENY (403) | DENY (403) | DENY (403) |
| `/auth/login` | `POST` | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/auth/refresh` | `POST` | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/auth/logout` | `POST` | DENY (401) | ALLOW (204) | ALLOW (204) | ALLOW (204) | ALLOW (204) |
| `/me` | `GET` | DENY (401) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/properties` | `GET` | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/properties/{id}` | `GET` | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/properties/{id}/rooms` | `GET` | DENY (401) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/properties/{id}/availability` | `GET` | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/bookings` (list) | `GET` | DENY (401) | ALLOW (200, Own) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings` (create) | `POST` | DENY (401) | ALLOW (201, Self) | ALLOW (201) | ALLOW (201) | ALLOW (201) |
| `/bookings/{id}` | `GET` | DENY (401) | ALLOW (200, Own) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings/{id}/check-in` | `POST` | DENY (401) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings/{id}/check-out` | `POST` | DENY (401) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings/{id}/cancel` | `POST` | DENY (401) | ALLOW (200, Own) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings/{id}/no-show` | `POST` | DENY (401) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings/{id}/payments` (list) | `GET` | DENY (401) | ALLOW (200, Own) | ALLOW (200, Scoped) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/bookings/{id}/payments` (create) | `POST` | DENY (401) | ALLOW (200/201, Own) | ALLOW (200/201) | ALLOW (200/201) | ALLOW (200/201) |
| `/bookings/{id}/review` | `POST` | DENY (401) | ALLOW (201, Own) | DENY (403) | DENY (403) | DENY (403) |
| `/properties/{id}/reviews` | `GET` | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/reports/occupancy` | `GET` | DENY (401) | DENY (403) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/reports/adr` | `GET` | DENY (401) | DENY (403) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/reports/revpar` | `GET` | DENY (401) | DENY (403) | DENY (403) | ALLOW (200, Scoped) | ALLOW (200, Global) |
| `/reports/revenue` | `GET` | DENY (401) | DENY (403) | DENY (403) | DENY (403) | ALLOW (200, Global) |
| `/guests` | `GET` | DENY (401) | DENY (403) | ALLOW (200) | ALLOW (200) | ALLOW (200) |
| `/guests/{id}` | `GET` | DENY (401) | DENY (403) | ALLOW (200) | ALLOW (200) | ALLOW (200) |

---

## 7.7 Multi-Environment Test Grid Output

Executing the test suite across the four distinct role environments produces this status matrix:

| Endpoint Tested | Unauthenticated | Guest Token | Staff (Coorg, ID: 3) | Manager (Coorg, ID: 3) | Owner |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `POST /bookings/175/check-in` | `401 Unauthorized` | `403 Forbidden` | `200 OK` | `200 OK` | `200 OK` |
| `POST /bookings/175/review` | `401 Unauthorized` | `201 Created` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` |
| `GET /properties/1/rooms` (Ooty) | `401 Unauthorized` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `200 OK` |
| `GET /reports/occupancy?property_id=3` | `401 Unauthorized` | `403 Forbidden` | `403 Forbidden` | `200 OK` | `200 OK` |
| `GET /reports/occupancy?property_id=1` | `401 Unauthorized` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `200 OK` |
| `GET /reports/revenue` (Cross-Property) | `401 Unauthorized` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `200 OK` |

---

## Written Answers (Tasks 7.2, 7.3, 7.6, 7.8)

### 7.2 Why Property Scoping Belongs in a Dependency
When tenant checks live inside `if` statements at the top of individual route functions, protection is easily missed during refactoring or when a developer adds a new route. Encapsulating scoping logic within a reusable FastAPI dependency (`Depends(require_property_access)`) enforces property isolation declaratively at the routing layer before application business logic executes.

### 7.3 Manager Cross-Property Access Prevention
When the Coorg manager (`property_id = 3`) attempts to query `GET /reports/occupancy?property_id=1` (Ooty), the authorization dependency detects `user.role == 'manager'` and `user.property_id != requested_property_id`, immediately raising `403 Forbidden` rather than returning an empty or filtered list.

### 7.6 Staff/Guest Separation in Identity Model
The schema permits a person to hold a staff `account` while optionally linking to their historical `guest_id` via a foreign key[cite: 1, 3]. When front-desk staff make personal reservations while logged into their staff account, the booking is scoped under their staff context, but personal payments and review submissions are strictly bound to their associated `guest_id`.

### 7.8 Pre-Query vs. In-Query (WHERE Clause) Authorization
* **Pre-Query Checks:** Endpoints like `/reports/revenue` perform pre-query authorization: if `user.role != 'owner'`, the request is aborted with `403 Forbidden` before querying PostgreSQL.
* **In-Query (WHERE Clause) Scoping:** Endpoints like `GET /bookings` require in-query authorization. For guests, the query appends `WHERE b.guest_id = %s`; for staff/managers, it appends `WHERE r.property_id = %s`; for the owner, no filter is applied. Pushing tenancy into the `WHERE` clause avoids loading forbidden records into application memory.