# 🌍 AITrip — Agentic AI Travel Planner (Final Year Project)

> **An API-First, Autonomous Multi-Agent Travel Operating System.**  
> Dynamic destination resolution for anywhere on Earth with LangGraph multi-agent orchestration, real-world aviation physics, transparent data provenance, secure external booking redirects, and academic reservation simulation.

[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%7C%20Vite-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.10+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/AI%20Orchestration-LangGraph%20%7C%20LangChain-FF9900)](https://langchain-ai.github.io/langgraph/)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL%20%7C%20SQLite%20Fallback-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Three.js](https://img.shields.io/badge/3D%20Globe-Three.js%20WebGL-black?logo=three.js)](https://threejs.org/)
[![jsPDF](https://img.shields.io/badge/Document%20Engine-jsPDF%20Vector-E34F26)](https://github.com/parallax/jsPDF)
[![Test Suite](https://img.shields.io/badge/Tests-20%2F20%20Passing-brightgreen)](./docs/TEST_RESULTS.md)

---

## 📚 Rectified Engineering Documentation (`docs/`)
- [Repository Audit (`docs/CURRENT_AUDIT.md`)](./docs/CURRENT_AUDIT.md)
- [System Architecture (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)
- [Multi-Agent Workflow (`docs/AGENT_WORKFLOW.md`)](./docs/AGENT_WORKFLOW.md)
- [External API Integrations (`docs/API_INTEGRATIONS.md`)](./docs/API_INTEGRATIONS.md)
- [Booking Capabilities & Limitations (`docs/BOOKING_LIMITATIONS.md`)](./docs/BOOKING_LIMITATIONS.md)
- [Verification & Test Results (`docs/TEST_RESULTS.md`)](./docs/TEST_RESULTS.md)
- [Supervisor Evaluation Guide (`docs/SUPERVISOR_DEMO.md`)](./docs/SUPERVISOR_DEMO.md)

## 📌 Executive Overview

**AITrip** is an end-to-end multi-agent travel intelligence platform. Rather than limiting travelers to hardcoded city lists or static templates, AITrip resolves and reasons over **any location on Earth** using real GIS coordinates, live meteorological data, geodesic flight physics, and specialized LangGraph AI worker nodes.

### Core Architectural Pillars
1. **Universal Geospatial Resolution**: Dynamic resolution of global cities, remote valleys, monuments, and regions via MapTiler / Geoapify / Nominatim with Wikimedia imagery.
2. **16-Node LangGraph Supervisor Workflow**: Bounded multi-agent orchestration for memory preferences, constraint extraction, group balancing, weather horizon checks, live flights, room-level hotel pricing, real road routing, safety, verified financial budgets, bounded optimization loops, packing, and synthesis.
3. **Transparent Data Provenance (Zero Fabrication)**: Every fare, hotel rate, tax, route, and forecast is strictly badged (`API_SH_LIVE`, `BOOKING_ROOMS_VERIFIED`, `GEOAPIFY_DISCOVERY_ONLY`, `ESTIMATED_ASSUMPTION`, `UNKNOWN`, `UNAVAILABLE_EXTERNAL_SEARCH`). Missing data is marked explicitly unavailable rather than invented.
4. **Real Travel Provider & Booking Architecture**:
   - **API.SH Live Flights & Hotels (`APISH_KEY`)**: Real-time Google Flights fares (total all-passenger pricing with multi-segment layovers & convenience scoring) plus Booking.com property discovery & room-level pricing including taxes/fees (`total_with_taxes`, cancellation policies, meal plans), protected by TTL caching and single-flight deduplication.
   - **Additional Supplier Paths**: Optional Duffel v2 (`SANDBOX_CONFIRMED` with `duffel_test_*` tokens) and Amadeus Self-Service adapters.
   - **Verified Search Deep Links**: HTTPS allowlisted redirects to Google Flights, MakeMyTrip, ixigo, and Booking.com / Google Hotels (`EXTERNAL_CHECKOUT`). All legacy `flightdemo/` and `hoteldemo/` prototype portals have been permanently removed.
   - **Persistent Booking Ledger**: Order state transitions (`SEARCHED` → `OFFER_SELECTED` → `REVALIDATION_REQUIRED` → `PENDING_USER_APPROVAL` → `EXTERNAL_CHECKOUT` / `SANDBOX_CONFIRMED` / `CANCELLED`) persisted in `booking_records` with `idempotency_key` duplicate prevention.
5. **Dynamic Disruption Replanning & Voice Input**: Resilient adaptation to simulated flight delays (`[SIMULATED]`), weather hazards, and budget cuts while preserving confirmed bookings, paired with browser Web Speech API voice input in the Planner.
6. **Vector Blueprint & Calendar Export**: Client-side `plan.pdf` export plus RFC 5545 `.ics` calendar downloads (`/api/trips/{trip_id}/export/ics`).

---

## 🏛️ System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           1. AITrip Web Frontend                            │
│                 http://localhost:5173  (React 19 + Vite)                    │
│                                                                             │
│   • 3D WebGL Globe (Three.js / React Three Fiber) + Web Speech Voice Input │
│   • Natural Language Prompt Parser & Date Validation                        │
│   • Flights & Hotels Selector (API.SH live Google Flights & Booking.com)    │
│   • Itinerary Timeline & Geoapify Routing v1 Waypoint Map (Leaflet)         │
│   • Confirmed vs Estimated Financial Budget Dashboard (Decimal Math)        │
│   • Official PDF (plan.pdf) & Calendar (.ics) Export                        │
└──────────────────────┬───────────────────────────────▲──────────────────────┘
                       │                               │
       Verified HTTPS Redirects                REST API Calls & Telemetry
     (Google Flights, Booking.com)                     │
                       │                               │
                       ▼                               ▼
┌──────────────────────────────────────────────┐ ┌─────────────────────────────┐
│        External Commercial Portals           │ │    2. FastAPI AI Backend     │
│  • Google Flights, MakeMyTrip, ixigo         │ │  http://127.0.0.1:8000       │
│  • Booking.com, Google Hotels                │ │  • LangGraph StateGraph     │
│  (Strict domain allowlist; zero fake PNRs)   │ │  • API.SH, Geoapify, Groq   │
└──────────────────────────────────────────────┘ │  • Open-Meteo, Frankfurter  │
                                                 │  • SQLAlchemy ORM (14 tbls) │
                                                 └─────────────────────────────┘
```

---

## 🤖 The 10 Specialized LangGraph Agents

The trip planning pipeline uses a directed acyclic graph orchestrated by LangGraph:

| # | Agent Node | Primary Responsibility | Data Source / Method |
|---|:---|:---|:---|
| 1 | **Research Agent** | Cultural highlights, local customs, peak seasons | Google Places, Curated Atlas & GIS |
| 2 | **Weather Agent** | 7-day temperature, precipitation, and conditions | Open-Meteo API with seasonal fallback |
| 3 | **Transport Agent** | Corridor distance, flight duration, ground transit | Spherical Haversine trigonometry & IATA fleet |
| 4 | **Hotel Agent** | Curated accommodations matching budget tier | Regional stay catalogs with unreserved status |
| 5 | **Experiences Agent**| Morning, afternoon, and evening pacing | Geoapify / OpenStreetMap POI clustering |
| 6 | **Safety Agent** | Regional emergency numbers and medical advisories | International consular database & local emergency specs |
| 7 | **Budget Agent** | Categorized financial allocation (stay, travel, food) | Multi-tier econometric cost algorithms |
| 8 | **Conflict Agent** | Schedule collisions and weather conflict alerts | Automated time-window and meteorological checks |
| 9 | **Optimizer Agent** | Chronological day-by-day synthesis and waypoint map | Spatial TSP heuristic and itinerary compiler |
| 10 | **Replanning Agent**| Dynamic recalculation upon delays, rain, budget cuts | Targeted subgraph re-execution with delta preservation |

---

## 🔒 Honest Booking Redirect & Supplier Model

Direct automated commercial airline ticketing and paid hotel settlement require partner KYC and payment settlement. Accordingly, AITrip enforces strict truthfulness across all search and booking flows:

- **Verified External Search Redirects**: Deep links to trusted providers (`google.com/travel/flights`, `makemytrip.com`, `ixigo.com`, `booking.com`, `google.com/travel/hotels`) validated via `BookingLinkService.validate_redirect_url()` (HTTPS + domain allowlist + RFC 3986 encoding).
- **Live Pricing Without Fake PNRs**: Fares from API.SH Google Flights and room totals/taxes from Booking.com are presented for transparent cost review (`EXTERNAL_CHECKOUT`); no synthetic PNRs or fabricated reservation numbers are ever created.
- **Duffel Sandbox Mode**: When `DUFFEL_ACCESS_TOKEN=duffel_test_...` is set, revalidation & sandbox orders are strictly labeled `SANDBOX_CONFIRMED` and require explicit user approval.

---

## 🗄️ PostgreSQL Database Schema

The backend uses **SQLAlchemy** to interface with PostgreSQL:

```sql
-- Core entities managed by AITrip backend
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE trips (
    id VARCHAR(64) PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    title VARCHAR(255) NOT NULL,
    origin VARCHAR(100) NOT NULL,
    destination VARCHAR(100) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    duration_days INTEGER NOT NULL,
    travelers INTEGER DEFAULT 1,
    budget_tier VARCHAR(20) DEFAULT 'medium',
    total_budget_inr NUMERIC(12, 2),
    itinerary_data JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'planned',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE destinations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    country VARCHAR(100) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    category VARCHAR(50),
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE activities (
    id SERIAL PRIMARY KEY,
    destination_id INTEGER REFERENCES destinations(id),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    cost_inr NUMERIC(10, 2) DEFAULT 0.0,
    duration_hours NUMERIC(4, 2) DEFAULT 2.0
);
```

---

## 🛠️ Technology Stack

| Component | Technologies |
| :--- | :--- |
| **Main Frontend** | React 19, Vite 8, Tailwind CSS, Three.js, React Three Fiber, Lucide React |
| **AI Orchestration** | LangGraph, LangChain, Groq API, 16-Node StateGraph + Bounded Loop |
| **Backend API** | Python 3.13+, FastAPI, Uvicorn, Pydantic v2, Decimal Finance Math |
| **Travel & GIS APIs** | API.SH (Google Flights & Booking.com), Geoapify Places v2 & Routing v1, Open-Meteo, Frankfurter, MapTiler, Tavily |
| **Database** | PostgreSQL 14+ / SQLite Fallback (`aitrip.db`), SQLAlchemy ORM (14 Tables) |
| **Geospatial & Mapping** | Leaflet.js, Esri World Dark Gray Canvas, Geoapify Routing Polylines, Geodesic Haversine Fallback |
| **Exports & Audio** | jsPDF Vector PDF Engine, RFC 5545 `.ics` Calendar Generator, Web Speech API |
| **Testing** | Python `unittest` suite (`test_full_suite.py` — 20 tests `A`–`T`) + Playwright E2E |

---

## 🚀 Getting Started & Local Setup

### Prerequisites
- **Node.js** (v18.0.0 or higher) & **npm**
- **Python** (v3.10 or higher)
- **PostgreSQL** (running locally on port 5432, default db: `aitrip` or `myapp`)
- **Git**

---

### Step 1: Clone the Repository

```bash
git clone https://github.com/sriram32134/final-year-project.git
cd final-year-project
```

---

### Step 2: Backend Setup (FastAPI + PostgreSQL)

1. Navigate to the main application directory:
   ```bash
   cd AItrip-main
   ```

2. Create and activate a Python virtual environment:
   ```bash
   # Windows (PowerShell)
   python -m venv venv
   .\venv\Scripts\Activate.ps1

   # macOS / Linux
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install required Python packages:
   ```bash
   pip install -r requirements.txt
   ```

4. Configure your `.env` file in `AItrip-main/.env`:
   ```env
   # PostgreSQL Database URL
   DATABASE_URL=postgresql://postgres:postgres@localhost:5432/myapp

   # AI & Map API Keys (optional; system features robust fallbacks when missing)
   GROQ_API_KEY=your_groq_api_key_here
   GEMINI_API_KEY=your_gemini_api_key_here
   VITE_MAPTILER_API_KEY=your_maptiler_key_here

   # Backend Ports
   BACKEND_PORT=8000
   VITE_BACKEND_URL=http://127.0.0.1:8000
   ```

5. Start the FastAPI backend server:
   ```bash
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   *Interactive API docs available at `http://127.0.0.1:8000/docs`.*

---

### Step 3: Start the React Frontend

```bash
cd AItrip-main
npm install
npm run dev
```

---

## 🌐 Port Allocation Summary

| Service | Port | Description |
| :--- | :--- | :--- |
| **AITrip Main App** | `http://localhost:5173` | Core travel planner, 3D globe & itinerary dashboard |
| **FastAPI Backend** | `http://127.0.0.1:8000` | LangGraph agent pipeline, REST APIs & booking link service |

---

## 🧪 Automated Verification Suite

The repository includes a 20-stage automated verification suite (`AItrip-main/backend/tests/test_full_suite.py`, Tests `A`–`T`) covering orchestration, IATA resolution, API.SH flight/hotel normalization, Geoapify Routing v1, Open-Meteo horizon gating, `Decimal` budget separation, Duffel sandbox flows, DB persistence, and cache/retry resilience:

```bash
cd AItrip-main
python -u -m unittest backend.tests.test_full_suite
```

See [`docs/TEST_RESULTS.md`](./docs/TEST_RESULTS.md) for the complete `A`–`T` matrix, production frontend build output, and Playwright End-to-End verification report.

---

## 📋 Primary REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/trips/plan` | Triggers LangGraph multi-agent trip synthesis pipeline |
| `GET` | `/api/trips` | Retrieves all saved trips from PostgreSQL database |
| `GET` | `/api/trips/{id}` | Fetches detailed trip itinerary by unique identifier |
| `POST` | `/api/trips/{id}/replan` | Dispatches dynamic replanning condition adaptation |
| `GET` | `/api/locations/search` | Performs multi-tier global destination autocomplete search |
| `POST` | `/api/locations/resolve` | Normalizes place name to GPS coordinates and imagery |
| `POST` | `/api/booking/flight-links` | Generates verified external flight search URLs |
| `POST` | `/api/booking/hotel-links` | Generates verified external hotel search URLs |
| `POST` | `/api/booking/validate-redirect` | Validates arbitrary redirect destination against allowlist |

---

## 👥 Contributors

- **Jnana Sriram Ubbisetti** ([@sriram32134](https://github.com/sriram32134))
- **Sohan Kumar Sahu** ([@sohan-12](https://github.com/sohan-12))

---

## 📄 License & Academic Note

This project is developed as an academic Final Year Project under the MIT License.
AITrip displays real-time flight and hotel availability for planning transparency; commercial ticketing and hotel reservations must be completed directly on external provider checkout portals (or explicitly enabled Duffel sandbox mode).
