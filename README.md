# Kaveri Stays — Hotel Management HTTP API

Production-ready, multi-tenant HTTP REST API for Kaveri Stays, built on top of FastAPI, PostgreSQL, and cryptographic JWT authentication.

---

## 1. System Overview & Architecture

* **Database-Driven Integrity:** Enforces zero double-booking reservations natively via PostgreSQL GiST exclusion constraints (`btree_gist` over `DATERANGE`).
* **Role-Based Access Control (RBAC):** Strict isolation across four roles (`guest`, `staff`, `manager`, `owner`) with tenant property scoping.
* **Booking State Machine:** Discrete lifecycle actions (`confirmed` $\rightarrow$ `checked_in` $\rightarrow$ `checked_out`), supported by cancellation and no-show states.
* **Financial Ledger & Idempotency:** Instalment payments guarded with mandatory UUID `Idempotency-Key` replay protection.
* **Conditional Reviews:** Post-checkout single-review submission gate.
* **Analytics Engine:** SQL aggregations for monthly Occupancy, ADR, RevPAR, and multi-property Revenue.

---

## 2. Prerequisites & Environment Setup

### Prerequisites
* Python 3.10+
* PostgreSQL 14+ (with `btree_gist` extension enabled)

### Environment Variables
Create a `.env` file in the project root:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/kaveri
SECRET_KEY=b8f3e098a5e9f5a7c36a43924f1dcbf25c34e8e45318db9e1e23f9905fa815e2
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15

**3. Database Migration & Initialization Order**
Run the SQL migration scripts in order against the kaveri database:

05_schema_final.sql (Core tables, room types, rooms, rate plans, and GiST constraints)

06_migration.sql (Legacy data transforms)

07_seed.sql (Initial property records and operational data)

02_auth_schema.sql (Accounts, roles, property scope check, and refresh token tracking)


4. Running the Application
Activate your virtual environment and launch Uvicorn:

# Install dependencies
pip install fastapi uvicorn[standard] psycopg2-binary pyjwt bcrypt pydantic[email] python-dotenv

# Run the API server
python -m uvicorn main:app --reload --port 8000

Interactive API Documentation (Swagger UI): http://localhost:8000/docs

Raw OpenAPI Specification: http://localhost:8000/openapi.json


5. Seeded Test Credentials
All pre-seeded test accounts use the password: password123

Role,Email,Property Scope,Purview
Owner,owner@kaveristays.com,None,Global (All properties & financial reports)
Manager,manager.coorg@kaveristays.com,3 (Coorg),"Coorg inventory, bookings, and occupancy"
Staff,staff.coorg@kaveristays.com,3 (Coorg),"Coorg check-in, check-out, and bookings"
Guest,myguest@example.com,None,"Personal bookings, payments, and reviews"



6. Postman Test Execution
Import 06_postman_collection.json into Postman.

Import all four environment files from 06_postman_environments/.

Select Kaveri Stays - Guest and run POST /auth/login to automatically capture the access token.

Run the collection via Postman Collection Runner to execute end-to-end flows and the security attack suite.

**Standard Demonstration URLs**

Interactive SPA Dashboard: http://localhost:8000/dashboard

Swagger API Documentation: http://localhost:8000/docs

Raw OpenAPI Specification: http://localhost:8000/openapi.json

Automated Verification: python -m pytest -v