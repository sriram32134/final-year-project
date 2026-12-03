# AITrip — Final-Year Supervisor Demonstration Script (`docs/SUPERVISOR_DEMO.md`)

## Objective
Demonstrate genuine LangGraph multi-agent orchestration, real GIS/weather/LLM intelligence, honest booking state management, and dynamic replanning during live academic evaluation.

## Step-by-Step Demo Flow
1. **Launch Services**:
   - Backend: `cd AItrip-main && python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`
   - Frontend: `cd AItrip-main && npm run dev` (open `http://localhost:5173`)
2. **Dynamic Planner & NLP Extraction**:
   - Navigate to `/planner`. Point out dynamic future dates (14 days ahead, `min=today` enforcement) and explicit numeric total budget (`₹40,000`).
   - Enter prompt: *"Plan a 5-day trip from Hyderabad to Manali for 2 people under ₹40,000. I prefer adventure, nature, budget hotels and vegetarian food."*
   - Click **Auto-Fill Form** -> observe instant extraction of Origin (`Hyderabad`), Destination (`Manali` verified GPS), Travelers (`2`), Budget (`₹40,000`), and Tier.
3. **Real LangGraph Orchestration (`/generate`)**:
   - Click **PLAN MY TRIP**. Explain that there are zero fake progress timers—the page waits for the 16-node LangGraph graph to complete and displays real timestamped `agent_events`.
4. **Automatic Redirect to `Flights & Transit`**:
   - Note that the app automatically opens `?tab=transport` (**Flights & Transit**) first rather than skipping directly to the itinerary.
   - Show:
     - Transparent API notice explaining **Estimated Corridor Mode** when Duffel/Amadeus credentials are absent (zero spoofed live PNRs!).
     - **Alternative Transport Agent** (Flight vs Express Rail vs Intercity Coach comparison).
     - **Geoapify GIS Hotel Recommendation** + **"WHY THE AI SELECTED THIS STAY"** rationale.
5. **Booking Review & Honest Confirmation (`RealBookingModal`)**:
   - Click **REVIEW & CONFIRM BOOKINGS**.
   - Walk through `SEARCHED` → `REVALIDATION_REQUIRED` → `PENDING_USER_APPROVAL` → explicit approval checkbox → **`EXTERNAL_CHECKOUT`** (or **`SANDBOX_CONFIRMED`** if testing with a Duffel `duffel_test_*` token).
   - Click **VIEW COMPLETE ITINERARY & MAP ➔**.
6. **Agents, Conflicts, Conversational Edits & Dynamic Replanning (`AGENTS & OPS` Tab)**:
   - Open `AGENTS & OPS`: display all agent logs, Haversine `RouteOptimizationAgent` metrics, conflict resolution timeline, and test **Conversational Trip Modifier** (e.g., *"Swap Day 1 morning for Old Manali cafe walk"*).
   - Click **SIMULATE 3.5H FLIGHT DELAY [DEMO]** -> inspect **Before / After Snapshots** stored in `trip_revisions` preserving booking state!
7. **Persistent Memory & Exports**:
   - Open `/memory` to show live PostgreSQL/SQLite `user_preferences` CRUD, then export **`plan.pdf`** and **`.ics`** from Trip Details or `/execution`.
