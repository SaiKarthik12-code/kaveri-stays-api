from fastapi import APIRouter, Depends, Query
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.errors import APIError
from app.models.schemas import GuestOut, GuestPageOut, PageMeta, MeOut, UserContext, RoleEnum

router = APIRouter(tags=["guests"])

@router.get("/me", response_model=MeOut)
def get_me(user: UserContext = Depends(get_current_user), conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT account_id, email, full_name, role, property_id FROM accounts WHERE account_id = %s;", (user.account_id,))
        row = cur.fetchone()
        return MeOut(
            id=row["account_id"],
            email=row["email"],
            full_name=row["full_name"],
            role=RoleEnum(row["role"]),
            property_id=row["property_id"]
        )

@router.get("/guests", response_model=GuestPageOut)
def list_guests(
    email: str = Query(None),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: UserContext = Depends(require_roles([RoleEnum.staff, RoleEnum.manager, RoleEnum.owner])),
    conn=Depends(get_db)
):
    conditions = []
    params = []

    if email:
        conditions.append("LOWER(g.email) = LOWER(TRIM(%s))")
        params.append(email)

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

    with conn.cursor() as cur:
        count_sql = f"SELECT COUNT(*) AS total FROM guests g {where_clause};"
        cur.execute(count_sql, tuple(params))
        total = cur.fetchone()["total"]

        query_sql = f"""
            SELECT 
                g.guest_id AS id,
                g.email,
                g.full_name,
                g.phone,
                COUNT(b.booking_id) AS stay_count
            FROM guests g
            LEFT JOIN bookings b ON g.guest_id = b.guest_id
            {where_clause}
            GROUP BY g.guest_id, g.email, g.full_name, g.phone
            ORDER BY g.guest_id
            LIMIT %s OFFSET %s;
        """
        cur.execute(query_sql, tuple(params + [limit, offset]))
        rows = cur.fetchall()

        items = [
            GuestOut(
                id=r["id"],
                email=r["email"],
                full_name=r["full_name"],
                phone=r["phone"],
                stay_count=r["stay_count"]
            )
            for r in rows
        ]
        return GuestPageOut(items=items, meta=PageMeta(limit=limit, offset=offset, total=total))

@router.get("/guests/{guest_id}", response_model=GuestOut)
def get_guest(
    guest_id: int,
    user: UserContext = Depends(require_roles([RoleEnum.staff, RoleEnum.manager, RoleEnum.owner])),
    conn=Depends(get_db)
):
    with conn.cursor() as cur:
        query_sql = """
            SELECT 
                g.guest_id AS id,
                g.email,
                g.full_name,
                g.phone,
                COUNT(b.booking_id) AS stay_count
            FROM guests g
            LEFT JOIN bookings b ON g.guest_id = b.guest_id
            WHERE g.guest_id = %s
            GROUP BY g.guest_id, g.email, g.full_name, g.phone;
        """
        cur.execute(query_sql, (guest_id,))
        row = cur.fetchone()
        if not row:
            raise APIError(status_code=404, code="not_found", message="Guest not found.")
        return GuestOut(
            id=row["id"],
            email=row["email"],
            full_name=row["full_name"],
            phone=row["phone"],
            stay_count=row["stay_count"]
        )