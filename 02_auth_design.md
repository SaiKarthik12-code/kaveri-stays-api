# Stage 2: Identity, Tokens & Authorization Design

## 2.1 Identity Architecture Defense: `accounts` vs. `guests`
Credentials live in a dedicated `accounts` table that optionally references `guests(guest_id)` rather than extending the `guests` table directly.
* **Separation of Concerns:** `guests` stores physical stay history (11 years of legacy rows, phone numbers, and cities without login credentials). Staff, managers, and the owner require authentication credentials but are not hotel guests.
* **Clean Guest Registration:** Most walk-in or offline guests will never create online login accounts. Adding password columns to `guests` would leave hundreds of rows with nullable password fields.
* **Role Mobility & Separation:** If an existing guest is hired as front-desk staff, their `accounts` row is assigned `role = 'staff'` with an explicit `property_id`, while preserving their historical personal guest stays linked via `guest_id`.

---

## 2.2 & 2.3 Role Modeling and Property Scope Constraints
Four distinct roles are modeled via the `user_role` enum (`guest`, `staff`, `manager`, `owner`).

Property scoping is enforced directly at the schema level using a `CHECK` constraint:

CONSTRAINT check_role_property_scope CHECK (
    (role IN ('staff', 'manager') AND property_id IS NOT NULL) OR
    (role IN ('guest', 'owner') AND property_id IS NULL)
)

** Staff & Manager: Must have a non-null property_id referencing a valid property.

** Guest & Owner: Must have property_id IS NULL (guests are global consumers; owners have multi-property purview).


## 2.4 Password Hashing Strategy

Algorithm: bcrypt (or argon2id) with a work cost factor of 12 (bcrypt.gensalt(rounds=12)).

Defense: A cost factor of 12 takes ~250–350ms per hash verification on modern server CPUs, which is fast enough for interactive human logins while sufficiently costly to defeat offline GPU brute-force attacks.

Timing Benchmark:

1 Login verification hash check = ~285ms.


## 2.5 Registration Restrictions (POST /auth/register)

**Self-Service Restriction:** POST /auth/register creates accounts with role = 'guest' and property_id = 
NULL exclusively.

**Why Staff Cannot Self-Register:** Allowing users to self-assign staff, manager, or owner roles or attach themselves to a property_id would grant unauthorized access to other guests' PII, property financial reports, and check-in workflows. Internal staff accounts must be provisioned through administrative channels.


## 2.6 JWT Access Token Claims

Access tokens are stateless, signed JWTs with a 15-minute expiration window.

**Payload Claims:**

**sub:** Account ID (int) — Identifies the principal subject.

**role:** User role (guest, staff, manager, owner) — Enables client-side routing and fast role checks.

**property_id:** Scoped hotel ID (int or null) — Informs property boundaries for staff/managers.

**exp:** Expiration timestamp (epoch seconds, 15 minutes from issue).

**iat:** Issued-at timestamp.

**Deliberately Omitted:**

email and full_name (unnecessary payload bloat).

Sensitive data (e.g., password hashes, permissions lists).

**Token Readability:** JWT payloads are base64url-encoded and unencrypted. Anyone with access to the token string can decode and inspect the claims; integrity is guaranteed by the cryptographic signature, not confidentiality.


## 2.7 Refresh Token Rotation & Revocation

**Strategy:** Refresh tokens are opaque, high-entropy cryptographic strings with an expiration of 7 days, tracked server-side in refresh_tokens.

**Single-Use Rotation:** When /auth/refresh is invoked, the presented refresh token is marked revoked = TRUE and a new access/refresh token pair is issued.

**Replay Detection:** If a previously revoked refresh token is presented, the system assumes the token family was compromised, invalidates all active tokens for that account_id, and returns 401 Unauthorized.

**Logout (POST /auth/logout):** Marks the active refresh token as revoked immediately.


## 2.8 Fired Manager Revocation Window

**Decision:** Short 15-minute access token lifespan combined with immediate refresh token revocation in the database upon termination.

**Trade-Off & Cost:** During the remaining access token window (up to 15 minutes), the revoked manager could still perform read queries. To achieve instant mid-flight revocation, the API would have to query a token revocation blocklist in Redis or the database on every single API request, adding network latency and eliminating the performance benefits of stateless JWT verification.


## 2.9 Property Scope Resolution (Token vs. Request-Time Lookup)

**Design Decision:**
The property_id is embedded inside the JWT claims for fast, zero-database-lookup authorization checks.
 
**Mid-Shift Transfer Scenario (Ooty --> Coorg):**
If looked up per request: Takes effect on the next HTTP call, but incurs a database read overhead on every request.If inside the token: The manager retains Ooty access until the 15-minute access token expires. Forcing a re-login or calling /auth/refresh immediately mints a new token with property_id = Coorg.


## 2.10 Startup Secret Validation

The application loads secrets strictly using os.environ["SECRET_KEY"]. If SECRET_KEY is not set in the environment or .env file, Python raises a KeyError immediately at startup and refuses to launch, preventing unverified or default-signed JWT execution.



## 2.11 Swagger UI Authentication Lock
Swagger UI is configured with OpenAPI securitySchemes using HTTP Bearer format (JWT). In FastAPI:
security = HTTPBearer()

This adds the interactive Authorize padlock button in /docs, allowing developers and evaluators to authenticate once and test protected routes seamlessly.


## 2.12 Asymmetric vs. Symmetric Signing: HS256 vs. RS256

**Selection for Kaveri Stays:** HS256 (HMAC with SHA-256).

**Defense:** Kaveri Stays runs as a unified, monolithic FastAPI service that both issues and verifies tokens. A shared symmetric secret (SECRET_KEY) is straightforward to manage and performant.

**Switch Trigger:** If Kaveri Stays transitions to a distributed microservices architecture (e.g., a standalone Auth Service issuing tokens and multiple separate property/reporting microservices verifying them), the system should switch to RS256 so resource servers only require the public key to verify signatures without knowing the private signing key.
