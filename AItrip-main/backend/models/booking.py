"""
AITrip Booking Data Models.
Defines real-world flight & hotel offer revalidation, reservation order creation,
persistence summaries, and supplier status representations.
"""

from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field

BookingStateType = Literal[
    "SEARCHED",
    "OFFER_SELECTED",
    "REVALIDATION_REQUIRED",
    "PENDING_USER_APPROVAL",
    "SANDBOX_CONFIRMED",
    "EXTERNAL_CHECKOUT",
    "CONFIRMED",
    "FAILED",
    "CANCELLED",
]


class OfferRevalidationRequest(BaseModel):
    offer_id: str
    service_type: str  # "flight" or "hotel"
    provider: str
    expected_price_inr: Optional[float] = None
    return_date: Optional[str] = None
    passengers: int = 1
    raw_offer_payload: Optional[Dict[str, Any]] = None


class OfferRevalidationResponse(BaseModel):
    is_valid: bool
    state: BookingStateType = "PENDING_USER_APPROVAL"
    offer_id: str
    service_type: str
    provider: str
    booking_mode: str = "external_checkout"  # "sandbox", "production", "external_checkout"
    is_live_api: bool = False
    current_price_inr: float
    price_changed: bool = False
    expires_at: Optional[str] = None
    requires_user_approval: bool = True
    message: str
    cancellation_policy: str
    terms: str


class CreateOrderRequest(BaseModel):
    trip_id: Optional[str] = None
    service_type: str  # "flight" or "hotel"
    offer_id: str
    provider: str
    customer_name: str = Field(..., min_length=2)
    customer_email: str = Field(..., min_length=5)
    customer_phone: Optional[str] = None
    item_title: str
    departure_or_checkin: Optional[str] = None
    arrival_or_checkout: Optional[str] = None
    passengers_or_guests: int = Field(default=1, ge=1, le=10)
    total_price_inr: float = Field(..., ge=0)
    special_requests: Optional[str] = None
    agreed_terms: bool = True
    user_approved: bool = True
    booking_mode: Optional[str] = None  # "sandbox", "production", "external_checkout"
    idempotency_key: Optional[str] = None
    redirect_url: Optional[str] = None
    passenger_details: Optional[List[Dict[str, Any]]] = None
    payment_method: Optional[str] = "authorized_checkout"


class CreateOrderResponse(BaseModel):
    success: bool
    status: BookingStateType
    order_id: str
    provider: str
    booking_mode: str = "external_checkout"
    is_sandbox: bool = False
    supplier_reference: Optional[str] = None
    supplier_evidence: Optional[Dict[str, Any]] = None
    idempotency_reused: bool = False
    item_title: str
    total_price_inr: float
    booking_date: str
    customer_name: str
    customer_email: str
    summary: str
    redirect_url: Optional[str] = None
    error: Optional[str] = None


class BookingRecordDTO(BaseModel):
    id: str
    trip_id: Optional[str] = None
    service_type: str
    offer_id: str
    provider: str
    booking_mode: str = "external_checkout"
    is_sandbox: bool = False
    supplier_reference: Optional[str] = None
    supplier_evidence: Optional[Dict[str, Any]] = None
    idempotency_key: Optional[str] = None
    status: str
    customer_name: str
    customer_email: str
    customer_phone: Optional[str] = None
    item_title: str
    departure_or_checkin: Optional[str] = None
    arrival_or_checkout: Optional[str] = None
    passengers_or_guests: int = 1
    total_price_inr: float
    currency: str = "INR"
    cancellation_policy: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str


# Legacy backward compatibility models
class FlightBookingRequest(BaseModel):
    from_city: str
    to_city: str
    date: str
    passengers: int = 1
    passenger_name: str = "Traveler"
    email: str = "traveler@example.com"
    phone: str = "9999999999"


class FlightBookingResponse(BaseModel):
    success: bool
    status: str
    booking_id: Optional[str] = None
    pnr: Optional[str] = None
    flight_number: Optional[str] = None
    from_city: Optional[str] = None
    to_city: Optional[str] = None
    date: Optional[str] = None
    passenger_name: Optional[str] = None
    seat: Optional[str] = None
    error: Optional[str] = None


class HotelBookingRequest(BaseModel):
    destination: str
    checkin_date: str
    checkout_date: str
    guests: int = 1
    guest_name: str = "Traveler"
    email: str = "traveler@example.com"
    phone: str = "9999999999"


class HotelBookingResponse(BaseModel):
    success: bool
    status: str
    booking_id: Optional[str] = None
    confirmation_reference: Optional[str] = None
    hotel_id: Optional[str] = None
    hotel_name: Optional[str] = None
    destination: Optional[str] = None
    checkin_date: Optional[str] = None
    checkout_date: Optional[str] = None
    guests: Optional[int] = None
    guest_name: Optional[str] = None
    room_type: Optional[str] = None
    price_per_night: Optional[float] = None
    total_price: Optional[float] = None
    error: Optional[str] = None
