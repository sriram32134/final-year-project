# AITrip — External API Integrations & Provenance (`docs/API_INTEGRATIONS.md`)

| Provider | Role | Authentication | Runtime State in Current Audit | Data Provenance Badge |
| :--- | :--- | :--- | :--- | :--- |
| **Groq Cloud** | Multi-agent LLM reasoning (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`) | `GROQ_API_KEY` | **LIVE** (configured) | N/A (Synthesis Engine) |
| **MapTiler + OSM Nominatim** | Global geocoding, vector/satellite map tiles | `MAPTILER_API_KEY` | **LIVE** (configured; Nominatim fallback no-key) | Real GIS Coordinates |
| **Geoapify Places API v2** | Attractions, POIs, restaurant & hotel discovery | `GEOAPIFY_API_KEY` | **LIVE** (configured; Overpass fallback) | `GEOAPIFY_VERIFIED` |
| **Open-Meteo** | Weather observations & daily precipitation/temperature forecasts | None (Public API) | **LIVE** (no key required) | `LIVE API` (or `ESTIMATED` if unreachable) |
| **Tavily Search** | Real-time destination web research | `TAVILY_API_KEY` | **LIVE** (configured) | Live Web Sources |
| **Frankfurter** | Real-time FX rates (`USD`/`EUR`/`GBP`/`JPY` -> `INR`) | None (Public API) | **LIVE** (no key required) | Live ECB Exchange Rates |
| **Wikimedia / Wikipedia** | Location imagery resolution | None (`User-Agent` header) | **LIVE** (no key required) | Real Location Media |
| **Duffel Flights v2** | Round-trip offer search, offer revalidation (`GET /air/offers/{id}`), sandbox orders | `DUFFEL_ACCESS_TOKEN` | **PLACEHOLDER TOKEN** (Verified via mocked sandbox tests) | `LIVE_API` (when key active), else `ESTIMATED_CORRIDOR` |
| **Amadeus Self-Service** | Flight Offers Search (`v2/shopping/flight-offers`) | `AMADEUS_CLIENT_ID` & `SECRET` | **UNCONFIGURED** (Empty env) | `LIVE_API` (when active) |
| **Booking.com / Google Flights / MakeMyTrip / ixigo** | Official partner search & external checkout deep links | HTTPS Domain Allowlist | **LIVE REDIRECTS** (`EXTERNAL_CHECKOUT`) | Verified External Redirect |
