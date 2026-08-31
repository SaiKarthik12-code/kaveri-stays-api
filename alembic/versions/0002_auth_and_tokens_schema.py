"""0002_auth_and_tokens_schema

Revision ID: 0002_auth_schema
Revises: 0001_initial_schema
Create Date: 2026-08-30 00:01:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '0002_auth_schema'
down_revision = '0001_initial_schema'
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.execute("""
    CREATE TYPE user_role AS ENUM ('guest', 'staff', 'manager', 'owner');

    CREATE TABLE accounts (
        account_id SERIAL PRIMARY KEY,
        email VARCHAR(255) NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        full_name VARCHAR(150) NOT NULL,
        phone VARCHAR(30),
        role user_role NOT NULL DEFAULT 'guest',
        property_id INT REFERENCES properties(property_id) ON DELETE RESTRICT,
        guest_id INT UNIQUE REFERENCES guests(guest_id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT check_role_property_scope CHECK (
            (role IN ('staff', 'manager') AND property_id IS NOT NULL) OR
            (role IN ('guest', 'owner') AND property_id IS NULL)
        )
    );

    CREATE UNIQUE INDEX uq_accounts_email_lower ON accounts (LOWER(TRIM(email)));

    CREATE TABLE refresh_tokens (
        token_id SERIAL PRIMARY KEY,
        account_id INT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        token_hash VARCHAR(255) NOT NULL UNIQUE,
        revoked BOOLEAN NOT NULL DEFAULT FALSE,
        expires_at TIMESTAMPTZ NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE INDEX idx_refresh_tokens_account ON refresh_tokens(account_id);
    """)

def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS refresh_tokens CASCADE;")
    op.execute("DROP TABLE IF EXISTS accounts CASCADE;")
    op.execute("DROP TYPE IF EXISTS user_role CASCADE;")