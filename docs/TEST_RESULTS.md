# AITrip — Verification & Test Results (`docs/TEST_RESULTS.md`)

**Verification Date**: 2026-12-04  
**Branch**: `feat/rectify-complete-aitrip`  
**Environment**: Windows 11, Python 3.13, Node.js v22.14 / Vite `8.3.1`, SQLite local DB (`aitrip.db` automatic fallback).

---

## 1. Backend Verification Suite (`AItrip-main/backend/tests/test_full_suite.py`)

**Command Executed**:
```powershell
cd AItrip-main; python -u -m unittest backend.tests.test_full_suite
```
**Result**: **`Ran 20 tests in 131.597s — OK` (20/20 Passed, 0 Failures, 0 Errors)**  
*(API.SH HTTP requests mocked in class fixture so repeated test runs consume 0 live credits; live API.SH verified separately in Playwright E2E below.)*

| Test Case | Coverage Area | Mocked vs Live Data | Outcome |
| :--- | :--- | :--- | :--- |
| **Test A** | Hyderabad → Goa full orchestration (4d, 3 travelers) | Live Groq + Geoapify; mocked API.SH schema | **PASS** |
| **Test B** | Araku Valley unlisted destination resolution | Live MapTiler + Geoapify; mocked API.SH | **PASS** |
| **Test C** | Paris international corridor & long-haul validation | Live MapTiler + Geoapify; mocked API.SH | **PASS** |
| **Test D** | Unlisted free-text geocoding (`Ooty`, `Kyoto`, `Munnar`) | Live MapTiler / Nominatim | **PASS** |
| **Test E** | Weather API out-of-bounds (`999.0, 999.0`) resilience | Forced error -> explicit unavailable metadata | **PASS** |
| **Test F** | Dynamic replanning (budget cut, weather storm, flight delay) | Live LangGraph `replan_graph` | **PASS** |
| **Test G** | Flight redirect URL domain allowlist security | Unit validation | **PASS** |
| **Test H** | Hotel redirect URL domain allowlist security | Unit validation | **PASS** |
| **Test I** | Missing/invalid API keys graceful fallback | Patched empty `GROQ_API_KEY` | **PASS** |
| **Test J** | Legacy demo simulator removal & unreserved status checks | Live graph + `BookingLinkService` | **PASS** |
| **Test K** | FastAPI OpenAPI routes & SQLAlchemy schema audit | Live app + SQLite engine | **PASS** |
| **Test L** | `UnifiedTravelService` flights/hotels + `GeoapifyHotelProvider` zero-price check + DB persistence | Mocked API.SH + live Geoapify GIS + SQLite DB | **PASS** |
| **Test M** | Duffel round-trip search, `/air/offers/{id}` revalidation, expired `410` rejection, `SANDBOX_CONFIRMED` order | Mocked Duffel v2 HTTP (`duffel_test_*`) | **PASS** |
| **Test N** | Strict `EXTERNAL_CHECKOUT` truthfulness (no fake PNR), cancel flow, & `idempotency_key` deduplication | Real SQLAlchemy DB session | **PASS** |
| **Test O** | Bounded optimization loop (`OptimizationLoopResolver`), 16 nodes, `MonitoringAgent`, `ConversationalAgent` | Live Groq + Geoapify + Open-Meteo | **PASS** |
| **Test P** | `user_preferences` DB CRUD & Geoapify HTTP `503` downtime resilience | Live DB + Mocked `503` | **PASS** |
| **Test Q** | `ApishFlightsProvider` all-passenger price/layovers, `ApishHotelsProvider` `/hotel-rooms` tax parsing + sold-out handling, IATA lookup (`"Goa" -> "GOI"`, `"Leh" -> "IXL"`) | Mocked API.SH HTTP responses | **PASS** |
| **Test R** | `GeoapifyRoutingProvider.calculate_route`, `OpenMeteoWeatherProvider` 16-day `beyond_forecast_horizon` gate, `FrankfurterCurrencyProvider.convert_with_metadata` (`Decimal`) | Mocked Routing/FX + Live Horizon check | **PASS** |
| **Test S** | `Decimal` budget split (`confirmed_cost_total`, `estimated_cost_total`, `unknown_cost_categories`, `remaining_budget`, `budget_confidence`) & zero fabrication when disabled | Unit state validation | **PASS** |
| **Test T** | `_ApishClient.get_json` TTL caching, concurrent lock deduplication (2 calls -> 1 HTTP GET), HTTP `503` single retry (`Retry-After`), HTTP `402` error handling | Mocked `httpx.AsyncClient` | **PASS** |

---

## 2. Frontend Production Build & Linter Verification

**Commands Executed**:
```powershell
cd AItrip-main; npm run build; npm run lint
```
- **Production Build (`vite build`)**: **PASS** (`✓ 2703 modules transformed`, `✓ built in 4.50s`, 0 errors).
- **Linter (`oxlint`)**: **PASS** (`Found 107 warnings and 0 errors` across 64 files).

---

## 3. Live End-to-End Headless Playwright & API.SH Verification (`trip-964c732e`)

- **Scenario**: `Hyderabad` → `Goa` (`HYD` → `GOI`), dates `2026-12-09` to `2026-12-12`, `2 Travelers`, `₹40,000` budget.
- **Planner & Voice UI**: Verified `"Voice Input"` button present and date inputs configured to valid future dates within the Open-Meteo 16-day horizon.
- **Flights & Transit (`API_SH_LIVE`)**:
  - Top Google Flights option: **`IndiGo • 6E 121` — `₹24,684` (all 2 travelers)**; alternatives (`6E 6329`, `6E 743`, `6E 362`) also rendered; `EXTERNAL_CHECKOUT` disclosed with zero fake PNRs and zero `localhost` demo URLs.
  - Booking.com verified stay: **`GERANIUM HAVEN` (`Deluxe Queen Room`) — `₹15,876` full stay (`Incl. ₹756 taxes/fees`, `₹5,292/night avg`)**.
- **Booking Modal & Workflow**: Opened `RealBookingModal`, verified `SEARCHED` offer selection & revalidation transition UI.
- **Itinerary, Weather & Routing Map**: Geoapify places (`Kuskem Waterfall`, `Flora Family Restaurant & Pub`), Open-Meteo temperature range (`19.2–37.6°C`), Geoapify Routing v1 leg durations (`84 mins road transit`), and Esri Dark Gray canvas tiles rendered with **0 console errors and 0 HTTP `>=400` errors** on reload.
- **Budget Dashboard**: Displayed Verified Supplier Costs (`₹40,560`), Remaining After Verified (`-₹560`), Estimated Local Allowances (`₹11,021`), `PARTIAL_VERIFIED` confidence badge, `UNVERIFIED / UNKNOWN COST CATEGORIES (3)`, and provenance badges (`API_SH_VERIFIED`, `BOOKING_ROOMS_VERIFIED`, `ESTIMATED_ASSUMPTION`, `UNKNOWN`) with zero leftover hardcoded values.
- **Dynamic Replanning, Calendar Export & Server Restart Persistence**: Triggered `[SIMULATED DISRUPTION FOR DEMO] — SIMULATE 3.5H FLIGHT DELAY` (activities shifted `+2 hours`), downloaded `trip-964c732e-itinerary.ics`, and verified `GET /api/trips/trip-964c732e` returned persisted trip & `HYD->GOI` corridor after killing and restarting Uvicorn (`API.SH` account credit balance after live E2E: `974` credits, `7` credits consumed for this trip run).
