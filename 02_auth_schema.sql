-- 1. Create Role Enum
CREATE TYPE user_role AS ENUM ('guest', 'staff', 'manager', 'owner');

-- 2. Create Accounts Table
CREATE TABLE accounts (
    account_id    SERIAL PRIMARY KEY,
    email         VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name     VARCHAR(150) NOT NULL,
    phone         VARCHAR(30),
    role          user_role NOT NULL DEFAULT 'guest',
    property_id   INT REFERENCES properties(property_id) ON DELETE RESTRICT,
    guest_id      INT UNIQUE REFERENCES guests(guest_id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    
    -- Enforce Task 2.2 & 2.3:
    -- Staff and Managers MUST belong to exactly one property.
    -- Guests and Owners MUST NOT belong to any property (property_id IS NULL).
    CONSTRAINT check_role_property_scope CHECK (
        (role IN ('staff', 'manager') AND property_id IS NOT NULL) OR
        (role IN ('guest', 'owner') AND property_id IS NULL)
    )
);

-- 3. Case-Insensitive Unique Email Index for Accounts
CREATE UNIQUE INDEX uq_accounts_email_lower ON accounts (LOWER(TRIM(email)));

-- 4. Create Refresh Tokens Table (Task 2.7: Server-side tracking for rotation/revocation)
CREATE TABLE refresh_tokens (
    token_id     SERIAL PRIMARY KEY,
    account_id   INT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
    token_hash   VARCHAR(255) NOT NULL UNIQUE,
    revoked      BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at   TIMESTAMPTZ NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_refresh_tokens_account ON refresh_tokens(account_id);