import jwt
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.config import SECRET_KEY, ALGORITHM
from app.database import get_db
from app.errors import APIError
from app.models.schemas import UserContext, RoleEnum

bearer_scheme = HTTPBearer(auto_error=False)

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme), conn=Depends(get_db)) -> UserContext:
    if not credentials or not credentials.credentials:
        raise APIError(status_code=401, code="unauthenticated", message="Authentication required.")
    
    token = credentials.credentials
    try:
        # Decode without strict expiration leway issues
        payload = jwt.decode(
            token, 
            SECRET_KEY, 
            algorithms=[ALGORITHM], 
            options={"verify_exp": True, "verify_signature": True}
        )
        account_id_raw = payload.get("sub")
        if account_id_raw is None:
            raise APIError(status_code=401, code="unauthenticated", message="Invalid token payload: missing sub.")
        account_id = int(account_id_raw)
    except jwt.ExpiredSignatureError:
        raise APIError(status_code=401, code="unauthenticated", message="Token has expired. Please log in again.")
    except Exception as e:
        raise APIError(status_code=401, code="unauthenticated", message=f"Token validation failed: {str(e)}")

    with conn.cursor() as cur:
        cur.execute("SELECT account_id, email, role, property_id, guest_id FROM accounts WHERE account_id = %s;", (account_id,))
        row = cur.fetchone()
        if not row:
            raise APIError(status_code=401, code="unauthenticated", message="User account not found.")
        
        return UserContext(
            account_id=row["account_id"],
            email=row["email"],
            role=RoleEnum(row["role"]),
            property_id=row["property_id"],
            guest_id=row["guest_id"]
        )

def require_roles(allowed_roles: list[RoleEnum]):
    def role_checker(user: UserContext = Depends(get_current_user)):
        if user.role not in allowed_roles:
            raise APIError(status_code=403, code="forbidden", message="You do not have permission to access this resource.")
        return user
    return role_checker