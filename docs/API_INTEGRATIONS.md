# AITrip — External API Integrations & Provenance (`docs/API_INTEGRATIONS.md`)

| Provider | Role | Authentication | Runtime Status | Data Provenance Badge |
| :--- | :--- | :--- | :--- | :--- |
| **API.SH — Google Flights (`v1/search`)** | Live all-passenger flight offers, segments, layovers, aircraft & durations | `APISH_KEY` + `APISH_FLIGHTS_ENABLED=true` | **LIVE** (TTL cache + lock deduplication) | `API_SH_LIVE` (fallback: `UNAVAILABLE_EXTERNAL_SEARCH`) |
| **API.SH — Booking.com (`v1/search`, `v1/hotel-rooms`)** | Property discovery, shortlisted max-3 check-in/out room pricing, taxes/fees, cancellation & meal plans | `APISH_KEY` + `APISH_HOTELS_ENABLED=true` | **LIVE** (credit-conserving 3-candidate cap) | `API_SH_LIVE` / `BOOKING_ROOMS_VERIFIED` / `BOOKING_SOLD_OUT` |
| **Geoapify Places API v2** | Attractions, cultural POIs, dining & fallback hotel GIS discovery | `GEOAPIFY_API_KEY` | **LIVE** (Nominatim fallback) | `GEOAPIFY_VERIFIED` / `GEOAPIFY_DISCOVERY_ONLY` |
| **Geoapify Routing API v1** | Multi-waypoint road/walk distance, leg durations & Leaflet polyline geometry | `GEOAPIFY_API_KEY` | **LIVE** (Haversine geometry fallback) | `geoapify_routing_v1` |
| **Open-Meteo** | Current conditions + 16-day daily forecast (`beyond_forecast_horizon` gate when trip dates exceed window) | None (Public API) | **LIVE** | `forecast` / `partial_forecast` / `beyond_forecast_horizon` / `unavailable` |
| **Frankfurter** | ECB reference FX conversion via `Decimal` math (`conversion_rate`, `conversion_date`) | None (Public API) | **LIVE** | `frankfurter_ecb_reference` |
| **Groq Cloud** | Multi-agent LLM reasoning & grounded JSON synthesis | `GROQ_API_KEY` | **LIVE** | N/A (Synthesis Engine) |
| **Tavily Search** | Destination travel insights & regional web context | `TAVILY_API_KEY` | **LIVE** | Live Web Sources |
| **MapTiler + OSM Nominatim** | Worldwide geocoding to `NormalizedLocation` coordinates | `MAPTILER_API_KEY` | **LIVE** | Real GIS Coordinates |
| **Wikimedia / Wikipedia** | Authentic location media resolution | None (`User-Agent` header) | **LIVE** | Real Location Media |
| **Duffel Flights v2** | Optional round-trip search, `/air/offers/{id}` revalidation & sandbox orders | `DUFFEL_ACCESS_TOKEN` | **UNCONFIGURED** (Verified via mocked sandbox test `Test M`) | `LIVE_API` (`SANDBOX_CONFIRMED` when test token active) |
| **Amadeus Self-Service** | Optional Flight Offers Search `v2` fallback | `AMADEUS_CLIENT_ID` & `SECRET` | **UNCONFIGURED** (Empty env) | `LIVE_API` (when active) |
| **Browser Web Speech API** | Client-side speech-to-text trip prompt dictation (`SpeechRecognition`) | None (Browser Native) | **CLIENT NATIVE** (with explicit unsupported-browser feedback) | User Input |
| **Google Flights / Booking.com / MakeMyTrip / ixigo** | External checkout deep links validated against HTTPS allowlist | RFC 3986 Domain Allowlist | **LIVE REDIRECTS** (`EXTERNAL_CHECKOUT`) | Verified External Redirect |
