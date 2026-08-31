# Stage 3: Authorization Matrix & Endpoint Design Rationale

## 3.11 Full Authorization Matrix

| Endpoint | HTTP Method | Public | Guest | Staff (Scoped) | Manager (Scoped) | Owner (Global) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `/auth/register` | `POST` | ALLOW | DENY | DENY | DENY | DENY |
| `/auth/login` | `POST` | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW |
| `/auth/refresh` | `POST` | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW |
| `/auth/logout` | `POST` | DENY | ALLOW | ALLOW | ALLOW | ALLOW |
| `/me` | `GET` | DENY | ALLOW | ALLOW | ALLOW | ALLOW |
| `/properties` | `GET` | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW |
| `/properties/{id}` | `GET` | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW |
| `/properties/{id}/rooms` | `GET` | DENY | DENY | ALLOW | ALLOW | ALLOW |
| `/properties/{id}/availability` | `GET` | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW |
| `/bookings` (list) | `GET` | DENY | ALLOW (Own) | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings` (create) | `POST` | DENY | ALLOW (Self) | ALLOW (Any) | ALLOW (Any) | ALLOW (Any) |
| `/bookings/{id}` | `GET` | DENY | ALLOW (Own) | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/check-in` | `POST` | DENY | DENY | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/check-out` | `POST` | DENY | DENY | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/cancel` | `POST` | DENY | ALLOW (Own) | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/no-show` | `POST` | DENY | DENY | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/payments` (list) | `GET` | DENY | ALLOW (Own) | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/payments` (create) | `POST` | DENY | ALLOW (Own) | ALLOW (Property) | ALLOW (Property) | ALLOW (All) |
| `/bookings/{id}/review` | `POST` | DENY | ALLOW (Own) | DENY | DENY | DENY |
| `/properties/{id}/reviews` | `GET` | ALLOW | ALLOW | ALLOW | ALLOW | ALLOW |
| `/reports/occupancy` | `GET` | DENY | DENY | DENY | ALLOW (Property) | ALLOW (All) |
| `/reports/adr` | `GET` | DENY | DENY | DENY | ALLOW (Property) | ALLOW (All) |
| `/reports/revpar` | `GET` | DENY | DENY | DENY | ALLOW (Property) | ALLOW (All) |
| `/reports/revenue` | `GET` | DENY | DENY | DENY | DENY | ALLOW (All) |
| `/guests` | `GET` | DENY | DENY | ALLOW | ALLOW | ALLOW |
| `/guests/{id}` | `GET` | DENY | DENY | ALLOW | ALLOW | ALLOW |

---

## Written Design Decisions (Tasks 3.2 – 3.12)

* **3.2 Availability Design:** Implemented as `GET /properties/{id}/availability?from=YYYY-MM-DD&to=YYYY-MM-DD&room_type=...`. Boundary dates are half-open `[from, to)`, ensuring a room departing on `from` is returned as available.

* **3.3 Lifecycle Transitions (Action Endpoints vs. Single PATCH):** Discrete action sub-paths (`/check-in`, `/check-out`, `/cancel`, `/no-show`) are chosen over a generic `PATCH /bookings/{id}`. This isolates transition-specific role authorization (e.g., guests can call `/cancel` but never `/check-in`) directly in the router.

* **3.4 Idempotent Payments:** `POST /bookings/{id}/payments` enforces a mandatory `Idempotency-Key` UUID header. Replays with matching bodies return `200 OK` with the existing payment; replays with mismatched bodies return `409 Conflict`.

* **3.5 Reporting Tree Placement:** Metrics live under `/reports/{metric}?property_id=...`. Omission by a manager defaults to their assigned property; naming another property triggers `403 Forbidden`.

* **3.6 Pagination Standard:** Offset-based pagination with `limit` (max 100) and `offset` query parameters. Page 400 with no items returns `200 OK` and an empty array (`"items": []`), rather than `404`.

* **3.7 Empty Result Set Standard:** An empty collection query returns `200 OK` with `items: []`. `404 Not Found` is reserved exclusively for missing container resources (e.g., non-existent `property_id`).

* **3.8 401 vs. 403 Distinction:** `401 Unauthorized` is returned when the user identity cannot be established (missing, expired, or forged token). `403 Forbidden` is returned when identity is proven but role permissions or property scoping forbid the action.

* **3.9 Date & Timezone Representation:** All calendar dates use ISO 8601 (`YYYY-MM-DD`). Dates represent local calendar stays rather than UTC timestamps. If properties expand across multiple timezones, property-local midnight boundaries govern checkout timelines.

* **3.10 Unified Error Envelope:** All non-2xx responses return `{"error": {"code": "...", "message": "...", "detail": ...}}`.

* **3.12 Omitted Endpoints:** `DELETE /bookings/{id}` is deliberately omitted. Deleting bookings breaks audit history and financial reconciliation; state cancellation is the only allowed mechanism.