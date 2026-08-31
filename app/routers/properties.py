from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, Query
from app.database import get_db
from app.dependencies import require_roles
from app.errors import APIError
from app.models.schemas import (
    PropertyOut, RoomPageOut, RoomOut, RoomTypeOut, PageMeta,
    AvailabilityResponseOut, AvailableRoomOut, ReviewPageOut, ReviewOut, RoleEnum
)

router = APIRouter(prefix="/properties", tags=["properties"])

@router.get("", response_model=dict[str, list[PropertyOut]])
def list_properties(conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT property_id AS id, name, city, star_rating AS stars FROM properties ORDER BY property_id;")
        rows = cur.fetchall()
        return {"items": [PropertyOut(**r) for r in rows]}

@router.get("/{property_id}", response_model=PropertyOut)
def get_property(property_id: int, conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT property_id AS id, name, city, star_rating AS stars FROM properties WHERE property_id = %s;", (property_id,))
        row = cur.fetchone()
        if not row:
            raise APIError(status_code=404, code="not_found", message="Property not found.")
        return PropertyOut(**row)

@router.get("/{property_id}/rooms", response_model=RoomPageOut)
def list_property_rooms(
    property_id: int,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(require_roles([RoleEnum.staff, RoleEnum.manager, RoleEnum.owner])),
    conn=Depends(get_db)
):
    if user.role in [RoleEnum.staff, RoleEnum.manager] and user.property_id != property_id:
        raise APIError(status_code=403, code="forbidden", message="Cannot access rooms of another property.")

    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM rooms WHERE property_id = %s;", (property_id,))
        total = cur.fetchone()["total"]

        cur.execute("""
            SELECT r.room_id AS id, r.property_id, r.room_number, rt.name AS type_name, rt.max_occupancy
            FROM rooms r
            JOIN room_types rt ON r.room_type_id = rt.room_type_id
            WHERE r.property_id = %s
            ORDER BY r.room_number
            LIMIT %s OFFSET %s;
        """, (property_id, limit, offset))
        rows = cur.fetchall()

        items = [
            RoomOut(
                id=r["id"],
                property_id=r["property_id"],
                room_number=r["room_number"],
                room_type=RoomTypeOut(name=r["type_name"], max_occupancy=r["max_occupancy"])
            )
            for r in rows
        ]
        return RoomPageOut(items=items, meta=PageMeta(limit=limit, offset=offset, total=total))

@router.get("/{property_id}/availability", response_model=AvailabilityResponseOut)
def get_availability(
    property_id: int,
    from_date: date = Query(..., alias="from"),
    to_date: date = Query(..., alias="to"),
    room_type: str = Query(None),
    conn=Depends(get_db)
):
    if to_date <= from_date:
        raise APIError(status_code=422, code="validation_failed", message="Departure date must be strictly after arrival date.")

    stay_days = (to_date - from_date).days

    with conn.cursor() as cur:
        cur.execute("SELECT property_id FROM properties WHERE property_id = %s;", (property_id,))
        if not cur.fetchone():
            raise APIError(status_code=404, code="not_found", message="Property not found.")

        query = """
            SELECT r.room_id, r.room_number, rt.name AS type_name, rt.max_occupancy,
                   (
                       SELECT SUM(rp.nightly_rate)
                       FROM generate_series(%s::date, (%s::date - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
                       JOIN rate_plans rp ON rp.property_id = r.property_id 
                                         AND rp.room_type_id = r.room_type_id 
                                         AND rp.valid @> d::date
                   ) AS total_calculated_rate
            FROM rooms r
            JOIN room_types rt ON r.room_type_id = rt.room_type_id
            WHERE r.property_id = %s
              AND (%s::varchar IS NULL OR rt.name = %s)
              AND r.room_id NOT IN (
                  SELECT b.room_id
                  FROM bookings b
                  WHERE b.stay && daterange(%s, %s, '[)')
                    AND b.status NOT IN ('cancelled', 'no_show')
              )
            ORDER BY r.room_number;
        """
        cur.execute(query, (from_date, to_date, property_id, room_type, room_type, from_date, to_date))
        rows = cur.fetchall()

        items = [
            AvailableRoomOut(
                room_id=r["room_id"],
                room_number=r["room_number"],
                room_type=RoomTypeOut(name=r["type_name"], max_occupancy=r["max_occupancy"]),
                nights=stay_days,
                total_rate=f"{Decimal(r['total_calculated_rate'] or 0):.2f}"
            )
            for r in rows
        ]

        return AvailabilityResponseOut(
            property_id=property_id,
            from_date=str(from_date),
            to_date=str(to_date),
            items=items
        )

@router.get("/{property_id}/reviews", response_model=ReviewPageOut)
def list_property_reviews(
    property_id: int,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    conn=Depends(get_db)
):
    with conn.cursor() as cur:
        cur.execute("SELECT property_id FROM properties WHERE property_id = %s;", (property_id,))
        if not cur.fetchone():
            raise APIError(status_code=404, code="not_found", message="Property not found.")

        cur.execute("""
            SELECT COUNT(rv.review_id) AS total
            FROM reviews rv
            JOIN bookings b ON rv.booking_id = b.booking_id
            JOIN rooms r ON b.room_id = r.room_id
            WHERE r.property_id = %s;
        """, (property_id,))
        total = cur.fetchone()["total"]

        cur.execute("""
            SELECT rv.review_id AS id, rv.booking_id, rv.rating, rv.comments AS comment,
                   SPLIT_PART(g.full_name, ' ', 1) AS guest_name, rv.reviewed_at AS created_at
            FROM reviews rv
            JOIN bookings b ON rv.booking_id = b.booking_id
            JOIN rooms r ON b.room_id = r.room_id
            JOIN guests g ON b.guest_id = g.guest_id
            WHERE r.property_id = %s
            ORDER BY rv.reviewed_at DESC
            LIMIT %s OFFSET %s;
        """, (property_id, limit, offset))
        rows = cur.fetchall()

        items = [
            ReviewOut(
                id=r["id"],
                booking_id=r["booking_id"],
                rating=r["rating"],
                comment=r["comment"],
                guest_name=r["guest_name"],
                created_at=r["created_at"].isoformat()
            )
            for r in rows
        ]
        return ReviewPageOut(items=items, meta=PageMeta(limit=limit, offset=offset, total=total))