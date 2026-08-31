from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, Query
from app.database import get_db
from app.dependencies import require_roles
from app.errors import APIError
from app.models.schemas import (
    OccupancyRowOut, RateMetricRowOut, RevenueRowOut, RevenueReportOut,
    UserContext, RoleEnum
)

router = APIRouter(prefix="/reports", tags=["reports"])

@router.get("/occupancy", response_model=dict[str, list[OccupancyRowOut]])
def report_occupancy(
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    property_id: int = Query(None),
    user: UserContext = Depends(require_roles([RoleEnum.manager, RoleEnum.owner])),
    conn=Depends(get_db)
):
    target_property_id = property_id
    if user.role == RoleEnum.manager:
        if property_id is not None and property_id != user.property_id:
            raise APIError(status_code=403, code="forbidden", message="Managers may only view reports for their own property.")
        target_property_id = user.property_id

    query = """
        WITH monthly_calendar AS (
            SELECT 
                p.property_id,
                p.name AS property_name,
                TO_CHAR(d, 'YYYY-MM') AS month_str,
                COUNT(r.room_id) AS available_room_nights
            FROM properties p
            CROSS JOIN generate_series(%s::date, (%s::date - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
            JOIN rooms r ON r.property_id = p.property_id
            WHERE (%s::int IS NULL OR p.property_id = %s)
            GROUP BY p.property_id, p.name, TO_CHAR(d, 'YYYY-MM')
        ),
        monthly_sold AS (
            SELECT 
                r.property_id,
                TO_CHAR(d, 'YYYY-MM') AS month_str,
                COUNT(*) AS sold_room_nights
            FROM bookings b
            JOIN rooms r ON b.room_id = r.room_id
            CROSS JOIN generate_series(lower(b.stay), (upper(b.stay) - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
            WHERE b.status IN ('confirmed', 'checked_in', 'checked_out')
              AND d >= %s::date AND d < %s::date
              AND (%s::int IS NULL OR r.property_id = %s)
            GROUP BY r.property_id, TO_CHAR(d, 'YYYY-MM')
        )
        SELECT 
            c.property_id,
            c.property_name,
            c.month_str AS month,
            c.available_room_nights,
            COALESCE(s.sold_room_nights, 0) AS sold_room_nights,
            ROUND((COALESCE(s.sold_room_nights, 0)::numeric / c.available_room_nights::numeric) * 100.0, 2) AS occupancy_pct
        FROM monthly_calendar c
        LEFT JOIN monthly_sold s ON c.property_id = s.property_id AND c.month_str = s.month_str
        ORDER BY c.property_id, c.month_str;
    """
    with conn.cursor() as cur:
        cur.execute(query, (from_date, to_date, target_property_id, target_property_id, from_date, to_date, target_property_id, target_property_id))
        rows = cur.fetchall()
        items = [
            OccupancyRowOut(
                property_id=r["property_id"],
                property_name=r["property_name"],
                month=r["month"],
                room_nights_available=r["available_room_nights"],
                room_nights_sold=r["sold_room_nights"],
                occupancy_pct=f"{Decimal(r['occupancy_pct']):.2f}"
            )
            for r in rows
        ]
        return {"items": items}

@router.get("/adr", response_model=dict[str, list[RateMetricRowOut]])
def report_adr(
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    property_id: int = Query(None),
    user: UserContext = Depends(require_roles([RoleEnum.manager, RoleEnum.owner])),
    conn=Depends(get_db)
):
    target_property_id = user.property_id if user.role == RoleEnum.manager else property_id
    if user.role == RoleEnum.manager and property_id and property_id != user.property_id:
        raise APIError(status_code=403, code="forbidden", message="Forbidden.")

    query = """
        SELECT 
            r.property_id,
            p.name AS property_name,
            TO_CHAR(d, 'YYYY-MM') AS month,
            ROUND(AVG(b.nightly_rate), 2) AS adr_value
        FROM bookings b
        JOIN rooms r ON b.room_id = r.room_id
        JOIN properties p ON r.property_id = p.property_id
        CROSS JOIN generate_series(lower(b.stay), (upper(b.stay) - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
        WHERE b.status IN ('confirmed', 'checked_in', 'checked_out')
          AND d >= %s::date AND d < %s::date
          AND (%s::int IS NULL OR r.property_id = %s)
        GROUP BY r.property_id, p.name, TO_CHAR(d, 'YYYY-MM')
        ORDER BY r.property_id, month;
    """
    with conn.cursor() as cur:
        cur.execute(query, (from_date, to_date, target_property_id, target_property_id))
        rows = cur.fetchall()
        items = [
            RateMetricRowOut(
                property_id=r["property_id"],
                property_name=r["property_name"],
                month=r["month"],
                value=f"{Decimal(r['adr_value']):.2f}"
            )
            for r in rows
        ]
        return {"items": items}

@router.get("/revpar", response_model=dict[str, list[RateMetricRowOut]])
def report_revpar(
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    property_id: int = Query(None),
    user: UserContext = Depends(require_roles([RoleEnum.manager, RoleEnum.owner])),
    conn=Depends(get_db)
):
    target_property_id = user.property_id if user.role == RoleEnum.manager else property_id
    if user.role == RoleEnum.manager and property_id and property_id != user.property_id:
        raise APIError(status_code=403, code="forbidden", message="Forbidden.")

    query = """
        WITH available AS (
            SELECT p.property_id, p.name AS property_name, TO_CHAR(d, 'YYYY-MM') AS month, COUNT(r.room_id) AS total_rooms
            FROM properties p
            CROSS JOIN generate_series(%s::date, (%s::date - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
            JOIN rooms r ON r.property_id = p.property_id
            WHERE (%s::int IS NULL OR p.property_id = %s)
            GROUP BY p.property_id, p.name, TO_CHAR(d, 'YYYY-MM')
        ),
        revenue AS (
            SELECT r.property_id, TO_CHAR(d, 'YYYY-MM') AS month, SUM(b.nightly_rate) AS total_rev
            FROM bookings b
            JOIN rooms r ON b.room_id = r.room_id
            CROSS JOIN generate_series(lower(b.stay), (upper(b.stay) - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
            WHERE b.status IN ('confirmed', 'checked_in', 'checked_out')
              AND d >= %s::date AND d < %s::date
              AND (%s::int IS NULL OR r.property_id = %s)
            GROUP BY r.property_id, TO_CHAR(d, 'YYYY-MM')
        )
        SELECT 
            a.property_id,
            a.property_name,
            a.month,
            ROUND(COALESCE(rev.total_rev, 0.00)::numeric / a.total_rooms::numeric, 2) AS revpar_val
        FROM available a
        LEFT JOIN revenue rev ON a.property_id = rev.property_id AND a.month = rev.month
        ORDER BY a.property_id, a.month;
    """
    with conn.cursor() as cur:
        cur.execute(query, (from_date, to_date, target_property_id, target_property_id, from_date, to_date, target_property_id, target_property_id))
        rows = cur.fetchall()
        items = [
            RateMetricRowOut(
                property_id=r["property_id"],
                property_name=r["property_name"],
                month=r["month"],
                value=f"{Decimal(r['revpar_val']):.2f}"
            )
            for r in rows
        ]
        return {"items": items}

@router.get("/revenue", response_model=RevenueReportOut)
def report_revenue(
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    user: UserContext = Depends(require_roles([RoleEnum.owner])),
    conn=Depends(get_db)
):
    query = """
        SELECT 
            p.property_id,
            p.name AS property_name,
            TO_CHAR(pay.paid_at, 'YYYY-MM') AS month,
            SUM(pay.amount) AS monthly_revenue
        FROM payments pay
        JOIN bookings b ON pay.booking_id = b.booking_id
        JOIN rooms r ON b.room_id = r.room_id
        JOIN properties p ON r.property_id = p.property_id
        WHERE pay.paid_at >= %s::date AND pay.paid_at < %s::date
        GROUP BY p.property_id, p.name, TO_CHAR(pay.paid_at, 'YYYY-MM')
        ORDER BY p.property_id, month;
    """
    with conn.cursor() as cur:
        cur.execute(query, (from_date, to_date))
        rows = cur.fetchall()
        
        items = []
        grand_total = Decimal("0.00")
        for r in rows:
            rev = Decimal(r["monthly_revenue"])
            grand_total += rev
            items.append(RevenueRowOut(
                property_id=r["property_id"],
                property_name=r["property_name"],
                month=r["month"],
                revenue=f"{rev:.2f}"
            ))
        return RevenueReportOut(items=items, grand_total=f"{grand_total:.2f}")