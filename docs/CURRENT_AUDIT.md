# AITrip — Phase 0 Repository Audit (`docs/CURRENT_AUDIT.md`)

**Audit Date**: 2026-12-03  
**Active Branch**: `feat/rectify-complete-aitrip` (branched from `added-features` at `c7abefb`)  
**Audited Scope**: `AItrip-main/`, `flightdemo/`, `hoteldemo/`, root `README.md`, backend agents, external API providers, SQLAlchemy database layer, FastAPI routers, React + Vite frontend, and baseline tests.

---

## 1. Repository Branch & Commit Audit


| Branch / Ref | Latest Commit | Status & Findings |
| :--- | :--- | :--- |
| `main` (`origin/main`) | `e0532cc` | Earlier baseline prior to multi-agent overhaul (`5dccafa`) and Tailwind/PDF fixes. |
| `added-features` | `c7abefb` | Contains previous multi-agent updates (`UnifiedTravelService`, `booking.py`, `RealBookingModal.jsx`, `dateUtils.js`, `TransportView.jsx`). Unpushed locally. |
| `feat/rectify-complete-aitrip` | `c7abefb` | Dedicated feature branch created for Phases 0–11 rectification work. |

---

## 2. Sub-Application Status (`AItrip-main`, `flightdemo`, `hoteldemo`)

| Directory | Purpose | Status in Final Architecture | Findings |
| :--- | :--- | :--- | :--- |
| `AItrip-main/` | Primary React 19 + Vite 8 + FastAPI + LangGraph platform | **ACTIVE** | 3D Globe, Leaflet maps, Planner, Generation, TripDetails, PDF/ICS exports functional; requires agent loop, booking state machine, and data-honesty fixes below. |
| `flightdemo/` | Standalone dummy flight booking Vite app (`port 5174`) | **ARCHIVED PROTOTYPE** | Contains hardcoded `flights.js`; displays `[DEMO] Simulated Flight Booking` notices. Decoupled from active user flow; only legacy `flight_booking_agent.py` Playwright script references it. |
| `hoteldemo/` | Standalone dummy hotel booking Vite app (`port 5175`) | **ARCHIVED PROTOTYPE** | Contains hardcoded `hotels.js`; displays `[DEMO] Simulated Hotel Stay`. Decoupled from active user flow; only legacy `hotel_booking_agent.py` references it. |

---

## 3. Environment Credentials & Provider Connectivity Audit

Checked against `AItrip-main/.env` (values masked):

| Variable | State | Impact |
| :--- | :--- | :--- |
| `MAPTILER_API_KEY` / `VITE_MAPTILER_API_KEY` | **SET** | Global geocoding & vector/satellite tiles active. |
| `GEOAPIFY_API_KEY` / `VITE_GEOAPIFY_API_KEY` | **SET** | Live POI discovery & Geoapify Places v2 hotel discovery active. |
| `GROQ_API_KEY` | **SET** | Live Groq Cloud LLM inference active (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`). |
| `TAVILY_API_KEY` | **SET** | Live destination web research active. |
| `DUFFEL_ACCESS_TOKEN` | **PLACEHOLDER** | Duffel Flights v2 & Stays cannot execute live/sandbox HTTP calls until a real Duffel test/live token is supplied; system must report missing credential cleanly instead of spoofing live offers. |
| `AMADEUS_CLIENT_ID` / `AMADEUS_CLIENT_SECRET` | **EMPTY** | Amadeus Flight Offers Search inactive until credentials are supplied. |
| `BOOKING_DEMAND_API_KEY` / `EXPEDIA_RAPID` | **NOT CONFIGURED** | Closed enterprise partner programs; external deep links must be marked `EXTERNAL_CHECKOUT`. |
| `DATABASE_URL` | **SET** | Configured for localhost PostgreSQL (`5432`); falls back cleanly to SQLite `aitrip.db` when local Postgres is unreachable/sandboxed. |

---

## 4. Source Code vs. README Audit — Gaps, Bugs & Violations Found

### A. Critical Truthfulness & Booking Workflow Gaps (Phases 2–4)
1. **Unbacked `CONFIRMED` Status in `backend/routers/booking.py`**:
   - `/api/booking/create-order` marks any request as `status = "CONFIRMED"` even when `provider` is `"verified_search"` or `"geoapify_places"` with no supplier booking response. Violates Phase 4 (`CONFIRMED` requires genuine supplier evidence; Duffel sandbox must be `SANDBOX_CONFIRMED`; external links must be `EXTERNAL_CHECKOUT`).
2. **Estimated Flights Labeled Like Live Offers**:
   - `UnifiedTravelService.search_flights()` falls back to a static 4-airline schedule array (`IndiGo`, `Air India`, `Akasa Air`, `SpiceJet`) when Duffel/Amadeus keys are missing.
   - `TransportView.jsx` also injects a 3-airline client fallback array marked `data_provenance: 'LIVE_API_OFFER'`, which violates Phase 2 ("Never represent estimated flight schedules as live offers").
   - `DuffelFlightsProvider` only sends 1 slice (one-way) and lacks return-date round-trip search, `/air/offers/{id}` revalidation, Stays support, and Duffel `/air/orders` sandbox booking.
3. **Missing Strict State Machine**:
   - Required states (`SEARCHED`, `OFFER_SELECTED`, `REVALIDATION_REQUIRED`, `PENDING_USER_APPROVAL`, `SANDBOX_CONFIRMED`, `EXTERNAL_CHECKOUT`, `CONFIRMED`, `FAILED`, `CANCELLED`) are only partially represented (`CONFIRMED` / `CANCELLED`), with no idempotency protection against duplicate submissions.

### B. LangGraph Agent & Coordination Gaps (Phases 5–7)
1. **Purely Linear Sequential Graph (`backend/agents/supervisor.py`)**:
   - `plan_graph` currently runs `memory -> planner -> research -> weather -> transport -> hotel -> experiences -> safety -> budget -> conflict_detector -> packing -> optimizer -> END` with **zero conditional edges** or bounded optimization retry loops. When `ConflictDetector` detects `budget_deficit` or `weather_alert`, no re-selection occurs.
2. **Missing Phase 5 Specialized Agents**:
   - Missing explicit nodes/modules for:
     - `BookingVerificationAgent`
     - `RouteOptimizationAgent`
     - `AlternativeTransportAgent`
     - `ConversationalAgent` (natural-language targeted modification without full regeneration)
     - `MonitoringAgent` (weather + flight status check on demand)
     - `GroupPreferenceAgent` (multi-traveler interest & constraint balancing)
3. **Hardcoded Progress Timers in `Generation.jsx`**:
   - `Generation.jsx` uses arbitrary `setTimeout` ticks (`400ms`, `1200ms`) rather than reading real backend job/stream progress or real agent events, and on API failure silently sets a non-existent `fallbackTripId = trip-${Date.now()}` leading to an empty page.
4. **Replanning Persistence Gap**:
   - `TripRevision` table exists in `db_models.py`, but `/api/trips/replan` does not save before/after revision records into `trip_revisions` or protect already confirmed booking records cleanly.

### C. Core Functionality, Database Reconstruction & UI Gaps (Phases 1 & 8)
1. **Incomplete DB Reconstruction (`backend/routers/trips.py`)**:
   - `_convert_db_trip_to_response()` discards `flight_offers`, `hotel_offers`, full `hotel_options` (returns hardcoded `"Curated Boutique Eco-Lodge"` at ₹4,500), `packingChecklist`, `conflictsDetected`, `startDate`, and `endDate` after process restart.
2. **Hardcoded Prototype Remnants in Active Pages**:
   - `ExecutionCenter.jsx` hardcodes `'trip-goa-4d'`, `"4-day Goa journey"`, and `"Boarding Pass PNR: WD49LX"`.
   - `Memory.jsx` & `Profile.jsx` read static mock JSON (`src/data/memory.js`), while `backend/routers/preferences.py` stores preferences in RAM (`_USER_PREFS`) instead of the `user_preferences` SQLAlchemy table.
   - `Planner.jsx` has no explicit numeric total budget input field (forcing users to rely on prompt regex or preset tier estimates).
   - `TripDetails.jsx` Weather tab renders hardcoded `'Day 1'..'Day 4'` synthetic temperatures (`tempC + (i % 2)`) even when `trip.weather.dailyForecasts` is available from Open-Meteo or unavailable.
3. **Missing UI Features (Phase 8)**:
   - Missing dedicated Conflict Resolution Timeline, Before/After Replanning Diff view, Agent Execution Telemetry view on Trip Details, explicit Missing-API / Unavailable-Offer banners, and Retry/Error controls.

---

## 5. Phase 0 Baseline Verification Results

| Check | Command | Result |
| :--- | :--- | :--- |
| Frontend Production Build | `cd AItrip-main && npm run build` | **PASS** (`✓ 2703 modules transformed`, `✓ built in 36.65s`, 0 errors) |
| Backend Test Suite (12 tests) | `cd AItrip-main && python -u -m unittest backend.tests.test_full_suite` | **PASS** (`Ran 12 tests in 156.779s — OK`; PostgreSQL unreachable -> SQLite fallback active) |

---

## 6. Rectification Plan Summary (Phases 1–11)
1. **Phase 1**: Full trip persistence (`plan_payload_json` / complete DB reconstruction), Planner numeric budget + dynamic dates + live edit/save/reopen flows, `ExecutionCenter` dynamic trip binding (removing `WD49LX`), persistent `Memory` + `/api/preferences` SQLAlchemy storage.
2. **Phases 2–4**: Upgrade `UnifiedTravelService` (Duffel round-trip slices, revalidation, sandbox order API; Amadeus OAuth/Search/Pricing; strict provenance separation between `LIVE_API` and `ESTIMATED_CORRIDOR` — zero spoofed live flights), Booking State Machine (`SEARCHED` -> `OFFER_SELECTED` -> `REVALIDATION_REQUIRED` -> `PENDING_USER_APPROVAL` -> `SANDBOX_CONFIRMED` / `EXTERNAL_CHECKOUT` / `CONFIRMED` / `FAILED` / `CANCELLED`), idempotency keys, and upgraded `RealBookingModal`.
3. **Phases 5–7**: Add the 6 new agents (`BookingVerificationAgent`, `RouteOptimizationAgent`, `AlternativeTransportAgent`, `ConversationalAgent`, `MonitoringAgent`, `GroupPreferenceAgent`), LangGraph conditional routing with bounded optimization loop (`max_iterations <= 2`), genuine real-time execution status endpoint, DB `trip_revisions` before/after snapshots, and clearly labeled disruption simulations.
4. **Phases 8–9**: UI dashboards (Agent Telemetry, Conflict Resolution Timeline, Before/After Replan Diff, Honest Provenance Badges, Error/Retry states), API timeouts/retries/backoff, strict HTTPS/domain allowlists, `.env.example` sanitization.
5. **Phases 10–11**: Expand automated tests to cover all 16 scenarios (including mocked Duffel/Amadeus tests + offline failure tests + idempotency tests), re-run build & test suite, and author all required `docs/*.md` deliverables + `README.md`.
