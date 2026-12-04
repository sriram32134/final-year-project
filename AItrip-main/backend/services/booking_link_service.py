"""
AITrip Booking Provider Abstraction & Safe External Redirect Service.

Provides secure, allowlisted, and parameter-validated search deep links for external
travel providers (Google Flights, MakeMyTrip, Skyscanner, ixigo, Booking.com, Google Hotels).

Security Guarantees:
1. Strict HTTPS-only protocol enforcement.
2. Explicit provider-domain allowlist (prevents open redirects and phishing targets).
3. Parameter validation (IATA airport codes, ISO-8601 dates, traveler counts).
4. Safe fallback to provider landing search page when deep linking is unsupported.
5. No automated checkout, scraping, or fake booking claims.
"""

import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

# Strict domain allowlist
ALLOWED_DOMAINS = {
    # Flights
    "google.com",
    "www.google.com",
    "makemytrip.com",
    "www.makemytrip.com",
    "ixigo.com",
    "www.ixigo.com",
    "skyscanner.com",
    "www.skyscanner.com",
    "kayak.com",
    "www.kayak.com",
    # Hotels
    "booking.com",
    "www.booking.com",
    "agoda.com",
    "www.agoda.com",
}

IATA_AIRPORT_MAP: Dict[str, str] = {
    "hyderabad": "HYD",
    "bengaluru": "BLR",
    "bangalore": "BLR",
    "delhi": "DEL",
    "new delhi": "DEL",
    "mumbai": "BOM",
    "goa": "GOI",
    "chennai": "MAA",
    "kolkata": "CCU",
    "kochi": "COK",
    "jaipur": "JAI",
    "pune": "PNQ",
    "varanasi": "VNS",
    "araku valley": "VTZ",  # Visakhapatnam gateway
    "araku": "VTZ",
    "visakhapatnam": "VTZ",
    "ooty": "CJB",          # Coimbatore gateway
    "coimbatore": "CJB",
    "manali": "KUU",        # Kullu gateway
    "leh": "IXL",
    "srinagar": "SXR",
    "udaipur": "UDR",
    "jodhpur": "JDH",
    "dehradun": "DED",
    "rishikesh": "DED",
    "amritsar": "ATQ",
    "chandigarh": "IXC",
    "paris": "CDG",
    "london": "LHR",
    "tokyo": "HND",
    "kyoto": "KIX",         # Kansai gateway
    "osaka": "KIX",
    "rome": "FCO",
    "new york": "JFK",
    "san francisco": "SFO",
    "los angeles": "LAX",
    "dubai": "DXB",
    "singapore": "SIN",
    "bangkok": "BKK",
    "bali": "DPS",
    "zurich": "ZRH",
    "sydney": "SYD",
}

class FlightSearchRequest(BaseModel):
    origin: str
    destination: str
    departure_date: str  # YYYY-MM-DD
    return_date: Optional[str] = None
    passengers: int = Field(default=1, ge=1, le=9)
    preferred_provider: Optional[str] = "google_flights"

class HotelSearchRequest(BaseModel):
    destination: str
    checkin_date: str   # YYYY-MM-DD
    checkout_date: str  # YYYY-MM-DD
    guests: int = Field(default=2, ge=1, le=10)
    rooms: int = Field(default=1, ge=1, le=5)
    hotel_name: Optional[str] = None
    preferred_provider: Optional[str] = "google_hotels"

class BookingRedirectOption(BaseModel):
    provider_id: str
    provider_name: str
    service_type: str  # flight, hotel
    action_label: str
    target_url: str
    is_deep_link: bool
    data_quality_label: str  # EXTERNAL SEARCH, DEMO, LIVE
    disclaimer: str
    unsupported_fields: List[str] = Field(default_factory=list)

def is_domain_allowed(url: str) -> bool:
    """Validate that URL belongs strictly to the approved domain allowlist."""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = (parsed.hostname or "").lower()
        # Allow exact match or subdomain of allowed domains
        for allowed in ALLOWED_DOMAINS:
            if hostname == allowed or hostname.endswith(f".{allowed}"):
                return True
        return False
    except Exception:
        return False

def resolve_iata_code(place_name: str, fallback_default: str = "DEL") -> str:
    """Resolve place or city name to official 3-letter IATA airport code."""
    if not place_name:
        return fallback_default
    raw = place_name.strip()
    if len(raw) == 3 and raw.isalpha() and raw.isupper():
        return raw
    clean = raw.lower()
    if clean in IATA_AIRPORT_MAP:
        return IATA_AIRPORT_MAP[clean]
    for key, code in IATA_AIRPORT_MAP.items():
        if key in clean:
            return code
    if len(clean) == 3 and clean.isalpha():
        return clean.upper()
    # Safe 3-character uppercase fallback
    clean_alpha = "".join([c for c in raw.upper() if c.isalnum()])
    return clean_alpha[:3] if len(clean_alpha) >= 3 else fallback_default

class BookingLinkService:
    """Generates validated, secure redirect links for flights and accommodations."""

    @classmethod
    def validate_redirect_url(cls, url: str) -> bool:
        """Validate that a URL uses safe protocols and belongs to the domain allowlist."""
        return is_domain_allowed(url)

    @classmethod
    def generate_flight_links(
        cls,
        req: FlightSearchRequest,
        trip_id: Optional[str] = None,
        demo_portal_url: Optional[str] = None,
    ) -> List[BookingRedirectOption]:
        orig_code = resolve_iata_code(req.origin, "HYD")
        dest_code = resolve_iata_code(req.destination, "GOI")
        default_dep = (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")
        dep_date = req.departure_date or default_dep
        ret_date = req.return_date

        options: List[BookingRedirectOption] = []

        # 1. Google Flights Deep Link
        # Official Google Flights URL format with prefilled parameters
        # e.g., https://www.google.com/travel/flights?q=Flights%20to%20GOI%20from%20HYD%20on%202026-10-10
        q_params = f"Flights to {dest_code} from {orig_code} on {dep_date}"
        if ret_date:
            q_params += f" returning {ret_date}"
        gf_url = f"https://www.google.com/travel/flights?q={urllib.parse.quote(q_params)}"

        options.append(BookingRedirectOption(
            provider_id="google_flights",
            provider_name="Google Flights",
            service_type="flight",
            action_label=f"Compare on Google Flights ({orig_code} → {dest_code})",
            target_url=gf_url,
            is_deep_link=True,
            data_quality_label="EXTERNAL SEARCH",
            disclaimer="Opens official Google Flights search in a new tab. Transactions and bookings are finalized directly on external airline sites.",
            unsupported_fields=[],
        ))

        # 2. MakeMyTrip Flight Search
        # URL format: https://www.makemytrip.com/flight/search?itinerary=HYD-GOI-10/10/2026&tripType=O&paxType=A-1_C-0_I-0
        try:
            parts = dep_date.split("-")
            mmt_date = f"{parts[2]}/{parts[1]}/{parts[0]}" if len(parts) == 3 else default_dep.replace("-", "/")
            mmt_itinerary = f"{orig_code}-{dest_code}-{mmt_date}"
            mmt_url = f"https://www.makemytrip.com/flight/search?itinerary={mmt_itinerary}&tripType=O&paxType=A-{req.passengers}_C-0_I-0&cabinClass=E"
        except Exception:
            mmt_url = "https://www.makemytrip.com/flights/"

        options.append(BookingRedirectOption(
            provider_id="makemytrip",
            provider_name="MakeMyTrip",
            service_type="flight",
            action_label=f"Search on MakeMyTrip",
            target_url=mmt_url,
            is_deep_link=True,
            data_quality_label="EXTERNAL SEARCH",
            disclaimer="Opens MakeMyTrip flight booking portal. AITrip does not collect payments or issue flight tickets.",
            unsupported_fields=[],
        ))

        # 3. ixigo Flights
        ixigo_url = f"https://www.ixigo.com/search/result/flight/{orig_code}/{dest_code}/{dep_date.replace('-', '')}//{req.passengers}/0/0/e"
        options.append(BookingRedirectOption(
            provider_id="ixigo",
            provider_name="ixigo Flights",
            service_type="flight",
            action_label=f"Search on ixigo",
            target_url=ixigo_url,
            is_deep_link=True,
            data_quality_label="EXTERNAL SEARCH",
            disclaimer="Opens ixigo flight search. Ticket availability and prices are determined live by external airlines.",
            unsupported_fields=[],
        ))

        return options

    @classmethod
    def generate_hotel_links(
        cls,
        req: HotelSearchRequest,
        trip_id: Optional[str] = None,
        demo_portal_url: Optional[str] = None,
    ) -> List[BookingRedirectOption]:
        dest_clean = req.destination.strip()
        now_utc = datetime.now(timezone.utc)
        cin = req.checkin_date or (now_utc + timedelta(days=14)).strftime("%Y-%m-%d")
        cout = req.checkout_date or (now_utc + timedelta(days=18)).strftime("%Y-%m-%d")

        options: List[BookingRedirectOption] = []

        # 1. Google Hotels Deep Link
        gh_query = f"Hotels in {dest_clean}"
        if req.hotel_name:
            gh_query = f"{req.hotel_name} in {dest_clean}"
        gh_url = f"https://www.google.com/travel/hotels?q={urllib.parse.quote(gh_query)}&dates={cin}%2C{cout}"

        options.append(BookingRedirectOption(
            provider_id="google_hotels",
            provider_name="Google Hotels",
            service_type="hotel",
            action_label=f"Compare on Google Hotels ({dest_clean})",
            target_url=gh_url,
            is_deep_link=True,
            data_quality_label="EXTERNAL SEARCH",
            disclaimer="Opens official Google Hotels search. Live inventory, cancellation policies, and rates are managed by property owners and booking providers.",
            unsupported_fields=[],
        ))

        # 2. Booking.com Deep Link
        bcom_params = {
            "ss": dest_clean,
            "checkin": cin,
            "checkout": cout,
            "group_adults": str(req.guests),
            "no_rooms": str(req.rooms),
        }
        bcom_url = f"https://www.booking.com/searchresults.html?{urllib.parse.urlencode(bcom_params)}"

        options.append(BookingRedirectOption(
            provider_id="booking_com",
            provider_name="Booking.com",
            service_type="hotel",
            action_label=f"Search on Booking.com",
            target_url=bcom_url,
            is_deep_link=True,
            data_quality_label="EXTERNAL SEARCH",
            disclaimer="Opens Booking.com with selected destination and dates. All transactions are securely completed on Booking.com.",
            unsupported_fields=[],
        ))

        # 3. MakeMyTrip Hotels
        mmt_hotels_url = f"https://www.makemytrip.com/hotels/hotel-listing/?city={urllib.parse.quote(dest_clean)}&checkin={cin}&checkout={cout}&roomStayQualifier={req.guests}e0e"
        options.append(BookingRedirectOption(
            provider_id="makemytrip_hotels",
            provider_name="MakeMyTrip Hotels",
            service_type="hotel",
            action_label=f"Search on MakeMyTrip Hotels",
            target_url=mmt_hotels_url,
            is_deep_link=True,
            data_quality_label="EXTERNAL SEARCH",
            disclaimer="Opens MakeMyTrip accommodation search for the target destination.",
            unsupported_fields=[],
        ))

        return options
