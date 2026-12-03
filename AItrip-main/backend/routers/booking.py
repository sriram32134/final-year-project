"""
Booking Router for AITrip.
Implements the strict 9-state booking workflow:
SEARCHED -> OFFER_SELECTED -> REVALIDATION_REQUIRED -> PENDING_USER_APPROVAL
-> SANDBOX_CONFIRMED | EXTERNAL_CHECKOUT | CONFIRMED | FAILED | CANCELLED.

Guarantees:
1. `CONFIRMED` requires genuine live production supplier evidence (never local DB record alone).
2. `SANDBOX_CONFIRMED` is strictly returned for Duffel test-mode (`duffel_test_*`) orders.
3. `EXTERNAL_CHECKOUT` records approved external redirect checkout without fabricating a PNR.
4. Idempotency protection prevents duplicate order submissions.
"""

import os
import uuid
import json
from datetime import datetime, timedelta, timezone
from typing import Optional, List
from fastapi import APIRouter, Query, HTTPException, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.db_models import BookingRecord
from backend.models.booking import (
    OfferRevalidationRequest,
    OfferRevalidationResponse,
    CreateOrderRequest,
    CreateOrderResponse,
    BookingRecordDTO,
)
from backend.providers.travel_provider import (
    UnifiedTravelService,
    FlightOfferItem,
    HotelOfferItem,
    DuffelFlightsProvider,
    AmadeusFlightProvider,
    get_provider_capabilities,
)
from backend.services.booking_link_service import (
    BookingLinkService,
    FlightSearchRequest,
    HotelSearchRequest,
    BookingRedirectOption,
    is_domain_allowed,
)

router = APIRouter(prefix="/api/booking", tags=["booking"])


@router.get("/capabilities")
async def booking_capabilities():
    """Returns transparent status of configured travel APIs and booking modes."""
    return get_provider_capabilities()


@router.get("/search-flights", response_model=List[FlightOfferItem])
async def search_flights_api(
    origin: str = Query(..., min_length=2, description="Departure city or airport"),
    destination: str = Query(..., min_length=2, description="Arrival city or destination"),
    departure_date: Optional[str] = Query(None, description="Departure date YYYY-MM-DD"),
    return_date: Optional[str] = Query(None, description="Optional return date YYYY-MM-DD"),
    passengers: int = Query(1, ge=1, le=9),
    cabin_class: str = Query("economy"),
):
    """Searches real flight offers via Duffel / Amadeus, or returns honest estimated corridors."""
    dep_date = departure_date or (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")
    return await UnifiedTravelService.search_flights(
        origin=origin,
        destination=destination,
        departure_date=dep_date,
        return_date=return_date,
        passengers=passengers,
        cabin_class=cabin_class,
    )


@router.get("/search-hotels", response_model=List[HotelOfferItem])
async def search_hotels_api(
    destination: str = Query(..., min_length=2, description="Destination city"),
    latitude: float = Query(20.0, description="Destination Latitude"),
    longitude: float = Query(78.0, description="Destination Longitude"),
    checkin_date: Optional[str] = Query(None, description="Check-in date YYYY-MM-DD"),
    checkout_date: Optional[str] = Query(None, description="Check-out date YYYY-MM-DD"),
    guests: int = Query(2, ge=1, le=10),
    rooms: int = Query(1, ge=1, le=5),
    tier: str = Query("Comfort (Curated Boutique)"),
):
    """Searches verified hotel properties via Geoapify GIS discovery."""
    now = datetime.now(timezone.utc)
    cin = checkin_date or (now + timedelta(days=14)).strftime("%Y-%m-%d")
    cout = checkout_date or (now + timedelta(days=18)).strftime("%Y-%m-%d")
    return await UnifiedTravelService.search_hotels(
        destination_name=destination,
        lat=latitude,
        lng=longitude,
        checkin_date=cin,
        checkout_date=cout,
        guests=guests,
        rooms=rooms,
        tier=tier,
    )


@router.post("/revalidate-offer", response_model=OfferRevalidationResponse)
async def revalidate_offer_api(req: OfferRevalidationRequest):
    """
    Revalidates offer status before user confirmation.
    - Duffel offers call GET /air/offers/{id} when configured.
    - Estimated / Geoapify discovery offers honestly return `external_checkout` mode without claiming live inventory locks.
    """
    base_price = float(req.expected_price_inr or 0.0)
    provider = (req.provider or "").lower()

    if provider == "duffel" and req.service_type == "flight" and DuffelFlightsProvider.is_configured():
        raw_id = req.offer_id.replace("duffel-", "", 1)
        duffel_check = await DuffelFlightsProvider.revalidate_offer(raw_id)
        if not duffel_check.get("valid"):
            return OfferRevalidationResponse(
                is_valid=False,
                state="FAILED",
                offer_id=req.offer_id,
                service_type=req.service_type,
                provider=req.provider,
                booking_mode="sandbox" if DuffelFlightsProvider.is_sandbox_token() else "production",
                is_live_api=True,
                current_price_inr=base_price,
                price_changed=False,
                requires_user_approval=False,
                message=duffel_check.get("error", "Duffel offer expired or unavailable."),
                cancellation_policy="Offer cannot be booked because it failed live supplier revalidation.",
                terms="Duffel API v2 live validation failed.",
            )

        live_price = float(duffel_check.get("price_inr") or base_price)
        mode = "sandbox" if DuffelFlightsProvider.is_sandbox_token() else "production"
        return OfferRevalidationResponse(
            is_valid=True,
            state="PENDING_USER_APPROVAL",
            offer_id=req.offer_id,
            service_type=req.service_type,
            provider=req.provider,
            booking_mode=mode,
            is_live_api=True,
            current_price_inr=live_price,
            price_changed=abs(live_price - base_price) > 1.0 if base_price > 0 else False,
            expires_at=duffel_check.get("expires_at"),
            requires_user_approval=True,
            message=f"Live price & seat availability verified via Duffel ({mode.upper()} mode).",
            cancellation_policy="Airline fare rules & 24h void rules apply per Duffel offer terms.",
            terms="Explicit user approval required before placing Duffel order.",
        )

    # Non-API providers (Geoapify GIS discovery, corridor estimator, external links)
    return OfferRevalidationResponse(
        is_valid=True,
        state="PENDING_USER_APPROVAL",
        offer_id=req.offer_id,
        service_type=req.service_type,
        provider=req.provider,
        booking_mode="external_checkout",
        is_live_api=False,
        current_price_inr=base_price,
        price_changed=False,
        requires_user_approval=True,
        message=(
            "Direct airline/hotel API booking is unavailable for this supplier. Proceeding will record your selection "
            "as EXTERNAL_CHECKOUT and open the official provider portal for final price check & payment."
        ),
        cancellation_policy="Verify exact cancellation policy on the external booking provider page before payment.",
        terms="External checkout via HTTPS-allowlisted travel partner.",
    )


def _dto_from_record(r: BookingRecord) -> BookingRecordDTO:
    evidence = None
    if r.supplier_evidence_json:
        try:
            evidence = json.loads(r.supplier_evidence_json)
        except Exception:
            evidence = None
    return BookingRecordDTO(
        id=r.id,
        trip_id=r.trip_id,
        service_type=r.service_type,
        offer_id=r.offer_id,
        provider=r.provider,
        booking_mode=r.booking_mode or "external_checkout",
        is_sandbox=bool(r.is_sandbox),
        supplier_reference=r.supplier_reference,
        supplier_evidence=evidence,
        idempotency_key=r.idempotency_key,
        status=r.status,
        customer_name=r.customer_name,
        customer_email=r.customer_email,
        customer_phone=r.customer_phone,
        item_title=r.item_title,
        departure_or_checkin=r.departure_or_checkin,
        arrival_or_checkout=r.arrival_or_checkout,
        passengers_or_guests=r.passengers_or_guests or 1,
        total_price_inr=r.total_price_inr,
        currency=r.currency or "INR",
        cancellation_policy=r.cancellation_policy,
        error_message=r.error_message,
        created_at=r.created_at.strftime("%Y-%m-%d %H:%M:%S UTC") if r.created_at else "",
    )


@router.post("/create-order", response_model=CreateOrderResponse)
async def create_booking_order(req: CreateOrderRequest, db: Session = Depends(get_db)):
    """
    Executes booking order workflow with strict truthfulness and idempotency:
    - Rejects unapproved submissions.
    - Deduplicates repeated requests using `idempotency_key`.
    - Places Duffel test orders ONLY when configured, labeling them `SANDBOX_CONFIRMED`.
    - Never returns `CONFIRMED` without genuine production supplier confirmation.
    """
    if not req.user_approved or not req.agreed_terms:
        raise HTTPException(
            status_code=400,
            detail="Explicit user approval and agreement to terms are required before executing a booking.",
        )

    # Idempotency protection: prevent duplicate bookings
    if req.idempotency_key:
        existing = (
            db.query(BookingRecord)
            .filter(BookingRecord.idempotency_key == req.idempotency_key)
            .filter(BookingRecord.status != "FAILED")
            .first()
        )
        if existing:
            ev = None
            if existing.supplier_evidence_json:
                try:
                    ev = json.loads(existing.supplier_evidence_json)
                except Exception:
                    ev = None
            return CreateOrderResponse(
                success=existing.status in ("SANDBOX_CONFIRMED", "CONFIRMED", "EXTERNAL_CHECKOUT"),
                status=existing.status,
                order_id=existing.id,
                provider=existing.provider,
                booking_mode=existing.booking_mode or "external_checkout",
                is_sandbox=bool(existing.is_sandbox),
                supplier_reference=existing.supplier_reference,
                supplier_evidence=ev,
                idempotency_reused=True,
                item_title=existing.item_title,
                total_price_inr=existing.total_price_inr,
                booking_date=existing.created_at.strftime("%Y-%m-%d %H:%M:%S UTC") if existing.created_at else "",
                customer_name=existing.customer_name,
                customer_email=existing.customer_email,
                summary=f"Idempotent replay of existing order ({existing.status}).",
                redirect_url=req.redirect_url if req.redirect_url and is_domain_allowed(req.redirect_url) else None,
            )

    order_id = f"ord-{uuid.uuid4().hex[:10]}"
    provider = (req.provider or "external").lower()
    booking_mode = "external_checkout"
    is_sandbox = False
    status = "EXTERNAL_CHECKOUT"
    supplier_ref: Optional[str] = None
    supplier_evidence: Optional[dict] = None
    error_message: Optional[str] = None

    safe_redirect_url = req.redirect_url if (req.redirect_url and is_domain_allowed(req.redirect_url)) else None

    if provider == "duffel" and req.service_type == "flight":
        if not DuffelFlightsProvider.is_configured():
            status = "FAILED"
            error_message = "Duffel API credentials are not configured on backend."
        else:
            raw_offer_id = req.offer_id.replace("duffel-", "", 1)
            allow_prod = os.getenv("ALLOW_DUFFEL_PRODUCTION_BOOKING", "false").lower() == "true"
            res = await DuffelFlightsProvider.create_order(
                raw_offer_id=raw_offer_id,
                customer_name=req.customer_name,
                customer_email=req.customer_email,
                customer_phone=req.customer_phone,
                passenger_details=req.passenger_details,
                allow_production=allow_prod,
            )
            if res.get("success"):
                is_sandbox = bool(res.get("is_sandbox", True))
                booking_mode = "sandbox" if is_sandbox else "production"
                status = res["status"]  # SANDBOX_CONFIRMED or CONFIRMED
                supplier_ref = res.get("booking_reference") or res.get("order_id")
                supplier_evidence = res.get("raw_response")
            else:
                status = "FAILED"
                booking_mode = "sandbox" if DuffelFlightsProvider.is_sandbox_token() else "production"
                error_message = res.get("error", "Duffel order creation failed.")
    else:
        # Honest external checkout — never fabricate a PNR or claim supplier confirmation
        booking_mode = "external_checkout"
        status = "EXTERNAL_CHECKOUT"
        supplier_ref = None
        supplier_evidence = {
            "mode": "external_checkout",
            "note": "No live supplier transaction executed locally. User directed to official allowlisted booking partner.",
            "redirect_url": safe_redirect_url,
        }

    record = BookingRecord(
        id=order_id,
        trip_id=req.trip_id,
        service_type=req.service_type,
        offer_id=req.offer_id,
        provider=req.provider,
        booking_mode=booking_mode,
        supplier_reference=supplier_ref,
        supplier_evidence_json=json.dumps(supplier_evidence) if supplier_evidence else None,
        is_sandbox=is_sandbox,
        idempotency_key=req.idempotency_key,
        status=status,
        customer_name=req.customer_name,
        customer_email=req.customer_email,
        customer_phone=req.customer_phone,
        item_title=req.item_title,
        departure_or_checkin=req.departure_or_checkin,
        arrival_or_checkout=req.arrival_or_checkout,
        passengers_or_guests=req.passengers_or_guests,
        total_price_inr=req.total_price_inr,
        currency="INR",
        payment_method=req.payment_method or booking_mode,
        error_message=error_message,
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database persistence failure: {str(e)}")

    if status == "FAILED":
        return CreateOrderResponse(
            success=False,
            status="FAILED",
            order_id=order_id,
            provider=req.provider,
            booking_mode=booking_mode,
            is_sandbox=is_sandbox,
            item_title=req.item_title,
            total_price_inr=req.total_price_inr,
            booking_date=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            customer_name=req.customer_name,
            customer_email=req.customer_email,
            summary=f"Booking failed: {error_message}",
            error=error_message,
        )

    summary = (
        f"Duffel Sandbox Order confirmed ({supplier_ref}) for {req.item_title}. NOT a live commercial ticket."
        if status == "SANDBOX_CONFIRMED"
        else f"Booking intent approved ({order_id}). Status: {status}. Complete final checkout directly on provider portal."
        if status == "EXTERNAL_CHECKOUT"
        else f"Production supplier order confirmed: {supplier_ref}."
    )

    return CreateOrderResponse(
        success=True,
        status=status,
        order_id=order_id,
        provider=req.provider,
        booking_mode=booking_mode,
        is_sandbox=is_sandbox,
        supplier_reference=supplier_ref,
        supplier_evidence=supplier_evidence,
        item_title=req.item_title,
        total_price_inr=req.total_price_inr,
        booking_date=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        customer_name=req.customer_name,
        customer_email=req.customer_email,
        summary=summary,
        redirect_url=safe_redirect_url,
    )


@router.get("/orders", response_model=List[BookingRecordDTO])
async def list_orders(trip_id: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(BookingRecord)
    if trip_id:
        query = query.filter(BookingRecord.trip_id == trip_id)
    records = query.order_by(BookingRecord.created_at.desc()).all()
    return [_dto_from_record(r) for r in records]


@router.post("/cancel-order/{order_id}")
async def cancel_order(order_id: str, db: Session = Depends(get_db)):
    record = db.query(BookingRecord).filter(BookingRecord.id == order_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Booking order not found")
    record.status = "CANCELLED"
    db.commit()
    return {"success": True, "order_id": order_id, "status": "CANCELLED"}


@router.get("/flight-links", response_model=List[BookingRedirectOption])
async def get_flight_links(
    origin: str = Query(..., min_length=2),
    destination: str = Query(..., min_length=2),
    departure_date: Optional[str] = Query(None),
    return_date: Optional[str] = Query(None),
    passengers: int = Query(1, ge=1, le=9),
    trip_id: Optional[str] = Query(None),
):
    dep_date = departure_date or (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")
    req = FlightSearchRequest(
        origin=origin,
        destination=destination,
        departure_date=dep_date,
        return_date=return_date,
        passengers=passengers,
    )
    return BookingLinkService.generate_flight_links(req, trip_id=trip_id)


@router.get("/hotel-links", response_model=List[BookingRedirectOption])
async def get_hotel_links(
    destination: str = Query(..., min_length=2),
    checkin_date: Optional[str] = Query(None),
    checkout_date: Optional[str] = Query(None),
    guests: int = Query(2, ge=1, le=10),
    hotel_name: Optional[str] = Query(None),
    trip_id: Optional[str] = Query(None),
):
    now = datetime.now(timezone.utc)
    cin = checkin_date or (now + timedelta(days=14)).strftime("%Y-%m-%d")
    cout = checkout_date or (now + timedelta(days=18)).strftime("%Y-%m-%d")
    req = HotelSearchRequest(
        destination=destination,
        checkin_date=cin,
        checkout_date=cout,
        guests=guests,
        hotel_name=hotel_name,
    )
    return BookingLinkService.generate_hotel_links(req, trip_id=trip_id)


@router.get("/validate-redirect")
async def validate_redirect_target(url: str = Query(..., description="Target external URL")):
    if not is_domain_allowed(url):
        raise HTTPException(
            status_code=400,
            detail="Unauthorized redirect target. The domain is not present in the AITrip approved travel provider allowlist.",
        )
    return {"allowed": True, "target": url}
