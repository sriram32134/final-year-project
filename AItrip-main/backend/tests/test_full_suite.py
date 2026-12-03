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
        self.assertIn("UNRESERVED", plan.transportRecommendation.get("bookingStatus", ""))
        self.assertFalse(plan.transportRecommendation.get("isAutomatedBooking", True))
        self.assertIn("UNRESERVED", plan.hotelRecommendation.get("bookingStatus", ""))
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
        self.assertTrue("Boeing" in aircraft or "Airbus" in aircraft)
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
        """Test J: Demo mode labeling (verifies no fake PNRs or simulated booking deceptions)"""
        print("\n--- Running Test J: Demo mode labeling and transparency ---")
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
        self.assertIn("UNRESERVED", tr.get("bookingStatus", ""))
        self.assertFalse(tr.get("isAutomatedBooking", True))
        self.assertIsNone(tr.get("bookingReference"))

        # Hotel booking status must NOT claim booked
        hr = plan.hotelRecommendation
        self.assertIn("UNRESERVED", hr.get("bookingStatus", ""))
        self.assertFalse(hr.get("isAutomatedBooking", True))
        self.assertIsNone(hr.get("reservationId"))

        # Check flight search links have demo simulator clearly labeled
        flight_req = FlightSearchRequest(origin="Hyderabad", destination="Goa", departure_date="2026-10-10", passengers=1)
        flight_links = BookingLinkService.generate_flight_links(flight_req)
        demo_links = [l for l in flight_links if l.data_quality_label == "DEMO" or "demo" in l.provider_id.lower()]
        self.assertTrue(len(demo_links) >= 1)
        for dl in demo_links:
            self.assertIn("DEMO", dl.provider_name.upper())
            self.assertIn("SIMULATOR", dl.provider_name.upper())
        print("[PASS] Test J Passed: Strict demo mode labeling and transparent booking status verified.")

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
        from backend.providers.travel_provider import UnifiedTravelService
        from backend.models.booking import CreateOrderRequest
        from backend.database import SessionLocal
        from backend.models.db_models import BookingRecord

        # 1. Search Flights
        flights = await UnifiedTravelService.search_flights("Hyderabad", "Manali", "2026-10-10", 2)
        self.assertGreater(len(flights), 0, "Should retrieve real flight offers")
        top_flight = flights[0]
        self.assertIsNotNone(top_flight.airline)
        self.assertGreater(top_flight.price_inr, 0)
        self.assertIn(top_flight.data_provenance, ["LIVE_API", "VERIFIED_SEARCH"])

        # 2. Search Hotels
        hotels = await UnifiedTravelService.search_hotels("Manali", 32.2396, 77.1887, "2026-10-10", "2026-10-14", 2)
        self.assertGreater(len(hotels), 0, "Should retrieve authentic hotels from Geoapify")
        top_hotel = hotels[0]
        self.assertIsNotNone(top_hotel.name)
        self.assertGreater(top_hotel.nightly_price_inr, 0)
        self.assertEqual(top_hotel.data_provenance, "GEOAPIFY_VERIFIED")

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


if __name__ == "__main__":
    unittest.main()
