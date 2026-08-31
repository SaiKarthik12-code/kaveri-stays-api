# Stage 3 Interlude: Specification Reconciliation

This document analyzes the alignment between the original specification (`03_openapi_original.yaml`) and the reveal specification (`openapi_reveal.yaml`), defending design choices and recording required adjustments.

---

## 1. Specification Comparison & Path Mapping (Tasks R1 – R3)

| Resource Path | Status in Original Spec | Reveal Comparison | Rationale & Intent |
| :--- | :--- | :--- | :--- |
| `/auth/register` | Exact Match | Exact Match | Guest-only self-service registration. |
| `/auth/login` | Exact Match | Exact Match | Issues access and refresh token pair. |
| `/auth/refresh` | Exact Match | Exact Match | Rotates single-use refresh token. |
| `/auth/logout` | Exact Match | Exact Match | Server-side refresh token revocation. |
| `/me` | Exact Match | Exact Match | Returns caller's profile without password hash. |
| `/properties` | Exact Match | Exact Match | Public directory listing. |
| `/properties/{id}` | Exact Match | Exact Match | Single property details. |
| `/properties/{id}/rooms` | Exact Match | Exact Match | Full room inventory (staff and above). |
| `/properties/{id}/availability` | Exact Match | Exact Match | Search unbooked rooms over `[from, to)`. |
| `/bookings` | Exact Match | Exact Match | Scoped list and atomic booking creation. |
| `/bookings/{id}` | Exact Match | Exact Match | Booking details by ID. |
| `/bookings/{id}/check-in` | Exact Match | Exact Match | Action endpoint for staff check-in. |
| `/bookings/{id}/check-out` | Exact Match | Exact Match | Action endpoint for staff check-out. |
| `/bookings/{id}/cancel` | Exact Match | Exact Match | Action endpoint to release room reservation. |
| `/bookings/{id}/no-show` | Exact Match | Exact Match | Action endpoint for staff to mark no-show. |
| `/bookings/{id}/payments` | Exact Match | Exact Match | Idempotent payment recording and listing. |
| `/bookings/{id}/review` | Exact Match | Exact Match | Post-checkout single review submission. |
| `/properties/{id}/reviews` | Exact Match | Exact Match | Public reviews list with sanitized guest names. |
| `/reports/occupancy` | Exact Match | Exact Match | Monthly room-night occupancy metrics. |
| `/reports/adr` | Exact Match | Exact Match | Average daily rate metric breakdown. |
| `/reports/revpar` | Exact Match | Exact Match | Revenue per available room metric breakdown. |
| `/reports/revenue` | Exact Match | Exact Match | Multi-property gross revenue rollup (owner only). |
| `/guests` | Exact Match | Exact Match | Staff-only guest directory search. |
| `/guests/{id}` | Exact Match | Exact Match | Single guest profile lookup. |

---

## 2. Status Code & Architectural Defense (Tasks R4 – R6)

### Status Code Alignment
* **404 vs 403 on `GET /bookings/{id}`:** If Guest A queries Guest B's booking ID, returning `403 Forbidden` confirms that the booking ID exists (enabling ID enumeration attacks). Returning `404 Not Found` keeps booking IDs opaque to unauthorized callers.
* **403 vs 409 on Reviews:** Submitting a review prior to check-out returns `403 Forbidden` (guest is not yet eligible), whereas submitting a second review on the same booking returns `409 Conflict` (collides with the database unique constraint).
* **Strict Payload Validation:** Every schema defines `additionalProperties: false` to reject unauthorized client parameters (such as `role` during registration or `nightly_rate` during booking creation) with `422 Unprocessable Entity`.