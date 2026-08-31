## 1.1 Full Constraint Inventory & SQLSTATE Mapping

| Table | Constraint Name | Type | Business Rule / Purpose | Triggered SQLSTATE |
| :--- | :--- | :--- | :--- | :--- |
| `properties` | `properties_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `properties` | `properties_name_key` | Unique | Unique hotel property names | `23505` (unique_violation) |
| `properties` | `properties_star_rating_check` | Check | Star ratings bounded between 1 and 5 | `23514` (check_violation) |
| `properties` | `properties_*_not_null` | Not Null | Mandatory property attributes | `23502` (not_null_violation) |
| `room_types` | `room_types_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `room_types` | `room_types_name_key` | Unique | Distinct room category tiers | `23505` (unique_violation) |
| `room_types` | `room_types_max_occupancy_check` | Check | Capacity must be positive | `23514` (check_violation) |
| `rooms` | `rooms_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `rooms` | `rooms_property_id_fkey` | Foreign Key | Rooms must belong to a valid property | `23503` (foreign_key_violation) |
| `rooms` | `rooms_room_type_id_fkey` | Foreign Key | Rooms must reference a valid room type | `23503` (foreign_key_violation) |
| `rooms` | `uq_property_room_number` | Unique | Rule 2: Room numbers unique per hotel | `23505` (unique_violation) |
| `guests` | `guests_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `guests` | `uq_guests_email_lower` | Unique Index | Rule 10: Case-insensitive guest uniqueness | `23505` (unique_violation) |
| `rate_plans` | `rate_plans_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `rate_plans` | `rate_plans_property_id_fkey` | Foreign Key | Rates must attach to a valid property | `23503` (foreign_key_violation) |
| `rate_plans` | `rate_plans_room_type_id_fkey` | Foreign Key | Rates must attach to a valid room type | `23503` (foreign_key_violation) |
| `rate_plans` | `rate_plans_nightly_rate_check` | Check | Nightly pricing must be positive | `23514` (check_violation) |
| `rate_plans` | `no_overlapping_rates` | Exclusion | Rule 6: No overlapping seasonal rates | `23P01` (exclusion_violation) |
| `bookings` | `bookings_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `bookings` | `bookings_guest_id_fkey` | Foreign Key | Bookings must reference a valid guest | `23503` (foreign_key_violation) |
| `bookings` | `bookings_room_id_fkey` | Foreign Key | Bookings must reference a valid room | `23503` (foreign_key_violation) |
| `bookings` | `bookings_guests_count_check` | Check | Booking must have at least 1 guest | `23514` (check_violation) |
| `bookings` | `bookings_nightly_rate_check` | Check | Locked price must be positive | `23514` (check_violation) |
| `bookings` | `valid_stay_range` | Check | Checkout must be strictly after checkin | `23514` (check_violation) |
| `bookings` | `no_overlapping_bookings` | Exclusion | Rule 4, 5, 7: Prevent double booking | `23P01` (exclusion_violation) |
| `payments` | `payments_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `payments` | `payments_booking_id_fkey` | Foreign Key | Payment must link to a valid booking | `23503` (foreign_key_violation) |
| `payments` | `payments_amount_check` | Check | Payment amount must be positive | `23514` (check_violation) |
| `reviews` | `reviews_pkey` | Primary Key | Entity identity | `23505` (unique_violation) |
| `reviews` | `reviews_booking_id_fkey` | Foreign Key | Review must link to a valid booking | `23503` (foreign_key_violation) |
| `reviews` | `reviews_booking_id_key` | Unique | Rule 9: Max 1 review per booking | `23505` (unique_violation) |
| `reviews` | `reviews_rating_check` | Check | Rule 9: Rating between 1 and 5 | `23514` (check_violation) |


## 1.2 Status Code Mapping

Violations across the constraint inventory map to **3 distinct HTTP status codes**:

1. **`409 Conflict`:** Triggered by unique and exclusion violations where the request is well-formed but collides with existing database state (`23505`, `23P01`).
2. **`422 Unprocessable Entity`:** Triggered by check constraints, domain bounds, and missing mandatory columns where data fails semantic validation (`23514`, `23502`).
3. **`404 Not Found` (or `422`):** Foreign key lookups (`23503`) where referenced parent resources (such as an invalid `room_id` or `guest_id`) do not exist.


## 1.3 State-Conflicting Constraints (Why 400 is Wrong)

Three constraints are violated by requests that are individually well-formed and only fail due to conflicting data already present in the database:
1. `no_overlapping_bookings` (`bookings` exclusion constraint)
2. `no_overlapping_rates` (`rate_plans` exclusion constraint)
3. `reviews_booking_id_key` (`reviews` unique constraint on `booking_id`)

**Why 400 is Wrong:**
`400 Bad Request` implies that the client sent malformed syntax or unparseable JSON. These requests are structurally valid, properly typed, and syntactically correct; they fail solely because the target room is already booked, the rate plan overlaps, or a review already exists. The HTTP standard defines `409 Conflict` specifically for requests that conflict with the current state of the resource.


## 1.4 Exclusion Error Sanitization & Information Leakage

* **Raw PostgreSQL Error:**
  `ERROR: conflicting key value violates exclusion constraint "no_overlapping_bookings"`
  `DETAIL: Key (room_id, stay)=(1, [2025-01-12, 2025-01-15)) conflicts with existing key (room_id, stay)=(1, [2025-01-12, 2025-01-15)).`
* **Information Leaked:** Verbatim database error messages leak internal schema topology (table and column names) and expose existing guests' private check-in and check-out dates.
* **Client-Safe Response:**
  
  {
    "error": {
      "code": "room_unavailable",
      "message": "The requested room is unavailable for the selected dates."
    }
  }

## 1.5 Rule 3 Enforcement (Guest Count vs. Max Occupancy)

- **Verification Finding:** Testing with Room 1 (`Standard`, `max_occupancy = 2`) by inserting `guests_count = 4` succeeded at the database level (`INSERT 0 1`), confirming static DDL constraints do not block cross-table capacity limits.
- **Why Pure DDL Fails Here:** PostgreSQL `CHECK` constraints operate strictly on the columns of a single row and cannot query related tables (`CHECK (guests_count <= room_types.max_occupancy)` is disallowed in DDL).
- **Enforcement Point:** Rule 3 must be enforced at the API transaction boundary in `POST /bookings`. The route handler fetches `max_occupancy` for the selected room's type and rejects excessive guest counts with `422 Unprocessable Entity` before issuing the insert.


## 1.6 Unconstrained Rules & Direct psql Bypasses

* **Rule:** A review can only be submitted after a stay has reached `checked_out` status.
* **API Handling:** Enforced in the route/transaction layer during `POST /bookings/{id}/review`, returning `403 Forbidden` if `status != 'checked_out'`.
* **Direct `psql` Bypass:** A user inserting directly via `psql` bypasses application-level checks and can attach a review to a `confirmed` or `cancelled` booking unless backed by a database `BEFORE INSERT` trigger.


## 1.7 High-Risk Analytical Endpoints

The following Stage 4 queries must not be exposed directly as unpaginated public endpoints:
1. **Query 4.8 (Global Occupancy Matrix) & Query 4.13 (Running Revenue Total):** Span all properties across full multi-year history, triggering full table scans and high compute overhead on every invocation.
2. **Query 4.21 (Unreviewed Guest Marketing List) & Query 4.24 (Top Lifetime Spender):** Unbounded guest identity result sets that expose cross-property PII.
* **Mitigation:** Wrap reporting endpoints under strict role-based authorization (`manager`, `owner`), apply mandatory date filters, enforce server-side pagination (`limit`/`offset`), and restrict cross-property rollups to the `owner` role.


## 1.8 Schema Columns Restricted from Guest View

Guests must never see the following schema fields:
* `properties`: Internal IDs and property-level revenue records.
* `rate_plans`: Full pricing schedules, seasonal margin rates, and date bounds.
* `bookings`: Internal operational `notes` (e.g., front-desk remarks, VIP tags).
* `reviews`: Other guests' `email`, `phone`, full legal names, and internal `guest_id`.
* `payments`: Raw bank gateway references, account links, and transaction logs of other customers.
* `accounts`: Password hashes, token families, and salt values.


## 1.9 Booking State Machine

              ┌──────────────┐
              │  confirmed   │
              └──────┬───────┘
                     │
     ┌───────────────┼───────────────┐
     │ (Staff only)  │ (Guest/Staff) │ (Staff only)
     ▼               ▼               ▼
┌──────────────┐┌──────────────┐┌──────────────┐
│  checked_in  ││  cancelled   ││   no_show    │
└──────┬───────┘└──────────────┘└──────────────┘
       │
       │ (Staff only)
       ▼
┌──────────────┐
│ checked_out  │
└──────────────┘

* **Legal State Transitions & Role Permissions:**
  * `confirmed` $\rightarrow$ `checked_in`: **Staff**, **Manager**, **Owner** (Staff checks in an arriving guest)
  * `confirmed` $\rightarrow$ `cancelled`: **Guest** (own booking only), **Staff**, **Manager**, **Owner** (Releases the room back to available inventory)
  * `confirmed` $\rightarrow$ `no_show`: **Staff**, **Manager**, **Owner** (Guest failed to arrive; releases the room back to available inventory)
  * `checked_in` $\rightarrow$ `checked_out`: **Staff**, **Manager**, **Owner** (Guest completes stay; makes booking eligible for review)

* **Terminal States:**
  * `cancelled`, `no_show`, and `checked_out` are terminal states. No transitions out of these states are allowed.

* **Enforcement Rules:**
  * Skipping intermediate states (such as jumping from `confirmed` directly to `checked_out` without passing through `checked_in`) is rejected with `409 Conflict` (`illegal_transition`).
  * Role authorization violations (such as a guest attempting to call `/check-in` or `/no-show`) are rejected with `403 Forbidden`.



## 1.10 Schema Architecture Defense

The current schema design is robust for an HTTP API backend:
* Storing `stay` as a native PostgreSQL `DATERANGE` alongside `btree_gist` allows the database engine to handle concurrent booking collision checks natively.
* Retaining `nightly_rate` on `bookings` preserves an immutable financial record of the agreed price at reservation time, protecting booking history against subsequent seasonal rate adjustments in `rate_plans`.