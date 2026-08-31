import uuid
import bcrypt
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
import jwt

from app.config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from app.database import get_db
from app.dependencies import get_current_user
from app.errors import APIError
from app.models.schemas import (
    RegisterRequest, LoginRequest, RefreshRequest,
    TokenPair, MeOut, UserContext, RoleEnum
)

router = APIRouter(prefix="/auth", tags=["auth"])

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def create_access_token(account_id: int, role: str, property_id: int | None = None) -> str:
    expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    expire = datetime.now(timezone.utc) + expires_delta
    payload = {
        "sub": str(account_id),
        "role": role,
        "property_id": property_id,
        "exp": expire,
        "iat": datetime.now(timezone.utc)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

@router.post("/register", response_model=MeOut, status_code=201)
def register(req: RegisterRequest, conn=Depends(get_db)):
    password_hash = hash_password(req.password)
    with conn.cursor() as cur:
        cur.execute("SELECT account_id FROM accounts WHERE LOWER(TRIM(email)) = LOWER(TRIM(%s));", (req.email,))
        if cur.fetchone():
            raise APIError(status_code=409, code="conflict", message="An account with this email already exists.")

        cur.execute("SELECT guest_id FROM guests WHERE LOWER(TRIM(email)) = LOWER(TRIM(%s));", (req.email,))
        guest_row = cur.fetchone()
        if guest_row:
            guest_id = guest_row["guest_id"]
        else:
            cur.execute(
                "INSERT INTO guests (email, full_name, phone) VALUES (%s, %s, %s) RETURNING guest_id;",
                (req.email.strip().lower(), req.full_name.strip(), req.phone)
            )
            guest_id = cur.fetchone()["guest_id"]

        cur.execute("""
            INSERT INTO accounts (email, password_hash, full_name, phone, role, property_id, guest_id)
            VALUES (%s, %s, %s, %s, 'guest', NULL, %s)
            RETURNING account_id, email, full_name, role, property_id;
        """, (req.email.strip().lower(), password_hash, req.full_name.strip(), req.phone, guest_id))
        account = cur.fetchone()
        conn.commit()

        return MeOut(
            id=account["account_id"],
            email=account["email"],
            full_name=account["full_name"],
            role=RoleEnum(account["role"]),
            property_id=account["property_id"]
        )

@router.post("/login", response_model=TokenPair)
def login(req: LoginRequest, conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT account_id, password_hash, role, property_id FROM accounts WHERE LOWER(TRIM(email)) = LOWER(TRIM(%s));", (req.email,))
        account = cur.fetchone()
        
        if not account or not verify_password(req.password, account["password_hash"]):
            raise APIError(status_code=401, code="unauthenticated", message="Invalid email or password.")

        access_token = create_access_token(account["account_id"], account["role"], account["property_id"])
        raw_refresh = str(uuid.uuid4())
        refresh_hash = hash_password(raw_refresh)
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)

        cur.execute(
            "INSERT INTO refresh_tokens (account_id, token_hash, expires_at) VALUES (%s, %s, %s);",
            (account["account_id"], refresh_hash, expires_at)
        )
        conn.commit()

        return TokenPair(
            access_token=access_token,
            refresh_token=raw_refresh,
            token_type="bearer",
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )

@router.post("/refresh", response_model=TokenPair)
def refresh_token(req: RefreshRequest, conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT token_id, account_id, token_hash, revoked, expires_at FROM refresh_tokens WHERE expires_at > NOW() ORDER BY created_at DESC;")
        tokens = cur.fetchall()
        
        matched = None
        for t in tokens:
            if verify_password(req.refresh_token, t["token_hash"]):
                matched = t
                break

        if not matched or matched["revoked"]:
            if matched and matched["revoked"]:
                cur.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE account_id = %s;", (matched["account_id"],))
                conn.commit()
            raise APIError(status_code=401, code="unauthenticated", message="Invalid or revoked refresh token.")

        cur.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE token_id = %s;", (matched["token_id"],))
        cur.execute("SELECT account_id, role, property_id FROM accounts WHERE account_id = %s;", (matched["account_id"],))
        account = cur.fetchone()

        new_access = create_access_token(account["account_id"], account["role"], account["property_id"])
        new_raw_refresh = str(uuid.uuid4())
        new_refresh_hash = hash_password(new_raw_refresh)
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)

        cur.execute(
            "INSERT INTO refresh_tokens (account_id, token_hash, expires_at) VALUES (%s, %s, %s);",
            (account["account_id"], new_refresh_hash, expires_at)
        )
        conn.commit()

        return TokenPair(
            access_token=new_access,
            refresh_token=new_raw_refresh,
            token_type="bearer",
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )

@router.post("/logout", status_code=204)
def logout(user: UserContext = Depends(get_current_user), conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE account_id = %s;", (user.account_id,))
        conn.commit()
    return None