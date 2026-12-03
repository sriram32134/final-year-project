# AITrip — Booking Capabilities & Known Limitations (`docs/BOOKING_LIMITATIONS.md`)

## 1. Feature Classification Matrix

| Capability | Classification | Notes & Honesty Guarantees |
| :--- | :--- | :--- |
| Global Location Geocoding, Maps & POIs | **Production-Live** | MapTiler + Geoapify Places v2 + Nominatim + Overpass. |
| Weather Telemetry & Packing Rules | **Production-Live** | Open-Meteo API for dates inside forecast window; outside 16 days, honestly reports baseline fallback. |
| LLM Constraint Extraction & Summary | **Production-Live** | Groq Cloud API (`GROQ_API_KEY`). |
| Flight Offer Search (with Duffel/Amadeus keys) | **Sandbox / Partner-Live** | Supported in `DuffelFlightsProvider` & `AmadeusFlightProvider`; inactive when credentials are unset. |
| Flight Display (Without Duffel/Amadeus keys) | **Estimated Corridor + External Checkout** | Shows `ESTIMATED_CORRIDOR` budget allowances + verified deep links to Google Flights, MakeMyTrip, and ixigo. Zero fake live flight schedules or fake PNRs. |
| Hotel Property Discovery (Geoapify) | **Real Property Discovery + Estimated Tier Rates** | Real hotel names, addresses, and GPS coordinates come from Geoapify GIS; nightly prices are budget-tier estimates (`is_live_rate=False`) until partner inventory keys (e.g., Booking.com Demand API / Expedia Rapid / Duffel Stays) are configured. |
| Flight Order Booking (Duffel Test Token) | **Sandbox-Only (`SANDBOX_CONFIRMED`)** | Requires a `duffel_test_...` token; labeled `SANDBOX_CONFIRMED`, explicitly warning it is not a real airline ticket. |
| Live Commercial Airline Ticketing (`CONFIRMED`) | **Unavailable Without Commercial KYC** | Guarded by `ALLOW_DUFFEL_PRODUCTION_BOOKING=true` + live `duffel_live_...` token + IATA/merchant settlement; unconfigured locally. |
| Expedia Rapid / MakeMyTrip / ixigo APIs | **Partner-Closed / External Deep Links** | No open self-serve public booking API keys exist; integrated via verified RFC 3986 allowlisted checkout deep links (`EXTERNAL_CHECKOUT`). |
| Flight Delay Disruption Trigger | **Explicitly Labeled Simulation (`[SIMULATED]`)** | Live airline disruption push feeds require paid FlightStats/OAG enterprise webhooks. The UI clearly marks the +3.5h delay button as `[SIMULATED DISRUPTION FOR DEMO]`. |
| Local PostgreSQL vs SQLite | **Production-Ready ORM with Local Fallback** | Uses SQLite `aitrip.db` cleanly when local PostgreSQL port `5432` is not active or restricted. |

## 2. Booking Workflow State Machine Enforcement
Every booking transitions through strict validated states:
`SEARCHED` → `OFFER_SELECTED` → `REVALIDATION_REQUIRED` → `PENDING_USER_APPROVAL` → (`SANDBOX_CONFIRMED` | `EXTERNAL_CHECKOUT` | `CONFIRMED` | `FAILED` | `CANCELLED`).

- `CONFIRMED` is strictly unattainable from a local database write alone or without genuine supplier confirmation evidence.
- Duplicate submissions are blocked via `idempotency_key`.
