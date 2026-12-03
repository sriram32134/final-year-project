# 🌍 AITrip — Agentic AI Travel Planner (Final Year Project)

> **An API-First, Autonomous Multi-Agent Travel Operating System.**  
> Dynamic destination resolution for anywhere on Earth with LangGraph multi-agent orchestration, real-world aviation physics, transparent data provenance, secure external booking redirects, and academic reservation simulation.

[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%7C%20Vite-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.10+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/AI%20Orchestration-LangGraph%20%7C%20LangChain-FF9900)](https://langchain-ai.github.io/langgraph/)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL%20%7C%20SQLite%20Fallback-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Three.js](https://img.shields.io/badge/3D%20Globe-Three.js%20WebGL-black?logo=three.js)](https://threejs.org/)
[![jsPDF](https://img.shields.io/badge/Document%20Engine-jsPDF%20Vector-E34F26)](https://github.com/parallax/jsPDF)
[![Test Suite](https://img.shields.io/badge/Tests-16%2F16%20Passing-brightgreen)](./docs/TEST_RESULTS.md)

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
1. **Universal Geospatial Resolution**: Dynamic resolution of global cities, remote valleys, monuments, and regions via Google Places API (New) with OpenStreetMap Nominatim and Wikimedia fallbacks.
2. **10-Agent LangGraph Supervisor Workflow**: Dedicated agents for research, weather, transit corridors, accommodations, experiences, safety, budgets, schedule conflicts, day-by-day optimization, and dynamic replanning.
3. **Transparent Data Provenance**: Every price, forecast, and route item is explicitly badged (`LIVE_API`, `GEOAPIFY_VERIFIED`, `VERIFIED_SEARCH`) so users always know the exact origin of data with zero synthetic deceptions.
4. **Real Travel Provider & Booking Architecture**:
   - **Multi-Provider Search**: Duffel Flights API & Amadeus Flight Offers API integration with Geoapify Places accommodation discovery.
   - **Verified Search Deep Links**: Deep links to trusted providers (Google Flights, MakeMyTrip, ixigo, Booking.com, Google Hotels) with pre-populated travel parameters and strict domain allowlist verification.
   - **Persistent Booking Orders**: User-authorized reservation order creation, price revalidation, and database persistence (`booking_records` table) storing real order IDs and supplier references.
   - **Archived Prototypes**: The legacy `flightdemo` and `hoteldemo` portals are preserved for classroom reference but fully decoupled from the active user-facing application.
5. **Dynamic Disruption Replanning**: Resilient adaptation to flight delays, severe weather warnings, and budget adjustments without invalidating prior reservations.
6. **Vector Blueprint Export (`plan.pdf`)**: Client-side vector itinerary generation featuring flight corridors, unreserved accommodation disclosures, day-by-day schedules, and safety advisories.

---

## 🏛️ System Architecture & Microservices

The system operates across three frontend applications and an asynchronous Python FastAPI backend:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           1. AITrip Main Platform                           │
│                 http://localhost:5173  (React 18 + Vite)                    │
│                                                                             │
│   • 3D WebGL Globe (Three.js / React Three Fiber) with flight arcs          │
│   • Natural Language Prompt Parser (Auto-Detect constraints)                │
│   • 10-Agent Telemetry Console & Real-Time Event Stream                     │
│   • Day-by-Day Timeline & Route Map (MapTiler / Esri Canvas)               │
│   • Dynamic Replanning Engine (Weather, delays, budget shocks)              │
│   • Official Itinerary PDF Export (plan.pdf)                                │
└──────────────────────┬───────────────────────────────▲──────────────────────┘
                       │                               │
        Verified External Redirects             REST API Calls & Telemetry
      (Google Flights, Booking.com)                    │
                       │                               │
                       ▼                               │
┌──────────────────────────────────────────────┐       │
│        External Commercial Providers         │       │
│  • Google Flights, MakeMyTrip, ixigo         │       │
│  • Booking.com, Google Hotels                │       │
│  (Deep search links with strict allowlist)   │       │
└──────────────────────────────────────────────┘       │
                       │                               │
       Optional Academic Sandbox Flow                  │
                       ▼                               │
┌──────────────────────────────────────────────┐       │
│      2. Flight Simulator (Port 5174)         │       │
│      3. Hotel Simulator  (Port 5175)         │───────┘
│  • [DEMO] Flight Reservation Sandbox         │
│  • [DEMO] Hotel Accommodation Sandbox        │
│  • Explicit simulated booking records        │
└──────────────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            4. FastAPI AI Backend                            │
│                        http://127.0.0.1:8000 (Python)                       │
│                                                                             │
│   • LangGraph Multi-Agent StateGraph Supervisor Workflow                     │
│   • Geodesic Haversine Distance & Transit Physics Engine                    │
│   • BookingLinkService (Domain allowlisting, query encoding & validation)   │
│   • Open-Meteo & Fallback Meteorological Estimators                         │
│   • PostgreSQL Database Persistence (SQLAlchemy models)                     │
└─────────────────────────────────────────────────────────────────────────────┘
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

## 🔒 Safe Booking Redirect & Academic Simulation Model

### 1. Verified External Search Redirects
Direct programmatic booking across commercial airlines and hotel chains without user payment authorization is neither safe nor possible without certified GDS or NDC aggregator credentials. 

AITrip provides **secure, verified external search links** with pre-populated travel parameters:
- **Flights**: Google Flights, MakeMyTrip, and ixigo.
- **Hotels**: Booking.com and Google Hotels.
- **Security Control**: Every redirect target is validated through `BookingLinkService.validate_redirect_url()`, which enforces:
  - Strict HTTPS protocol.
  - Domain allowlist verification (`google.com`, `makemytrip.com`, `ixigo.com`, `booking.com`).
  - RFC 3986 parameter encoding for query strings, origin/destination IATA codes, and dates.

### 2. Academic Simulation Portals (`[DEMO]`)
For demonstration and classroom evaluation, two dedicated microservices run on standalone ports:
- **Flight Demo (`http://localhost:5174`)**: Demonstrates flight schedule selection, seat assignment, passenger verification, and simulated ticket generation.
- **Hotel Demo (`http://localhost:5175`)**: Demonstrates room tier filtering, amenities selection, and simulated voucher creation.
- **Honest Labeling**: All outputs from these sandboxes are clearly badged with `[DEMO] Simulated Booking Recorded` to ensure complete academic transparency.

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
| **Main Frontend** | React 18, Vite, Tailwind CSS, Three.js, React Three Fiber, Lucide React |
| **Demo Microservices** | React, Vite, Bootstrap 5 (Flight & Hotel simulation portals) |
| **AI Orchestration** | LangGraph, LangChain, Groq API / Gemini API, Specialized Agent Workers |
| **Backend API** | Python 3.10+, FastAPI, Uvicorn, Pydantic v2 |
| **Database** | PostgreSQL 14+, SQLAlchemy ORM |
| **Geospatial & Mapping** | Leaflet.js, MapTiler Vector API, Esri World Dark Gray Canvas, Spherical Geodesic Math |
| **Document Generation** | jsPDF (Vector PDF rendering engine) |
| **Testing** | Python `unittest` suite (11 comprehensive test suites) |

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

### Step 3: Start the Frontend Microservices

Open three separate terminal windows:

#### Terminal 1 — Main AITrip Application (`localhost:5173`)
```bash
cd AItrip-main
npm install
npm run dev
```

#### Terminal 2 — Flight Simulation Portal (`localhost:5174`)
```bash
cd flightdemo
npm install
npm run dev
```

#### Terminal 3 — Hotel Simulation Portal (`localhost:5175`)
```bash
cd hoteldemo
npm install
npm run dev
```

---

## 🌐 Port Allocation Summary

| Service | Port | Description |
| :--- | :--- | :--- |
| **AITrip Main App** | `http://localhost:5173` | Core travel planner, 3D globe & itinerary dashboard |
| **Flight Demo Portal** | `http://localhost:5174` | Academic flight reservation simulator |
| **Hotel Demo Portal** | `http://localhost:5175` | Academic hotel reservation simulator |
| **FastAPI Backend** | `http://127.0.0.1:8000` | LangGraph agent pipeline, REST APIs & booking link service |

---

## 🧪 Automated Verification Suite

The repository includes a comprehensive 11-stage automated verification suite (`backend/tests/test_full_suite.py`) testing all agent capabilities, edge conditions, security boundaries, and database models:

```bash
# From the AItrip-main directory (with virtual environment active):
python -m unittest backend.tests.test_full_suite -v
```

### Test Matrix Summary (11/11 Passing)

| Test ID | Name | Verifies |
|:---:|:---|:---|
| **Test A** | `test_trip_a_hyderabad_to_goa` | Domestic multimodal plan: 3 travelers, 4 days, budget breakdown, weather, transport corridor, accommodation, and day-by-day itinerary. |
| **Test B** | `test_trip_b_araku_valley` | Resolution of unlisted GIS locations (Araku Valley) and 3-day itinerary generation. |
| **Test C** | `test_trip_c_paris_international` | International corridor physics (>5,000 km, wide-body aircraft, flight durations). |
| **Test D** | `test_geocoding_unlisted_destinations` | Dynamic GIS resolution across varied global destinations (Ooty, Kyoto, Munnar). |
| **Test E** | `test_weather_failure_resilience` | Pipeline resilience under simulated weather provider failure with graceful seasonal fallback. |
| **Test F** | `test_replanning_pipeline` | Dynamic replanning under budget cuts, monsoon weather warnings, and flight delays. |
| **Test G** | `test_flight_booking_redirect_service` | External flight search link generation, parameter encoding, and domain allowlist enforcement. |
| **Test H** | `test_hotel_booking_redirect_service` | External hotel search link generation, parameter encoding, and domain allowlist enforcement. |
| **Test I** | `test_missing_api_key_graceful_fallback` | Full pipeline synthesis resilience when external LLM/GDS keys are unconfigured. |
| **Test J** | `test_honest_demo_mode_status` | Verification that generated transport and stay entries have `UNRESERVED` status and `isAutomatedBooking: False`. |
| **Test K** | `test_fastapi_and_db_models` | Introspection of registered FastAPI router endpoints and PostgreSQL SQLAlchemy table definitions. |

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

This project is developed as an academic Final Year Project. Open-sourced under the MIT License.
Simulated bookings generated within the demo microservices are for instructional and portfolio demonstration purposes only and do not constitute legal contracts of carriage or hospitality reservations.
