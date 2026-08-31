from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field

# --- Enums ---
class RoleEnum(str, Enum):
    guest = "guest"
    staff = "staff"
    manager = "manager"
    owner = "owner"

class BookingStatusEnum(str, Enum):
    confirmed = "confirmed"
    checked_in = "checked_in"
    checked_out = "checked_out"
    cancelled = "cancelled"
    no_show = "no_show"

class PaymentMethodEnum(str, Enum):
    card = "card"
    upi = "upi"
    bank_transfer = "bank_transfer"
    cash = "cash"

# --- Base Schema ---
class BaseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

class PageMeta(BaseSchema):
    limit: int
    offset: int
    total: int

# --- Auth Schemas ---
class RegisterRequest(BaseSchema):
    email: EmailStr
    password: str = Field(..., min_length=10)
    full_name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = None

class LoginRequest(BaseSchema):
    email: EmailStr
    password: str

class RefreshRequest(BaseSchema):
    refresh_token: str

class TokenPair(BaseSchema):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int

class MeOut(BaseSchema):
    id: int
    email: EmailStr
    full_name: str
    role: RoleEnum
    property_id: Optional[int] = None

class UserContext(BaseSchema):
    account_id: int
    email: EmailStr
    role: RoleEnum
    property_id: Optional[int] = None
    guest_id: Optional[int] = None

# --- Property Schemas ---
class PropertyOut(BaseSchema):
    id: int
    name: str
    city: str
    stars: int

class RoomTypeOut(BaseSchema):
    name: str
    max_occupancy: int

class RoomOut(BaseSchema):
    id: int
    property_id: int
    room_number: str
    room_type: RoomTypeOut

class RoomPageOut(BaseSchema):
    items: List[RoomOut]
    meta: PageMeta

class AvailableRoomOut(BaseSchema):
    room_id: int
    room_number: str
    room_type: RoomTypeOut
    nights: int
    total_rate: str

class AvailabilityResponseOut(BaseSchema):
    property_id: int
    from_date: str
    to_date: str
    items: List[AvailableRoomOut]

# --- Payment & Review Schemas ---
class PaymentCreate(BaseSchema):
    amount: str
    method: PaymentMethodEnum
    reference: Optional[str] = None

class PaymentOut(BaseSchema):
    id: int
    booking_id: int
    amount: str
    method: PaymentMethodEnum
    reference: Optional[str] = None
    paid_at: str

class PaymentListOut(BaseSchema):
    items: List[PaymentOut]
    total_paid: str
    balance: str

class ReviewCreate(BaseSchema):
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=2000)

class ReviewOut(BaseSchema):
    id: int
    booking_id: int
    rating: int
    comment: Optional[str] = None
    guest_name: Optional[str] = None
    created_at: str

class ReviewPageOut(BaseSchema):
    items: List[ReviewOut]
    meta: PageMeta

# --- Booking Schemas ---
class BookingCreate(BaseSchema):
    room_id: int
    check_in: str
    check_out: str
    guests: int = Field(..., ge=1)
    guest_id: Optional[int] = None
    deposit: Optional[PaymentCreate] = None

class BookingOut(BaseSchema):
    id: int
    property_id: int
    room_id: int
    room_number: str
    guest_id: int
    guest_name: str
    check_in: str
    check_out: str
    nights: int
    guests: int
    status: BookingStatusEnum
    total_amount: str
    total_paid: str
    balance: str
    created_at: str

class BookingPageOut(BaseSchema):
    items: List[BookingOut]
    meta: PageMeta

# --- Report Schemas ---
class OccupancyRowOut(BaseSchema):
    property_id: int
    property_name: str
    month: str
    room_nights_available: int
    room_nights_sold: int
    occupancy_pct: str

class RateMetricRowOut(BaseSchema):
    property_id: int
    property_name: str
    month: str
    value: str

class RevenueRowOut(BaseSchema):
    property_id: int
    property_name: str
    month: str
    revenue: str

class RevenueReportOut(BaseSchema):
    items: List[RevenueRowOut]
    grand_total: str

# --- Guest Schemas ---
class GuestOut(BaseSchema):
    id: int
    email: EmailStr
    full_name: str
    phone: Optional[str] = None
    stay_count: int

class GuestPageOut(BaseSchema):
    items: List[GuestOut]
    meta: PageMeta