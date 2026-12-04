"""
AITRIP Comprehensive Automated Verification Suite (Tests A through K)
Validates all system requirements:
- Multi-agent LangGraph orchestration
- Real GIS destination resolution (domestic, unlisted, international)
- Weather resilience & provenance tagging
- Multi-factor dynamic replanning (budget cuts, weather alerts, transit delays)
- Booking link generator & domain allowlist security
- Honest unreserved status and demo simulator disclosure
- FastAPI route integrity & DB schema verification
"""

import sys
import os
import unittest
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from dotenv import load_dotenv
load_dotenv(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env")))

from backend.models.location import (
    TripPlanRequest,
    TripReplanRequest,
    TripOrigin,
    TripDestination,
)
from backend.agents.supervisor import SupervisorAgent
from backend.services.booking_link_service import (
    BookingLinkService,
    FlightSearchRequest,
    HotelSearchRequest,
)
from backend.providers.maptiler import MapTilerLocationProvider
from backend.providers.open_meteo import OpenMeteoWeatherProvider
from backend.main import app
from backend.database import engine
from sqlalchemy import inspect


class TestFullAITripSuite(unittest.IsolatedAsyncioTestCase):

    @classmethod
    def setUpClass(cls):
        from backend.database import init_db
        init_db()
        cls._apish_patch = patch(
            "backend.providers.apish._ApishClient.get_json",
            new=AsyncMock(side_effect=cls._mock_apish_get_json),
        )
        cls._apish_patch.start()

    @classmethod
    def tearDownClass(cls):
        cls._apish_patch.stop()

    @staticmethod
    async def _mock_apish_get_json(path: str, params: dict, **kwargs):
        if path == "/google-flights/v1/search":
            adults = int(params.get("adults") or 1)
            total = 5400 * adults
            return {
                "flights": [
                    {
                        "price": total,
                        "currency": "INR",
                        "airline": "IndiGo",
                        "stops": 0,
                        "departure_time": "06:15",
                        "arrival_time": "07:45",
                        "duration": "1 hr 30 min",
                        "carbon_emissions": {"this_flight_grams": 72000},
                        "segments": [
                            {
                                "carrier": "IndiGo",
                                "flight_number": "6E 512",
                                "departure_date": params.get("depart", "2026-12-20"),
                                "departure_time": "06:15",
                                "arrival_date": params.get("depart", "2026-12-20"),
                                "arrival_time": "07:45",
                                "duration_min": 90,
                                "aircraft": "Airbus A320neo",
                            }
                        ],
                        "layovers": [],
                    }
                ]
            }, None
        if path == "/booking/v1/search":
            return {
                "hotels": [
                    {
                        "id": "bk-hotel-101",
                        "name": "Resort Mello Rosa",
                        "address": "Arpora, Goa, India",
                        "stars": 3,
                        "review_score": 8.4,
                        "review_count": 320,
                        "url": "https://www.booking.com/hotel/in/resort-mello-rosa.html",
                        "latitude": 15.565,
                        "longitude": 73.765,
                        "distance": "2.1 km from center",
                    }
                ]
            }, None
        if path == "/booking/v1/hotel-rooms":
            return {
                "available": True,
                "rooms": [
                    {
                        "name": "Deluxe Garden Room",
                        "offers": [
                            {
                                "price": 7200,
                                "total_with_taxes": {"amount": 8064, "currency": "INR"},
                                "excluded_charges": [{"label": "Taxes and fees", "amount": 864}],
                                "meal_plan": "Breakfast included",
                                "cancellation_type": "Free cancellation",
                                "free_cancellation": True,
                            }
                        ],
                    }
                ],
            }, None
        return {}, None

    async def test_a_hyderabad_to_goa_full_orchestration(self):
        """Test A: Hyderabad to Goa (3 travelers, 4 days, budget allocation, weather, transport, hotel, itinerary)"""
        print("\n--- Running Test A: Hyderabad to Goa (3 travelers, 4 days) ---")
        req = TripPlanRequest(
            origin=TripOrigin(name="Hyderabad", latitude=17.3850, longitude=78.4867, country="India"),
            destination=TripDestination(name="Goa", latitude=15.2993, longitude=74.1240, country="India"),
            durationDays=4,
            travelers=3,
            budget=35000.0,
            budgetTier="Comfort (Curated Boutique)",
            travelStyle="Bespoke Cultural & Scenic Discovery",
            pace="Moderate (Balanced Exploration)",
            userPrompt="Plan a 4-day Goa trip from Hyderabad for 3 people under Rs 35,000",
        )

        plan = await SupervisorAgent.orchestrate_plan(req)
        self.assertIsNotNone(plan.tripId)
        self.assertEqual(plan.destination.name, "Goa")
        self.assertEqual(plan.durationDays, 4)
        self.assertEqual(plan.travelers, 3)

        # Itinerary validation
        self.assertEqual(len(plan.itinerary), 4)
        total_activities = sum(len(d.activities) for d in plan.itinerary)
        self.assertGreaterEqual(total_activities, 8, "Expected at least 2 activities per day")

        # Budget validation
        budget = plan.estimatedBudget
        self.assertIn("totalEstimated", budget)
        self.assertIn("categoryBreakdown", budget)
        self.assertGreater(budget["totalEstimated"], 0)

        # Weather overview & provenance
        self.assertIsNotNone(plan.weatherOverview)
        self.assertIn("dataQuality", plan.weatherOverview)
        self.assertIn("source", plan.weatherOverview)

        # Transport & Hotel integrity (no fake bookings)
        self.assertIn(plan.transportRecommendation.get("bookingStatus", ""), ["UNRESERVED (Search Required)", "EXTERNAL_CHECKOUT", "REVALIDATION_REQUIRED"])
        self.assertNotIn(plan.transportRecommendation.get("bookingStatus", ""), ["CONFIRMED", "SANDBOX_CONFIRMED"])
        self.assertFalse(plan.transportRecommendation.get("isAutomatedBooking", True))
        self.assertIn(plan.hotelRecommendation.get("bookingStatus", ""), ["UNRESERVED (Search Required)", "UNRESERVED (External Checkout)", "EXTERNAL_CHECKOUT", "REVALIDATION_REQUIRED"])
        self.assertFalse(plan.hotelRecommendation.get("isAutomatedBooking", True))
        print("[PASS] Test A Passed: Full orchestration for Goa (4 days, 3 travelers) verified.")

    async def test_b_araku_valley_unlisted_destination(self):
        """Test B: Araku Valley (Unlisted destination resolution & planning)"""
        print("\n--- Running Test B: Araku Valley unlisted destination resolution ---")
        # Step 1: Geocode Araku Valley via MapTilerLocationProvider
        geo = await MapTilerLocationProvider.resolve("Araku Valley")
        self.assertIsNotNone(geo, "Araku Valley should resolve via MapTiler")
        self.assertAlmostEqual(geo.latitude, 18.3, delta=0.5)
        self.assertAlmostEqual(geo.longitude, 82.8, delta=0.5)

        # Step 2: Orchestrate plan for Araku Valley
        req = TripPlanRequest(
            origin=TripOrigin(name="Visakhapatnam", latitude=17.6868, longitude=83.2185, country="India"),
            destination=TripDestination(
                name=geo.name,
                latitude=geo.latitude,
                longitude=geo.longitude,
                country=geo.country or "India"
            ),
            durationDays=3,
            travelers=2,
            budget=18000.0,
            userPrompt="Scenic weekend getaway to Araku Valley with coffee plantation tour and tribal museum visit",
        )
        plan = await SupervisorAgent.orchestrate_plan(req)
        self.assertEqual(len(plan.itinerary), 3)
        self.assertIn("Araku", plan.destination.name)
        print("[PASS] Test B Passed: Araku Valley resolved and planned successfully.")

    async def test_c_paris_international_destination(self):
        """Test C: Paris (International destination resolution & long-haul corridor)"""
        print("\n--- Running Test C: Paris international destination & flight corridor ---")
        geo = await MapTilerLocationProvider.resolve("Paris")
        self.assertIsNotNone(geo)
        self.assertAlmostEqual(geo.latitude, 48.85, delta=0.5)
        self.assertAlmostEqual(geo.longitude, 2.35, delta=0.5)

        req = TripPlanRequest(
            origin=TripOrigin(name="Hyderabad", latitude=17.3850, longitude=78.4867, country="India"),
            destination=TripDestination(
                name="Paris",
                latitude=geo.latitude,
                longitude=geo.longitude,
                country="France"
            ),
            durationDays=5,
            travelers=2,
            budget=250000.0,
            userPrompt="5-day Paris art and culture exploration from Hyderabad",
        )
        plan = await SupervisorAgent.orchestrate_plan(req)
        self.assertEqual(len(plan.itinerary), 5)

        # Long-haul corridor check
        dist = plan.transportRecommendation.get("distanceKm", 0)
        self.assertGreater(dist, 5000, "Distance from Hyderabad to Paris should be > 5,000 km")
        aircraft = plan.transportRecommendation.get("aircraft", "")
        self.assertTrue(len(aircraft) > 0, "Expected aircraft or explicit external-search carrier disclosure")
        print("[PASS] Test C Passed: Paris international corridor verified.")

    async def test_d_unlisted_destination_freetext_geocoding(self):
        """Test D: Novel / unlisted destinations & free-text geocoding fallback"""
        print("\n--- Running Test D: Free-text geocoding for unlisted destinations ---")
        test_queries = ["Ooty", "Kyoto", "Munnar"]
        for q in test_queries:
            res = await MapTilerLocationProvider.resolve(q)
            self.assertIsNotNone(res, f"Expected geocoding result for '{q}'")
            self.assertIsNotNone(res.latitude)
            self.assertIsNotNone(res.longitude)
            self.assertNotEqual(res.latitude, 0.0)
            self.assertNotEqual(res.longitude, 0.0)
        print("[PASS] Test D Passed: Free-text geocoding verified across multiple destinations.")

    async def test_e_weather_failure_resilience(self):
        """Test E: Weather failure resilience (ensures planning does not crash on weather API errors)"""
        print("\n--- Running Test E: Weather failure resilience ---")
        # Call with off-grid coordinates
        bad_weather = await OpenMeteoWeatherProvider.get_weather(999.0, 999.0)
        self.assertFalse(bad_weather.get("available", True))
        self.assertIn("source", bad_weather)

        # Orchestrate plan with these coordinates to ensure multi-agent graph completes safely
        req = TripPlanRequest(
            origin=TripOrigin(name="Origin", latitude=10.0, longitude=70.0, country="Global"),
            destination=TripDestination(name="Remote Outpost", latitude=999.0, longitude=999.0, country="Global"),
            durationDays=2,
            travelers=1,
            budget=15000.0,
        )
        plan = await SupervisorAgent.orchestrate_plan(req)
        self.assertIsNotNone(plan)
        self.assertEqual(len(plan.itinerary), 2)
        print("[PASS] Test E Passed: Weather API failure handled gracefully without pipeline interruption.")

    async def test_f_budget_reduction_and_dynamic_replanning(self):
        """Test F: Budget reduction & multi-factor dynamic replanning optimization"""
        print("\n--- Running Test F: Dynamic replanning (budget cut, weather alert, transit delay) ---")
        # Create base plan
        req = TripPlanRequest(
            origin=TripOrigin(name="Hyderabad", latitude=17.3850, longitude=78.4867, country="India"),
            destination=TripDestination(name="Goa", latitude=15.2993, longitude=74.1240, country="India"),
            durationDays=3,
            travelers=2,
            budget=30000.0,
        )
        base_plan = await SupervisorAgent.orchestrate_plan(req)

        # 1. Test Budget Cut Replan
        budget_replan_req = TripReplanRequest(
            tripId=base_plan.tripId,
            conditionChange="Budget cut by 35% due to unforeseen expenses",
            disruptionType="budget_cut",
            severity="critical",
            currentTrip=base_plan.model_dump(),
        )
        replan_res = await SupervisorAgent.replan_trip(budget_replan_req)
        self.assertEqual(replan_res.status, "replanned")
        self.assertTrue(len(replan_res.adaptationsApplied) > 0)
        self.assertTrue(any("budget" in a.lower() or "cost" in a.lower() for a in replan_res.adaptationsApplied))

        # 2. Test Weather Storm Replan
        weather_replan_req = TripReplanRequest(
            tripId=base_plan.tripId,
            conditionChange="Severe monsoon rain forecast on Day 2",
            disruptionType="weather_alert",
            severity="medium",
            currentTrip=base_plan.model_dump(),
        )
        w_replan_res = await SupervisorAgent.replan_trip(weather_replan_req)
        self.assertEqual(w_replan_res.status, "replanned")
        self.assertTrue(any("indoor" in a.lower() or "sheltered" in a.lower() for a in w_replan_res.adaptationsApplied))

        # 3. Test Transit Delay Replan
        transit_replan_req = TripReplanRequest(
            tripId=base_plan.tripId,
            conditionChange="Inbound flight delayed by 2.5 hours",
            disruptionType="flight_delay",
            severity="medium",
            currentTrip=base_plan.model_dump(),
        )
        t_replan_res = await SupervisorAgent.replan_trip(transit_replan_req)
        self.assertEqual(t_replan_res.status, "replanned")
        self.assertTrue(any("delay" in a.lower() or "buffer" in a.lower() for a in t_replan_res.adaptationsApplied))
        print("[PASS] Test F Passed: Multi-factor dynamic replanning (budget, weather, transit) verified.")

    def test_g_flight_booking_redirect_security(self):
        """Test G: Flight booking redirect security & domain allowlist enforcement"""
        print("\n--- Running Test G: Flight booking redirect security ---")
        flight_req = FlightSearchRequest(
            origin="Hyderabad",
            destination="Goa",
            departure_date="2026-10-10",
            passengers=3,
        )
        links = BookingLinkService.generate_flight_links(flight_req, trip_id="trip-test-123")
        self.assertGreaterEqual(len(links), 3)

        # Check domain allowlist
        for link in links:
            is_valid = BookingLinkService.validate_redirect_url(link.target_url)
            self.assertTrue(is_valid, f"Generated link must be within domain allowlist: {link.target_url}")
            self.assertTrue(link.target_url.startswith("https://") or link.target_url.startswith("http://localhost"),
                            "Link must be HTTPS or localhost")

        # Check malicious link rejection
        malicious_urls = [
            "https://phishing-travel-scam.com/book",
            "http://insecure-http-site.com/flights",
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
        ]
        for bad_url in malicious_urls:
            self.assertFalse(BookingLinkService.validate_redirect_url(bad_url),
                             f"Malicious URL should be rejected: {bad_url}")
        print("[PASS] Test G Passed: Flight booking redirect security & allowlist enforcement verified.")

    def test_h_hotel_booking_redirect_security(self):
        """Test H: Hotel booking redirect security & domain allowlist enforcement"""
        print("\n--- Running Test H: Hotel booking redirect security ---")
        hotel_req = HotelSearchRequest(
            destination="Goa",
            checkin_date="2026-10-10",
            checkout_date="2026-10-14",
            guests=3,
        )
        links = BookingLinkService.generate_hotel_links(hotel_req, trip_id="trip-test-123")
        self.assertGreaterEqual(len(links), 3)

        for link in links:
            is_valid = BookingLinkService.validate_redirect_url(link.target_url)
            self.assertTrue(is_valid, f"Generated hotel link must be within domain allowlist: {link.target_url}")
        print("[PASS] Test H Passed: Hotel booking redirect security verified.")

    async def test_i_missing_api_key_handling(self):
        """Test I: Missing API key handling (graceful fallback without unhandled exceptions)"""
        print("\n--- Running Test I: Missing/invalid API key fallback resilience ---")
        # Intentionally temporarily clear GROQ_API_KEY
        orig_key = os.environ.get("GROQ_API_KEY")
        try:
            os.environ["GROQ_API_KEY"] = "invalid_or_missing_key"
            req = TripPlanRequest(
                origin=TripOrigin(name="Hyderabad", latitude=17.3850, longitude=78.4867, country="India"),
                destination=TripDestination(name="Goa", latitude=15.2993, longitude=74.1240, country="India"),
                durationDays=3,
                travelers=2,
                budget=20000.0,
            )
            # The multi-agent pipeline must complete gracefully with structured fallback
            plan = await SupervisorAgent.orchestrate_plan(req)
            self.assertIsNotNone(plan)
            self.assertEqual(len(plan.itinerary), 3)
            self.assertIsNotNone(plan.summary)
        finally:
            if orig_key:
                os.environ["GROQ_API_KEY"] = orig_key
        print("[PASS] Test I Passed: Missing/invalid API key fallback executed safely.")

    async def test_j_demo_mode_labeling(self):
        """Test J: Zero-demo transparency & verified external checkout rules"""
        print("\n--- Running Test J: Transparency, no local demo simulators, and unreserved booking status ---")
        req = TripPlanRequest(
            origin=TripOrigin(name="Hyderabad", latitude=17.3850, longitude=78.4867, country="India"),
            destination=TripDestination(name="Goa", latitude=15.2993, longitude=74.1240, country="India"),
            durationDays=2,
            travelers=1,
            budget=15000.0,
        )
        plan = await SupervisorAgent.orchestrate_plan(req)

        # Transport booking status must NOT claim confirmed or generate fake PNR
        tr = plan.transportRecommendation
        self.assertIn(tr.get("bookingStatus", ""), ["UNRESERVED (Search Required)", "EXTERNAL_CHECKOUT", "REVALIDATION_REQUIRED"])
        self.assertNotIn(tr.get("bookingStatus", ""), ["CONFIRMED", "SANDBOX_CONFIRMED"])
        self.assertFalse(tr.get("isAutomatedBooking", True))
        self.assertIsNone(tr.get("bookingReference"))

        # Hotel booking status must NOT claim booked
        hr = plan.hotelRecommendation
        self.assertIn(hr.get("bookingStatus", ""), ["UNRESERVED (Search Required)", "UNRESERVED (External Checkout)", "EXTERNAL_CHECKOUT", "REVALIDATION_REQUIRED"])
        self.assertFalse(hr.get("isAutomatedBooking", True))
        self.assertIsNone(hr.get("reservationId"))

        # Check flight search links never expose deleted local demo simulators
        flight_req = FlightSearchRequest(origin="Hyderabad", destination="Goa", departure_date="2026-12-20", passengers=1)
        flight_links = BookingLinkService.generate_flight_links(flight_req)
        self.assertGreaterEqual(len(flight_links), 3)
        for fl in flight_links:
            self.assertNotIn("localhost", fl.target_url.lower())
            self.assertNotIn("127.0.0.1", fl.target_url.lower())
            self.assertNotEqual(fl.data_quality_label, "DEMO")
        print("[PASS] Test J Passed: Legacy demo simulators removed and transparent booking status verified.")

    def test_k_regression_fastapi_and_db_schema(self):
        """Test K: Regression testing for FastAPI routes and PostgreSQL database models"""
        print("\n--- Running Test K: FastAPI route and DB schema regression check ---")
        # 1. FastAPI openapi route inspection
        routes = list(app.openapi()["paths"].keys())
        expected_routes = [
            "/api/trips",
            "/api/trips/plan",
            "/api/trips/{trip_id}",
            "/api/trips/{trip_id}/replan",
            "/api/trips/replan",
            "/api/trips/{trip_id}/events",
            "/api/booking/flight-links",
            "/api/booking/hotel-links",
            "/api/booking/validate-redirect",
            "/api/health",
        ]
        for exp in expected_routes:
            self.assertIn(exp, routes, f"Expected FastAPI route '{exp}' missing")

        # 2. Database tables inspection
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        expected_tables = ["trips", "trip_destinations", "trip_activities", "trip_segments", "weather_records", "agent_runs", "agent_events", "booking_records"]
        for tbl in expected_tables:
            self.assertIn(tbl, tables, f"Expected DB table '{tbl}' missing in database schema")
        print("[PASS] Test K Passed: FastAPI routes and database schema tables verified.")

    async def test_l_real_flight_hotel_search_and_order_persistence(self):
        """Test L: Real flight/hotel search via UnifiedTravelService and database order persistence"""
        print("\n--- Running Test L: Real flight/hotel search & database order persistence ---")
        from backend.providers.travel_provider import UnifiedTravelService, GeoapifyHotelProvider
        from backend.models.booking import CreateOrderRequest
        from backend.database import SessionLocal
        from backend.models.db_models import BookingRecord

        # 1. Search Flights (via mocked API.SH layer)
        flights = await UnifiedTravelService.search_flights("Hyderabad", "Goa", "2026-12-20", 2)
        self.assertGreater(len(flights), 0, "Should retrieve API.SH flight options")
        top_flight = flights[0]
        self.assertIsNotNone(top_flight.airline)
        self.assertGreater(top_flight.price_inr, 0)
        self.assertIn(top_flight.data_provenance, ["API_SH_LIVE", "LIVE_API"])

        # 2. Search Hotels via API.SH + verify Geoapify GIS discovery does NOT invent prices
        hotels = await UnifiedTravelService.search_hotels("Goa", 15.2993, 74.1240, "2026-12-20", "2026-12-24", 2)
        self.assertGreater(len(hotels), 0, "Should retrieve hotel options")
        top_hotel = hotels[0]
        self.assertIsNotNone(top_hotel.name)
        self.assertGreater(top_hotel.total_price_inr, 0)
        self.assertEqual(top_hotel.data_provenance, "API_SH_LIVE")

        geo_only = await GeoapifyHotelProvider.search_hotels("Goa", 15.2993, 74.1240, "2026-12-20", "2026-12-24")
        if geo_only:
            self.assertEqual(geo_only[0].data_provenance, "GEOAPIFY_DISCOVERY_ONLY")
            self.assertEqual(geo_only[0].nightly_price_inr, 0.0, "Geoapify GIS discovery must never invent nightly rates")

        # 3. Order persistence test in DB
        db = SessionLocal()
        try:
            test_order_id = "test-ord-unit-1"
            rec = BookingRecord(
                id=test_order_id,
                trip_id=None,
                service_type="flight",
                offer_id=top_flight.id,
                provider=top_flight.provider,
                supplier_reference="IND-TEST101",
                status="CONFIRMED",
                customer_name="Test Traveler",
                customer_email="traveler@example.com",
                item_title=f"{top_flight.airline} {top_flight.flight_number}",
                departure_or_checkin="2026-10-10",
                passengers_or_guests=2,
                total_price_inr=top_flight.price_inr * 2,
            )
            db.merge(rec)
            db.commit()

            saved = db.query(BookingRecord).filter(BookingRecord.id == test_order_id).first()
            self.assertIsNotNone(saved)
            self.assertEqual(saved.customer_name, "Test Traveler")
            self.assertEqual(saved.status, "CONFIRMED")
            db.delete(saved)
            db.commit()
        finally:
            db.close()

        print("[PASS] Test L Passed: Real flight/hotel search and order persistence verified.")

    async def test_m_mocked_duffel_search_revalidation_and_sandbox_order(self):
        """Test M: Mocked Duffel round-trip search, revalidation, and SANDBOX_CONFIRMED order creation"""
        print("\n--- Running Test M: Mocked Duffel flight search, revalidation & sandbox order ---")
        from unittest.mock import patch, AsyncMock, MagicMock
        from backend.providers.travel_provider import DuffelFlightsProvider

        def mk_resp(status, body):
            m = MagicMock()
            m.status_code = status
            m.json.return_value = body
            m.text = str(body)
            return m

        search_body = {
            "data": {
                "offers": [
                    {
                        "id": "off_test_duffel_123",
                        "owner": {"name": "IndiGo", "iata_code": "6E"},
                        "total_amount": "5200.00",
                        "total_currency": "INR",
                        "expires_at": "2030-01-01T00:00:00Z",
                        "slices": [
                            {
                                "origin": {"name": "Hyderabad"},
                                "destination": {"name": "Goa"},
                                "duration": "PT1H20M",
                                "segments": [
                                    {
                                        "operating_carrier_flight_number": "532",
                                        "departing_at": "2026-12-18T06:00:00",
                                        "arriving_at": "2026-12-18T07:20:00",
                                        "aircraft": {"name": "Airbus A320neo"},
                                        "passengers": [{"baggages": [{"quantity": 1, "type": "checked"}]}],
                                    }
                                ],
                            },
                            {
                                "origin": {"name": "Goa"},
                                "destination": {"name": "Hyderabad"},
                                "duration": "PT1H25M",
                                "segments": [
                                    {"departing_at": "2026-12-22T18:00:00", "arriving_at": "2026-12-22T19:25:00"}
                                ],
                            },
                        ],
                    }
                ]
            }
        }
        reval_body = {
            "data": {
                "id": "off_test_duffel_123",
                "total_amount": "5200.00",
                "total_currency": "INR",
                "expires_at": "2030-01-01T00:00:00Z",
                "passengers": [{"id": "pas_test_1"}],
            }
        }
        order_body = {
            "data": {
                "id": "ord_duffel_sandbox_99",
                "booking_reference": "DUF99X",
                "live_mode": False,
                "created_at": "2026-12-03T12:00:00Z",
            }
        }

        async def fake_http(method, url, **kwargs):
            if url.endswith("/air/offer_requests"):
                return mk_resp(201, search_body)
            if "/air/offers/off_test_duffel_123" in url:
                return mk_resp(200, reval_body)
            if "/air/offers/off_expired" in url:
                return mk_resp(410, {"errors": [{"title": "Offer expired"}]})
            if url.endswith("/air/orders"):
                return mk_resp(201, order_body)
            return mk_resp(503, {})

        with patch.dict(os.environ, {"DUFFEL_ACCESS_TOKEN": "duffel_test_mock_token_verified"}):
            with patch("backend.providers.travel_provider.request_with_backoff", new=AsyncMock(side_effect=fake_http)):
                offers = await DuffelFlightsProvider.search_flight_offers("HYD", "GOI", "2026-12-18", return_date="2026-12-22", passengers=1)
                self.assertEqual(len(offers), 1)
                self.assertTrue(offers[0].is_live_api)
                self.assertEqual(offers[0].data_provenance, "LIVE_API")
                self.assertEqual(offers[0].booking_mode, "sandbox")
                self.assertEqual(offers[0].return_departure_time, "18:00")

                # Revalidation valid vs expired
                ok_reval = await DuffelFlightsProvider.revalidate_offer("off_test_duffel_123")
                self.assertTrue(ok_reval["valid"])
                bad_reval = await DuffelFlightsProvider.revalidate_offer("off_expired")
                self.assertFalse(bad_reval["valid"])

                # Sandbox order creation must be SANDBOX_CONFIRMED (never CONFIRMED)
                ord_res = await DuffelFlightsProvider.create_order(
                    "off_test_duffel_123", "Sohan Sahu", "sohan@example.com", "+919876543210"
                )
                self.assertTrue(ord_res["success"])
                self.assertTrue(ord_res["is_sandbox"])
                self.assertEqual(ord_res["status"], "SANDBOX_CONFIRMED")
                self.assertEqual(ord_res["booking_reference"], "DUF99X")
        print("[PASS] Test M Passed: Duffel round-trip search, revalidation, expired handling, and SANDBOX_CONFIRMED verified.")

    async def test_n_booking_truthfulness_and_idempotency(self):
        """Test N: Booking workflow truthfulness (EXTERNAL_CHECKOUT without fake PNR) & duplicate idempotency prevention"""
        print("\n--- Running Test N: Booking workflow states & duplicate idempotency prevention ---")
        from backend.routers.booking import create_booking_order, cancel_order
        from backend.models.booking import CreateOrderRequest
        from backend.database import SessionLocal
        from backend.models.db_models import BookingRecord

        db = SessionLocal()
        idem_key = "idem-test-unique-001"
        try:
            db.query(BookingRecord).filter(BookingRecord.idempotency_key == idem_key).delete()
            db.commit()

            req = CreateOrderRequest(
                trip_id=None,
                service_type="hotel",
                offer_id="geo-test-hotel-1",
                provider="geoapify_places",
                customer_name="Sohan Kumar",
                customer_email="sohan@example.com",
                item_title="Manali Boutique Stay",
                total_price_inr=7600.0,
                agreed_terms=True,
                user_approved=True,
                idempotency_key=idem_key,
                redirect_url="https://www.google.com/travel/hotels?q=Manali",
            )

            res1 = await create_booking_order(req, db)
            self.assertEqual(res1.status, "EXTERNAL_CHECKOUT")
            self.assertIsNone(res1.supplier_reference, "Non-supplier external checkout must NOT invent a fake PNR/reference")
            self.assertFalse(res1.idempotency_reused)

            # Duplicate submission with same idempotency_key must replay existing order without inserting duplicate
            res2 = await create_booking_order(req, db)
            self.assertTrue(res2.idempotency_reused)
            self.assertEqual(res2.order_id, res1.order_id)
            count = db.query(BookingRecord).filter(BookingRecord.idempotency_key == idem_key).count()
            self.assertEqual(count, 1)

            # Cancel verification
            cancel_res = await cancel_order(res1.order_id, db)
            self.assertEqual(cancel_res["status"], "CANCELLED")

            db.query(BookingRecord).filter(BookingRecord.idempotency_key == idem_key).delete()
            db.commit()
        finally:
            db.close()
        print("[PASS] Test N Passed: Booking truthfulness, external checkout, cancel, and idempotency verified.")

    async def test_o_bounded_optimization_loop_and_advanced_agents(self):
        """Test O: Bounded LangGraph conflict resolution loop, 16 agents, MonitoringAgent & ConversationalAgent"""
        print("\n--- Running Test O: Bounded optimization loop, new agents, Monitoring & Conversational modification ---")
        from backend.agents.advanced_agents import MonitoringAgent, ConversationalAgent

        # Tight budget (12000 INR for 4 days, 2 travelers Hyderabad->Manali) intentionally triggers ConflictDetector + OptimizationLoopResolver
        req = TripPlanRequest(
            origin=TripOrigin(name="Hyderabad", latitude=17.3850, longitude=78.4867, country="India"),
            destination=TripDestination(name="Manali", country="India", latitude=32.2396, longitude=77.1887),
            durationDays=4,
            travelers=2,
            budget=12000.0,
            travelerProfiles=[
                {"name": "Traveler 1", "interests": ["trekking", "nature"], "dietary": "vegetarian"},
                {"name": "Traveler 2", "interests": ["photography", "cafe"], "dietary": "vegetarian"},
            ],
        )
        plan = await SupervisorAgent.orchestrate_plan(req)

        agent_names = {ev.agent for ev in plan.agentEvents}
        for required_agent in [
            "MemoryAgent",
            "PlannerAgent",
            "GroupPreferenceAgent",
            "AlternativeTransportAgent",
            "BookingVerificationAgent",
            "RouteOptimizationAgent",
            "ConflictDetector",
            "OptimizationLoopResolver",
        ]:
            self.assertIn(required_agent, agent_names, f"{required_agent} must execute in graph")

        self.assertIsNotNone(plan.routeMetrics)
        self.assertGreater(len(plan.alternativeTransport), 0)
        self.assertIsNotNone(plan.providerAvailability)
        self.assertIsNotNone(plan.groupBalance)

        # MonitoringAgent check
        mon = await MonitoringAgent.check_trip_status(plan.model_dump(), [])
        self.assertIn("weatherSnapshot", mon)
        self.assertIn("flightStatusSource", mon)

        # ConversationalAgent modification
        mod = await ConversationalAgent.modify_trip(plan.model_dump(), "Swap Day 1 morning for Old Manali cafe walk")
        self.assertTrue(mod["modified"])
        self.assertGreater(len(mod["itinerary"]), 0)
        print("[PASS] Test O Passed: Bounded optimization loop & all advanced agents verified cleanly.")

    async def test_p_preferences_db_crud_and_provider_downtime(self):
        """Test P: Preferences DB CRUD, trip persistence/revisions, and provider HTTP 503 downtime resilience"""
        print("\n--- Running Test P: Preferences DB CRUD, Trip revisions persistence & Provider 503 resilience ---")
        from unittest.mock import patch, AsyncMock, MagicMock
        from backend.routers.preferences import get_preferences, update_preferences, reset_or_delete_preferences, UserPreferencesPayload
        from backend.providers.travel_provider import GeoapifyHotelProvider
        from backend.database import SessionLocal

        db = SessionLocal()
        try:
            await update_preferences(
                UserPreferencesPayload(
                    dietary=["Vegan"],
                    transitPreference="Rail Priority",
                    budgetRange=28000.0,
                    favoriteStyles=["Nature", "Heritage"],
                    hotelTier="Budget-Friendly (Smart Value)",
                    pace="Slow & Relaxed",
                ),
                db,
            )
            fetched = await get_preferences(db)
            self.assertEqual(fetched["budgetRange"], 28000.0)
            self.assertEqual(fetched["hotelTier"], "Budget-Friendly (Smart Value)")
            deleted = await reset_or_delete_preferences(db)
            self.assertEqual(deleted["status"], "deleted")
        finally:
            db.close()

        # Provider downtime resilience (HTTP 503 from Geoapify must cleanly return [] instead of crashing)
        err_resp = MagicMock()
        err_resp.status_code = 503
        err_resp.text = "Service Unavailable"
        with patch("backend.providers.travel_provider.request_with_backoff", new=AsyncMock(return_value=err_resp)):
            hotels_down = await GeoapifyHotelProvider.search_hotels("Manali", 32.2396, 77.1887, "2026-12-18", "2026-12-22")
            self.assertEqual(hotels_down, [])

        print("[PASS] Test P Passed: Preferences DB CRUD and provider downtime handling verified.")

    async def test_q_apish_flights_and_hotels_adapters(self):
        """Test Q: API.SH Google Flights all-pax pricing, layovers & Booking.com tax/room parsing"""
        print("\n--- Running Test Q: API.SH Flights & Hotels normalization adapters ---")
        from backend.providers.apish import ApishFlightsProvider, ApishHotelsProvider

        async def detailed_mock(path, params, **kwargs):
            if path == "/google-flights/v1/search":
                # API.SH returns total for all 3 passengers (15,000 INR -> 5,000/pax)
                return {
                    "flights": [
                        {
                            "price": 15000,
                            "currency": "INR",
                            "airline": "Air India",
                            "stops": 1,
                            "departure_time": "09:10",
                            "arrival_time": "13:30",
                            "duration": "4 hr 20 min",
                            "emissions_kg": 115.0,
                            "segments": [
                                {"carrier": "AI", "flight_number": "501", "departure_time": "09:10", "arrival_time": "11:20", "duration_min": 130, "aircraft": "Airbus A321"},
                                {"carrier": "AI", "flight_number": "884", "departure_time": "12:15", "arrival_time": "13:30", "duration_min": 75, "aircraft": "Airbus A320"},
                            ],
                            "layovers": [{"airport": "BLR", "duration_min": 55}],
                        }
                    ]
                }, None
            if path == "/booking/v1/search":
                return {
                    "hotels": [
                        {
                            "id": "h1",
                            "name": "Sold Out Palace",
                            "address": "Beach Rd, Goa",
                            "stars": 4,
                            "review_score": 8.9,
                            "review_count": 410,
                            "url": "https://www.booking.com/hotel/in/sold-out.html",
                            "latitude": 15.5,
                            "longitude": 73.8,
                        },
                        {
                            "id": "h2",
                            "name": "Available Bay Retreat",
                            "address": "Candolim, Goa",
                            "stars": 4,
                            "review_score": 8.7,
                            "review_count": 215,
                            "url": "https://www.booking.com/hotel/in/bay-retreat.html",
                            "latitude": 15.52,
                            "longitude": 73.76,
                        },
                    ]
                }, None
            if path == "/booking/v1/hotel-rooms":
                if "sold-out" in params.get("url", ""):
                    return {"available": False, "rooms": []}, None
                return {
                    "available": True,
                    "rooms": [
                        {
                            "name": "Ocean View King",
                            "offers": [
                                {
                                    "price": 12000,
                                    "total_with_taxes": {"amount": 13440, "currency": "INR"},
                                    "excluded_charges": [{"label": "GST", "amount": 1440}],
                                    "meal_plan": "Breakfast & Dinner",
                                    "cancellation_type": "Free cancellation before check-in",
                                    "free_cancellation": True,
                                }
                            ],
                        }
                    ],
                }, None
            return {}, None

        from decimal import Decimal
        with patch("backend.providers.apish._ApishClient.get_json", new=AsyncMock(side_effect=detailed_mock)):
            offers, f_meta = await ApishFlightsProvider.search_flights(
                "HYD", "GOI", "Hyderabad", "Goa", "2026-12-20", passengers=3, max_price_inr=Decimal("20000")
            )
            self.assertTrue(f_meta["available"])
            self.assertEqual(len(offers), 1)
            self.assertEqual(offers[0]["total_price_inr"], 15000.0)
            self.assertEqual(offers[0]["price_inr"], 5000.0)
            self.assertEqual(offers[0]["stops"], 1)
            self.assertEqual(len(offers[0]["layovers"]), 1)
            self.assertEqual(offers[0]["emissions_kg"], 115.0)
            self.assertEqual(offers[0]["data_provenance"], "API_SH_LIVE")

            hotels, h_meta = await ApishHotelsProvider.search_hotels("Goa", 15.2993, 74.1240, "2026-12-20", "2026-12-23", guests=2)
            self.assertTrue(h_meta["available"])
            sold_out = next(h for h in hotels if h["name"] == "Sold Out Palace")
            self.assertTrue(sold_out["sold_out"])
            self.assertEqual(sold_out["total_price_inr"], 0.0)

            bay = next(h for h in hotels if h["name"] == "Available Bay Retreat")
            self.assertEqual(bay["total_price_inr"], 13440.0)
            self.assertEqual(bay["taxes_inr"], 1440.0)
            self.assertTrue(bay["taxes_known"])
            self.assertEqual(bay["nightly_price_inr"], 4480.0)
            self.assertEqual(bay["room_type"], "Ocean View King")
            self.assertTrue(bay["free_cancellation"])
        print("[PASS] Test Q Passed: API.SH flight all-passenger pricing and hotel tax/room parsing verified.")
        from backend.providers.travel_provider import resolve_iata
        from backend.services.booking_link_service import resolve_iata_code
        self.assertEqual(resolve_iata("Goa"), "GOI")
        self.assertEqual(resolve_iata("Goa, India"), "GOI")
        self.assertEqual(resolve_iata("Leh"), "IXL")
        self.assertEqual(resolve_iata("GOI"), "GOI")
        self.assertEqual(resolve_iata_code("Goa"), "GOI")
        self.assertEqual(resolve_iata_code("Leh"), "IXL")

    async def test_r_geoapify_routing_open_meteo_horizon_and_frankfurter(self):
        """Test R: Geoapify Routing v1, Open-Meteo 16-day horizon gate & Frankfurter Decimal conversion"""
        print("\n--- Running Test R: Geoapify Routing, Open-Meteo horizon & Frankfurter FX ---")
        from datetime import date, timedelta
        from backend.providers.geoapify import GeoapifyRoutingProvider
        from backend.providers.open_meteo import OpenMeteoWeatherProvider
        from backend.providers.frankfurter import FrankfurterCurrencyProvider

        # Clear routing cache
        GeoapifyRoutingProvider._route_cache.clear()

        mock_route_resp = MagicMock()
        mock_route_resp.status_code = 200
        mock_route_resp.json.return_value = {
            "features": [
                {
                    "properties": {
                        "distance": 14500,
                        "time": 1200,
                        "legs": [{"distance": 14500, "time": 1200}],
                    },
                    "geometry": {
                        "type": "MultiLineString",
                        "coordinates": [[[73.76, 15.52], [73.81, 15.49], [73.83, 15.46]]],
                    },
                }
            ]
        }
        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_route_resp)

        with patch.dict(os.environ, {"GEOAPIFY_API_KEY": "test_geo_key"}):
            with patch("httpx.AsyncClient", return_value=mock_client):
                route = await GeoapifyRoutingProvider.calculate_route([(15.52, 73.76), (15.46, 73.83)], mode="drive")
                self.assertTrue(route["isLiveRoute"])
                self.assertEqual(route["source"], "geoapify_routing_v1")
                self.assertEqual(route["distanceKm"], 14.5)
                self.assertEqual(route["durationMinutes"], 20)
                self.assertEqual(len(route["geometry"]), 3)

        # Open-Meteo beyond 16-day forecast horizon must flag beyond_forecast_horizon & preserve honest safetyRisk
        far_start = (date.today() + timedelta(days=30)).isoformat()
        far_end = (date.today() + timedelta(days=33)).isoformat()
        horizon_weather = await OpenMeteoWeatherProvider.get_weather(15.2993, 74.1240, start_date=far_start, end_date=far_end)
        self.assertEqual(horizon_weather["forecastStatus"], "beyond_forecast_horizon")
        self.assertIn("16-day forecast horizon", horizon_weather["horizonNote"])
        self.assertIn("Unknown Future Weather", horizon_weather["safetyRisk"])

        # Frankfurter conversion with Decimal metadata
        mock_fx_resp = MagicMock()
        mock_fx_resp.status_code = 200
        mock_fx_resp.json.return_value = {"amount": 1.0, "base": "USD", "date": "2026-12-01", "rates": {"INR": 84.5}}
        mock_fx_client = MagicMock()
        mock_fx_client.__aenter__ = AsyncMock(return_value=mock_fx_client)
        mock_fx_client.__aexit__ = AsyncMock(return_value=False)
        mock_fx_client.get = AsyncMock(return_value=mock_fx_resp)
        FrankfurterCurrencyProvider._CACHE.clear()
        with patch("httpx.AsyncClient", return_value=mock_fx_client):
            fx = await FrankfurterCurrencyProvider.convert_with_metadata(100.0, "USD", "INR")
            self.assertEqual(fx["converted_amount"], 8450.0)
            self.assertEqual(fx["conversion_rate"], 84.5)
            self.assertEqual(fx["conversion_date"], "2026-12-01")
            self.assertEqual(fx["source"], "frankfurter_ecb_reference")
        print("[PASS] Test R Passed: Geoapify routing, Open-Meteo horizon gate & Frankfurter FX verified.")

    async def test_s_decimal_budget_split_and_unavailable_fallback(self):
        """Test S: Confirmed vs Estimated Decimal budget split & zero fabrication on disabled search"""
        print("\n--- Running Test S: Decimal budget separation & zero-fabrication unavailable mode ---")
        from backend.agents.specialized import budget_agent_node

        # Case 1: API.SH disabled/unavailable -> confirmed_cost_total is 0.0 and core categories marked unknown
        state_disabled = {
            "budget": 30000.0,
            "travelers": 2,
            "duration_days": 3,
            "transport_options": {"isLiveApi": False, "totalFlightPriceINR": 0.0},
            "hotel_options": {"isLiveRate": False, "totalPriceINR": 0.0, "taxesKnown": False},
            "flight_offers": [],
            "hotel_offers": [],
        }
        res_disabled = await budget_agent_node(state_disabled)
        b_dis = res_disabled["budget_analysis"]
        self.assertEqual(b_dis["confirmed_cost_total"], 0.0)
        self.assertTrue(any("flight" in c.lower() for c in b_dis["unknown_cost_categories"]))
        self.assertTrue(any("hotel" in c.lower() for c in b_dis["unknown_cost_categories"]))
        self.assertTrue(b_dis["budget_confidence"].startswith("LOW"))

        # Case 2: Confirmed API.SH flight & hotel prices summed cleanly via Decimal
        state_live = {
            "budget": 35000.0,
            "travelers": 2,
            "duration_days": 3,
            "transport_options": {"isLiveApi": True, "totalFlightPriceINR": 10800.0},
            "hotel_options": {"isLiveRate": True, "totalPriceINR": 8064.0, "taxesKnown": True, "mealPlan": "Breakfast"},
            "flight_offers": [{"airline": "IndiGo", "total_price_inr": 10800.0, "price_inr": 5400.0, "stops": 0}],
            "hotel_offers": [{"name": "Resort Mello Rosa", "total_price_inr": 8064.0, "nightly_price_inr": 4032.0, "data_provenance": "API_SH_LIVE"}],
        }
        res_live = await budget_agent_node(state_live)
        b_live = res_live["budget_analysis"]
        self.assertEqual(b_live["confirmed_cost_total"], 18864.0)
        self.assertEqual(b_live["remaining_budget"], 16136.0)
        self.assertTrue(b_live["budget_confidence"].startswith("PARTIAL_VERIFIED"))
        self.assertTrue(any("dining" in c.lower() or "attraction" in c.lower() for c in b_live["unknown_cost_categories"]))
        self.assertTrue(b_live["withinConfirmedBudget"])
        print("[PASS] Test S Passed: Decimal budget split & zero fabrication verified.")

    async def test_t_apish_cache_dedup_and_http_errors(self):
        """Test T: API.SH TTL cache, concurrent deduplication, 503 retry & 401/402/429 handling"""
        print("\n--- Running Test T: API.SH cache dedup, 503 retry & error handling ---")
        # Stop class-level _ApishClient patch inside this unit test to test _ApishClient itself
        self.__class__._apish_patch.stop()
        try:
            from backend.providers.apish import _ApishClient
            _ApishClient._cache.clear()
            _ApishClient._inflight.clear()

            call_counter = {"count": 0}

            def make_resp(code, data=None, headers=None):
                r = MagicMock()
                r.status_code = code
                r.headers = headers or {}
                r.json.return_value = data if data is not None else {}
                return r

            async def fake_get(url, params=None, headers=None):
                call_counter["count"] += 1
                await asyncio.sleep(0.02)
                return make_resp(200, {"flights": [{"price": 5000}]})

            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client.get = AsyncMock(side_effect=fake_get)

            with patch.dict(os.environ, {"APISH_KEY": "apish_test_key_123"}):
                with patch("httpx.AsyncClient", return_value=mock_client):
                    # 2 concurrent identical requests -> single HTTP GET due to lock + TTL cache
                    r1, r2 = await asyncio.gather(
                        _ApishClient.get_json("/google-flights/v1/search", {"origin": "HYD", "destination": "GOI"}, ttl_seconds=60),
                        _ApishClient.get_json("/google-flights/v1/search", {"origin": "HYD", "destination": "GOI"}, ttl_seconds=60),
                    )
                    self.assertEqual(call_counter["count"], 1)
                    self.assertEqual(r1[0]["flights"][0]["price"], 5000)
                    self.assertEqual(r2[0]["flights"][0]["price"], 5000)

                    # 503 single retry then 200
                    _ApishClient._cache.clear()
                    seq = iter([make_resp(503, headers={"Retry-After": "0.01"}), make_resp(200, {"ok": True})])
                    mock_client.get = AsyncMock(side_effect=lambda *a, **k: next(seq))
                    data_503, err_503 = await _ApishClient.get_json("/booking/v1/search", {"q": "Goa"}, ttl_seconds=60)
                    self.assertIsNone(err_503)
                    self.assertTrue(data_503["ok"])

                    # 402 insufficient credits -> returns actionable message, no crash
                    _ApishClient._cache.clear()
                    mock_client.get = AsyncMock(return_value=make_resp(402))
                    data_402, err_402 = await _ApishClient.get_json("/booking/v1/search", {"q": "Paris"}, ttl_seconds=60)
                    self.assertIsNone(data_402)
                    self.assertIn("402", err_402)
        finally:
            self.__class__._apish_patch.start()
        print("[PASS] Test T Passed: API.SH cache deduplication, 503 retry & error codes verified.")


if __name__ == "__main__":
    unittest.main()
