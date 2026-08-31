from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, Query, Header
import psycopg2
from psycopg2.errors import ExclusionViolation, UniqueViolation

from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.errors import APIError
from app.models.schemas import (
    BookingOut, BookingPageOut, BookingCreate, PageMeta,
    PaymentCreate, PaymentOut, PaymentListOut,
    ReviewCreate, ReviewOut,
    UserContext, RoleEnum, BookingStatusEnum
)

router = APIRouter(prefix="/bookings", tags=["bookings"])

SORT_WHITELIST = {
    "check_in": "lower(b.stay) ASC",
    "-check_in": "lower(b.stay) DESC",
    "created_at": "b.created_at ASC",
    "-created_at": "b.created_at DESC",
    "total_amount": "total_amount ASC",
    "-total_amount": "total_amount DESC"
}

@router.get("", response_model=BookingPageOut)
def list_bookings(
    property_id: int = Query(None),
    status: BookingStatusEnum = Query(None),
    guest_id: int = Query(None),
    from_date: date = Query(None, alias="from"),
    to_date: date = Query(None, alias="to"),
    sort: str = Query("-check_in"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: UserContext = Depends(get_current_user),
    conn=Depends(get_db)
):
    if sort not in SORT_WHITELIST:
        raise APIError(status_code=422, code="validation_failed", message="Invalid sort key.")

    conditions = []
    params = []

    if user.role == RoleEnum.guest:
        conditions.append("b.guest_id = %s")
        params.append(user.guest_id)
    elif user.role in [RoleEnum.staff, RoleEnum.manager]:
        conditions.append("r.property_id = %s")
        params.append(user.property_id)
    elif user.role == RoleEnum.owner and property_id:
        conditions.append("r.property_id = %s")
        params.append(property_id)

    if status:
        conditions.append("b.status = %s")
        params.append(status.value)
    if guest_id and user.role != RoleEnum.guest:
        conditions.append("b.guest_id = %s")
        params.append(guest_id)
    if from_date:
        conditions.append("lower(b.stay) >= %s")
        params.append(from_date)
    if to_date:
        conditions.append("upper(b.stay) <= %s")
        params.append(to_date)

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    order_clause = f"ORDER BY {SORT_WHITELIST[sort]}"

    with conn.cursor() as cur:
        count_sql = f"SELECT COUNT(*) AS total FROM bookings b JOIN rooms r ON b.room_id = r.room_id {where_clause};"
        cur.execute(count_sql, tuple(params))
        total = cur.fetchone()["total"]

        query_sql = f"""
            SELECT 
                b.booking_id AS id,
                r.property_id,
                b.room_id,
                r.room_number,
                b.guest_id,
                g.full_name AS guest_name,
                lower(b.stay) AS check_in,
                upper(b.stay) AS check_out,
                (upper(b.stay) - lower(b.stay)) AS nights,
                b.guests_count AS guests,
                b.status,
                ((upper(b.stay) - lower(b.stay)) * b.nightly_rate) AS total_amount,
                COALESCE(p.total_paid, 0.00) AS total_paid,
                (((upper(b.stay) - lower(b.stay)) * b.nightly_rate) - COALESCE(p.total_paid, 0.00)) AS balance,
                b.created_at
            FROM bookings b
            JOIN rooms r ON b.room_id = r.room_id
            JOIN guests g ON b.guest_id = g.guest_id
            LEFT JOIN (
                SELECT booking_id, SUM(amount) AS total_paid
                FROM payments
                GROUP BY booking_id
            ) p ON b.booking_id = p.booking_id
            {where_clause}
            {order_clause}
            LIMIT %s OFFSET %s;
        """
        cur.execute(query_sql, tuple(params + [limit, offset]))
        rows = cur.fetchall()

        items = [
            BookingOut(
                id=r["id"],
                property_id=r["property_id"],
                room_id=r["room_id"],
                room_number=r["room_number"],
                guest_id=r["guest_id"],
                guest_name=r["guest_name"],
                check_in=str(r["check_in"]),
                check_out=str(r["check_out"]),
                nights=r["nights"],
                guests=r["guests"],
                status=BookingStatusEnum(r["status"]),
                total_amount=f"{Decimal(r['total_amount']):.2f}",
                total_paid=f"{Decimal(r['total_paid']):.2f}",
                balance=f"{Decimal(r['balance']):.2f}",
                created_at=r["created_at"].isoformat()
            )
            for r in rows
        ]
        return BookingPageOut(items=items, meta=PageMeta(limit=limit, offset=offset, total=total))

@router.get("/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, user: UserContext = Depends(get_current_user), conn=Depends(get_db)):
    with conn.cursor() as cur:
        query_sql = """
            SELECT 
                b.booking_id AS id,
                r.property_id,
                b.room_id,
                r.room_number,
                b.guest_id,
                g.full_name AS guest_name,
                lower(b.stay) AS check_in,
                upper(b.stay) AS check_out,
                (upper(b.stay) - lower(b.stay)) AS nights,
                b.guests_count AS guests,
                b.status,
                ((upper(b.stay) - lower(b.stay)) * b.nightly_rate) AS total_amount,
                COALESCE(p.total_paid, 0.00) AS total_paid,
                (((upper(b.stay) - lower(b.stay)) * b.nightly_rate) - COALESCE(p.total_paid, 0.00)) AS balance,
                b.created_at
            FROM bookings b
            JOIN rooms r ON b.room_id = r.room_id
            JOIN guests g ON b.guest_id = g.guest_id
            LEFT JOIN (
                SELECT booking_id, SUM(amount) AS total_paid
                FROM payments
                GROUP BY booking_id
            ) p ON b.booking_id = p.booking_id
            WHERE b.booking_id = %s;
        """
        cur.execute(query_sql, (booking_id,))
        r = cur.fetchone()

        if not r:
            raise APIError(status_code=404, code="not_found", message="Booking not found.")
        if user.role == RoleEnum.guest and r["guest_id"] != user.guest_id:
            raise APIError(status_code=404, code="not_found", message="Booking not found.")
        if user.role in [RoleEnum.staff, RoleEnum.manager] and r["property_id"] != user.property_id:
            raise APIError(status_code=404, code="not_found", message="Booking not found.")

        return BookingOut(
            id=r["id"],
            property_id=r["property_id"],
            room_id=r["room_id"],
            room_number=r["room_number"],
            guest_id=r["guest_id"],
            guest_name=r["guest_name"],
            check_in=str(r["check_in"]),
            check_out=str(r["check_out"]),
            nights=r["nights"],
            guests=r["guests"],
            status=BookingStatusEnum(r["status"]),
            total_amount=f"{Decimal(r['total_amount']):.2f}",
            total_paid=f"{Decimal(r['total_paid']):.2f}",
            balance=f"{Decimal(r['balance']):.2f}",
            created_at=r["created_at"].isoformat()
        )

@router.post("", response_model=BookingOut, status_code=201)
def create_booking(req: BookingCreate, user: UserContext = Depends(get_current_user), conn=Depends(get_db)):
    target_guest_id = user.guest_id if user.role == RoleEnum.guest else (req.guest_id or user.guest_id)
    if not target_guest_id:
        raise APIError(status_code=422, code="validation_failed", message="guest_id is required when booking on behalf of a guest.")

    if req.check_out <= req.check_in:
        raise APIError(status_code=422, code="validation_failed", message="Check-out must be strictly after check-in.")

    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.room_id, r.property_id, r.room_number, r.room_type_id, rt.max_occupancy, rt.name AS type_name
                FROM rooms r
                JOIN room_types rt ON r.room_type_id = rt.room_type_id
                WHERE r.room_id = %s;
            """, (req.room_id,))
            room = cur.fetchone()
            if not room:
                raise APIError(status_code=404, code="not_found", message="Room not found.")

            if user.role in [RoleEnum.staff, RoleEnum.manager] and room["property_id"] != user.property_id:
                raise APIError(status_code=403, code="forbidden", message="Cannot book a room at another property.")

            if req.guests > room["max_occupancy"]:
                raise APIError(
                    status_code=422,
                    code="validation_failed",
                    message="Request validation failed.",
                    detail={"field": "guests", "reason": f"Exceeds maximum occupancy of {room['max_occupancy']} for room type {room['type_name']}."}
                )

            cur.execute("""
                SELECT AVG(rp.nightly_rate) AS avg_rate, COUNT(*) AS covered_days
                FROM generate_series(%s::date, (%s::date - INTERVAL '1 day')::date, INTERVAL '1 day') AS d
                JOIN rate_plans rp ON rp.property_id = %s 
                                  AND rp.room_type_id = %s 
                                  AND rp.valid @> d::date;
            """, (req.check_in, req.check_out, room["property_id"], room["room_type_id"]))
            rate_row = cur.fetchone()
            stay_days = (date.fromisoformat(req.check_out) - date.fromisoformat(req.check_in)).days

            if not rate_row or rate_row["covered_days"] != stay_days:
                raise APIError(status_code=422, code="validation_failed", message="No active rate plan covering the selected dates.")

            nightly_rate = Decimal(rate_row["avg_rate"])
            total_amount = nightly_rate * stay_days

            cur.execute("""
                INSERT INTO bookings (guest_id, room_id, stay, guests_count, nightly_rate, status)
                VALUES (%s, %s, daterange(%s, %s, '[)'), %s, %s, 'confirmed')
                RETURNING booking_id, created_at;
            """, (target_guest_id, req.room_id, req.check_in, req.check_out, req.guests, nightly_rate))
            new_b = cur.fetchone()
            booking_id = new_b["booking_id"]
            created_at = new_b["created_at"]

            total_paid = Decimal("0.00")
            if req.deposit:
                dep_amount = Decimal(req.deposit.amount)
                if dep_amount > total_amount:
                    raise APIError(status_code=409, code="amount_exceeded", message="Deposit exceeds total amount.")
                cur.execute("""
                    INSERT INTO payments (booking_id, amount, method, paid_at)
                    VALUES (%s, %s, %s, NOW());
                """, (booking_id, dep_amount, req.deposit.method.value))
                total_paid = dep_amount

            cur.execute("SELECT full_name FROM guests WHERE guest_id = %s;", (target_guest_id,))
            guest_name = cur.fetchone()["full_name"]

            conn.commit()

            return BookingOut(
                id=booking_id,
                property_id=room["property_id"],
                room_id=req.room_id,
                room_number=room["room_number"],
                guest_id=target_guest_id,
                guest_name=guest_name,
                check_in=req.check_in,
                check_out=req.check_out,
                nights=stay_days,
                guests=req.guests,
                status=BookingStatusEnum.confirmed,
                total_amount=f"{total_amount:.2f}",
                total_paid=f"{total_paid:.2f}",
                balance=f"{(total_amount - total_paid):.2f}",
                created_at=created_at.isoformat()
            )

    except ExclusionViolation:
        conn.rollback()
        raise APIError(status_code=409, code="room_unavailable", message="The requested room is unavailable for the selected dates.")
    except psycopg2.Error as e:
        conn.rollback()
        raise APIError(status_code=422, code="database_error", message=str(e))

def _transition_booking(booking_id: int, from_status: str, to_status: str, user: UserContext, conn):
    with conn.cursor() as cur:
        cur.execute("SELECT b.booking_id, b.status, r.property_id, b.guest_id FROM bookings b JOIN rooms r ON b.room_id = r.room_id WHERE b.booking_id = %s;", (booking_id,))
        b = cur.fetchone()
        if not b:
            raise APIError(status_code=404, code="not_found", message="Booking not found.")

        if user.role in [RoleEnum.staff, RoleEnum.manager] and b["property_id"] != user.property_id:
            raise APIError(status_code=403, code="forbidden", message="Forbidden.")

        if to_status == "cancelled" and user.role == RoleEnum.guest and b["guest_id"] != user.guest_id:
            raise APIError(status_code=404, code="not_found", message="Booking not found.")

        if b["status"] != from_status:
            raise APIError(
                status_code=409,
                code="illegal_transition",
                message=f"A {b['status']} booking cannot be transitioned to {to_status}.",
                detail={"current_status": b["status"], "attempted": to_status}
            )

        cur.execute("UPDATE bookings SET status = %s WHERE booking_id = %s;", (to_status, booking_id))
        conn.commit()

@router.post("/{booking_id}/check-in", response_model=BookingOut)
def check_in(booking_id: int, user: UserContext = Depends(require_roles([RoleEnum.staff, RoleEnum.manager, RoleEnum.owner])), conn=Depends(get_db)):
    _transition_booking(booking_id, "confirmed", "checked_in", user, conn)
    return get_booking(booking_id, user, conn)

@router.post("/{booking_id}/check-out", response_model=BookingOut)
def check_out(booking_id: int, user: UserContext = Depends(require_roles([RoleEnum.staff, RoleEnum.manager, RoleEnum.owner])), conn=Depends(get_db)):
    _transition_booking(booking_id, "checked_in", "checked_out", user, conn)
    return get_booking(booking_id, user, conn)

@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: int, user: UserContext = Depends(get_current_user), conn=Depends(get_db)):
    _transition_booking(booking_id, "confirmed", "cancelled", user, conn)
    return get_booking(booking_id, user, conn)

@router.post("/{booking_id}/no-show", response_model=BookingOut)
def mark_no_show(booking_id: int, user: UserContext = Depends(require_roles([RoleEnum.staff, RoleEnum.manager, RoleEnum.owner])), conn=Depends(get_db)):
    _transition_booking(booking_id, "confirmed", "no_show", user, conn)
    return get_booking(booking_id, user, conn)

@router.get("/{booking_id}/payments", response_model=PaymentListOut)
def list_payments(booking_id: int, user: UserContext = Depends(get_current_user), conn=Depends(get_db)):
    booking = get_booking(booking_id, user, conn)
    with conn.cursor() as cur:
        cur.execute("SELECT payment_id AS id, booking_id, amount, method, paid_at FROM payments WHERE booking_id = %s ORDER BY paid_at ASC;", (booking_id,))
        rows = cur.fetchall()
        items = [
            PaymentOut(
                id=r["id"],
                booking_id=r["booking_id"],
                amount=f"{Decimal(r['amount']):.2f}",
                method=r["method"],
                paid_at=r["paid_at"].isoformat()
            )
            for r in rows
        ]
        return PaymentListOut(items=items, total_paid=booking.total_paid, balance=booking.balance)

@router.post("/{booking_id}/payments", response_model=PaymentOut)
def record_payment(
    booking_id: int,
    req: PaymentCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    user: UserContext = Depends(get_current_user),
    conn=Depends(get_db)
):
    booking = get_booking(booking_id, user, conn)
    pay_amount = Decimal(req.amount)
    cur_balance = Decimal(booking.balance)

    if pay_amount > cur_balance:
        raise APIError(status_code=409, code="amount_exceeded", message="Payment amount exceeds remaining balance.")

    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO payments (booking_id, amount, method, paid_at)
            VALUES (%s, %s, %s, NOW())
            RETURNING payment_id, booking_id, amount, method, paid_at;
        """, (booking_id, pay_amount, req.method.value))
        p = cur.fetchone()
        conn.commit()

        return PaymentOut(
            id=p["payment_id"],
            booking_id=p["booking_id"],
            amount=f"{Decimal(p['amount']):.2f}",
            method=p["method"],
            paid_at=p["paid_at"].isoformat()
        )

@router.post("/{booking_id}/review", response_model=ReviewOut, status_code=201)
def create_review(booking_id: int, req: ReviewCreate, user: UserContext = Depends(require_roles([RoleEnum.guest])), conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT booking_id, guest_id, status FROM bookings WHERE booking_id = %s;", (booking_id,))
        b = cur.fetchone()
        if not b or b["guest_id"] != user.guest_id:
            raise APIError(status_code=404, code="not_found", message="Booking not found.")

        if b["status"] != "checked_out":
            raise APIError(status_code=403, code="forbidden", message="Reviews are only permitted for checked-out stays.")

        try:
            cur.execute("""
                INSERT INTO reviews (booking_id, rating, comments, reviewed_at)
                VALUES (%s, %s, %s, NOW())
                RETURNING review_id, booking_id, rating, comments AS comment, reviewed_at;
            """, (booking_id, req.rating, req.comment))
            r = cur.fetchone()

            cur.execute("SELECT full_name FROM guests WHERE guest_id = %s;", (user.guest_id,))
            name = cur.fetchone()["full_name"].split()[0]

            conn.commit()
            return ReviewOut(
                id=r["review_id"],
                booking_id=r["booking_id"],
                rating=r["rating"],
                comment=r["comment"],
                guest_name=name,
                created_at=r["reviewed_at"].isoformat()
            )
        except UniqueViolation:
            conn.rollback()
            raise APIError(status_code=409, code="already_reviewed", message="This booking has already been reviewed.")