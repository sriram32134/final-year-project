# AITrip — Booking Capabilities & Known Limitations (`docs/BOOKING_LIMITATIONS.md`)

## 1. Feature Classification Matrix

| Capability | Classification | Notes & Honesty Guarantees |
| :--- | :--- | :--- |
| Global Location Geocoding, POIs & Road Routing | **Production-Live** | MapTiler + Geoapify Places v2 + Geoapify Routing v1 + Nominatim. Never invents POI ratings or entrance ticket fees. |
| Weather Telemetry & 16-Day Horizon Gate | **Production-Live** | Live Open-Meteo daily forecasts inside 16 days; explicitly labels dates past 16 days as `beyond_forecast_horizon` rather than inventing temperatures. |
| Flight Search & Fares (`API.SH Google Flights`) | **Live Read-Only (`API_SH_LIVE`)** | Real Google Flights fares (total for all passengers), multi-segment layovers & emissions via `APISH_KEY`. Checkout redirects to Google Flights / partner portals (`EXTERNAL_CHECKOUT`); zero fake PNRs. |
| Hotel Search & Room Taxes (`API.SH Booking.com`) | **Live Read-Only (`BOOKING_ROOMS_VERIFIED`)** | Shortlists up to 3 budget-aligned hotels per query and checks `/booking/v1/hotel-rooms` for check-in/out availability, taxes/fees, meal plans, and cancellation terms. Sold-out stays never invent rates. |
| Flight & Hotel Display (When Live Keys Disabled/Down) | **Zero-Fabrication Unavailable (`UNAVAILABLE_EXTERNAL_SEARCH`)** | Sets `price_inr = 0.0`, lists categories explicitly in `unknown_cost_categories`, and supplies HTTPS-allowlisted external search deep links. |
| Automated Flight Order Booking (Duffel Test Token) | **Sandbox-Only (`SANDBOX_CONFIRMED`)** | Supported in `DuffelFlightsProvider` when `DUFFEL_ACCESS_TOKEN=duffel_test_...` is supplied; requires explicit user confirmation and warns it is not a live commercial ticket. |
| Live Commercial Airline Ticketing (`CONFIRMED`) | **Unavailable Without Commercial KYC** | Guarded by `ALLOW_DUFFEL_PRODUCTION_BOOKING=true` + `duffel_live_...` token + IATA/merchant settlement; unconfigured in current environment. |
| Flight Delay Disruption Trigger | **Explicitly Labeled Simulation (`[SIMULATED]`)** | Live airline disruption push feeds require paid enterprise webhooks (FlightStats/OAG). The UI button is explicitly marked `[SIMULATED DISRUPTION FOR DEMO]`. |
| Local PostgreSQL vs SQLite | **Production-Ready ORM with Local Fallback** | Uses SQLite `aitrip.db` automatically when PostgreSQL on port `5432` is stopped or restricted. |

## 2. Financial & Booking State Guarantees
- All financial calculations execute via Python `Decimal` (`ROUND_HALF_UP`) and separate `confirmed_cost_total` from `estimated_cost_total` and `unknown_cost_categories`.
- Booking state machine enforces:
  `SEARCHED` → `OFFER_SELECTED` → `REVALIDATION_REQUIRED` → `PENDING_USER_APPROVAL` → (`EXTERNAL_CHECKOUT` | `SANDBOX_CONFIRMED` | `CONFIRMED` | `FAILED` | `CANCELLED`).
- Legacy `flightdemo/` and `hoteldemo/` prototype apps have been completely deleted from the repository.
