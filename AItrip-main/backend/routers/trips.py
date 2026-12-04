"""
AITrip Trips, Replanning, Monitoring & Conversational Modification Router.
Full SQLAlchemy persistence via `plan_payload_json` + relational child tables
plus before/after revision snapshots in `trip_revisions`.
"""

import uuid
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from backend.models.location import (
    TripPlanRequest,
    TripPlanResponse,
    TripReplanRequest,
    TripReplanResponse,
    AgentTelemetryEvent,
)
from backend.agents.supervisor import SupervisorAgent, MonitoringAgent, ConversationalAgent
from backend.database import SessionLocal
from backend.models.db_models import (
    Trip,
    TripDestination,
    TripSegment,
    TripActivity,
    AgentRun,
    AgentEvent,
    TripRevision,
    WeatherRecord,
    BookingRecord,
)

router = APIRouter(prefix="/api/trips", tags=["trips"])

_TRIP_STORE: Dict[str, TripPlanResponse] = {}
_RECENT_PLAN_CACHE: Dict[str, Any] = {}


class ConversationalModifyRequest(BaseModel):
    instruction: str


def _persist_trip_to_db(plan: TripPlanResponse):
    try:
        with SessionLocal() as db:
            payload_json = plan.model_dump_json()
            db_trip = Trip(
                id=plan.tripId,
                origin_name=plan.origin.name,
                origin_lat=plan.origin.latitude,
                origin_lng=plan.origin.longitude,
                destination_name=plan.destination.name,
                destination_lat=plan.destination.latitude,
                destination_lng=plan.destination.longitude,
                start_date=plan.startDate,
                end_date=plan.endDate,
                duration_days=plan.durationDays,
                travelers=plan.travelers,
                budget=plan.estimatedBudget.get("totalEstimated", 30000.0),
                currency="INR",
                summary=plan.summary,
                plan_payload_json=payload_json,
                status=plan.status,
            )
            db.merge(db_trip)

            db.query(TripDestination).filter(TripDestination.trip_id == plan.tripId).delete()
            db.query(AgentRun).filter(AgentRun.trip_id == plan.tripId).delete()
            db.query(AgentEvent).filter(AgentEvent.trip_id == plan.tripId).delete()
            db.query(TripActivity).filter(TripActivity.trip_id == plan.tripId).delete()

            dest = TripDestination(
                id=f"td-{uuid.uuid4().hex[:8]}",
                trip_id=plan.tripId,
                name=plan.destination.name,
                country=plan.destination.country,
                latitude=plan.destination.latitude,
                longitude=plan.destination.longitude,
            )
            db.add(dest)

            run = AgentRun(
                id=f"run-{uuid.uuid4().hex[:8]}",
                trip_id=plan.tripId,
                trigger_type="plan_creation",
                status="completed",
                total_events=len(plan.agentEvents),
            )
            db.add(run)

            for ev in plan.agentEvents:
                db.add(
                    AgentEvent(
                        id=f"ev-{uuid.uuid4().hex[:8]}",
                        run_id=run.id,
                        trip_id=plan.tripId,
                        agent_name=ev.agent,
                        status=ev.status,
                        message=ev.message,
                        timestamp=ev.timestamp,
                        details_json=json.dumps(ev.details) if ev.details else None,
                    )
                )

            for day in plan.itinerary:
                for act in day.activities:
                    db.merge(
                        TripActivity(
                            id=act.id,
                            trip_id=plan.tripId,
                            day_number=day.day,
                            time_slot=act.time,
                            title=act.title,
                            description=act.description,
                            location=act.location,
                            latitude=act.lat,
                            longitude=act.lng,
                            category=act.category,
                            cost=act.cost,
                            duration=act.duration,
                            transit_time=act.transitTime,
                            icon=act.icon,
                        )
                    )

            if plan.weatherOverview and plan.weatherOverview.get("available", True) and plan.weatherOverview.get("source") != "unavailable":
                db.query(WeatherRecord).filter(WeatherRecord.trip_id == plan.tripId).delete()
                daily_forecasts = plan.weatherOverview.get("dailyForecasts", [])
                if daily_forecasts:
                    for df in daily_forecasts:
                        db.add(
                            WeatherRecord(
                                id=f"wx-{uuid.uuid4().hex[:8]}",
                                trip_id=plan.tripId,
                                destination=plan.destination.name,
                                latitude=plan.destination.latitude,
                                longitude=plan.destination.longitude,
                                forecast_date=df.get("date"),
                                temperature_max=df.get("max_temp"),
                                temperature_min=df.get("min_temp"),
                                weather_code=df.get("code"),
                                precipitation_probability=df.get("precipitation_prob"),
                                humidity=plan.weatherOverview.get("humidity"),
                            )
                        )

            if plan.transportRecommendation:
                db.query(TripSegment).filter(TripSegment.trip_id == plan.tripId).delete()
                tr = plan.transportRecommendation
                db.add(
                    TripSegment(
                        id=f"seg-{uuid.uuid4().hex[:8]}",
                        trip_id=plan.tripId,
                        from_name=str(tr.get("origin") or plan.origin.name),
                        to_name=str(tr.get("destination") or plan.destination.name),
                        transit_mode=str(tr.get("primaryMode") or "Flight / Corridor"),
                        estimated_duration=str(tr.get("transitTime") or "2 hours"),
                        estimated_cost=float(tr.get("estimatedCostPerPerson") or 0.0),
                        sequence_order=1,
                    )
                )

            db.commit()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"DB persistence error: {e}")


def _attach_revisions_and_bookings(data: Dict[str, Any], trip_id: str, db) -> Dict[str, Any]:
    revs = db.query(TripRevision).filter(TripRevision.trip_id == trip_id).order_by(TripRevision.revision_number.asc()).all()
    history = []
    for r in revs:
        before_snap = None
        after_snap = None
        try:
            before_snap = json.loads(r.before_snapshot_json) if r.before_snapshot_json else None
            after_snap = json.loads(r.after_snapshot_json) if r.after_snapshot_json else None
        except Exception:
            pass
        history.append({
            "revisionNumber": r.revision_number,
            "conditionChange": r.condition_change,
            "disruptionType": r.disruption_type,
            "summary": r.summary,
            "beforeSnapshot": before_snap,
            "afterSnapshot": after_snap,
            "timestamp": r.created_at.isoformat() if r.created_at else "",
        })
    data["replanHistory"] = history

    # Overlay confirmed / sandbox / external booking records onto transport & hotel
    bookings = db.query(BookingRecord).filter(BookingRecord.trip_id == trip_id).order_by(BookingRecord.created_at.desc()).all()
    for b in bookings:
        if b.status == "CANCELLED":
            continue
        if b.service_type == "flight" and isinstance(data.get("transportRecommendation"), dict):
            data["transportRecommendation"]["bookingStatus"] = b.status
            data["transportRecommendation"]["bookingReference"] = b.supplier_reference
            data["transportRecommendation"]["bookingMode"] = b.booking_mode
        elif b.service_type == "hotel" and isinstance(data.get("hotelRecommendation"), dict):
            data["hotelRecommendation"]["bookingStatus"] = b.status
            data["hotelRecommendation"]["bookingReference"] = b.supplier_reference
            data["hotelRecommendation"]["bookingMode"] = b.booking_mode
    return data


def _convert_db_trip_to_response(db_trip: Trip, db) -> TripPlanResponse:
    trip_id = db_trip.id

    # 1. Rehydrate full plan from persisted JSON payload (survives server restarts without data loss!)
    if db_trip.plan_payload_json:
        try:
            raw_data = json.loads(db_trip.plan_payload_json)
            raw_data = _attach_revisions_and_bookings(raw_data, trip_id, db)
            return TripPlanResponse(**raw_data)
        except Exception:
            pass

    if trip_id in _TRIP_STORE:
        raw = _TRIP_STORE[trip_id].model_dump()
        raw = _attach_revisions_and_bookings(raw, trip_id, db)
        return TripPlanResponse(**raw)

    # 2. Relational reconstruction fallback (legacy rows without plan_payload_json)
    db_dest = db.query(TripDestination).filter(TripDestination.trip_id == trip_id).first()
    dest_name = db_dest.name if db_dest else db_trip.destination_name
    dest_country = db_dest.country if db_dest else "Global"
    dest_lat = db_dest.latitude if db_dest else db_trip.destination_lat
    dest_lng = db_dest.longitude if db_dest else db_trip.destination_lng

    weather_recs = db.query(WeatherRecord).filter(WeatherRecord.trip_id == trip_id).order_by(WeatherRecord.created_at.asc()).all()
    daily_forecasts = [
        {
            "date": w.forecast_date,
            "max_temp": w.temperature_max,
            "min_temp": w.temperature_min,
            "code": w.weather_code,
            "precipitation_prob": w.precipitation_probability,
        }
        for w in weather_recs
    ]

    weather_overview = {
        "available": bool(weather_recs),
        "destination": dest_name,
        "tempC": round(weather_recs[0].temperature_max) if weather_recs and weather_recs[0].temperature_max is not None else 24,
        "highC": round(weather_recs[0].temperature_max) if weather_recs and weather_recs[0].temperature_max is not None else 28,
        "lowC": round(weather_recs[0].temperature_min) if weather_recs and weather_recs[0].temperature_min is not None else 19,
        "condition": "Meteorological Observations Active" if weather_recs else "Weather Data Unavailable",
        "rainProbability": round(weather_recs[0].precipitation_probability) if weather_recs and weather_recs[0].precipitation_probability is not None else 0,
        "source": "open-meteo",
        "dailyForecasts": daily_forecasts,
    }

    db_events = db.query(AgentEvent).filter(AgentEvent.trip_id == trip_id).all()
    agent_events = [
        {"agent": ev.agent_name, "status": ev.status or "completed", "message": ev.message, "timestamp": ev.timestamp or "00:00:00"}
        for ev in db_events
    ]

    db_acts = db.query(TripActivity).filter(TripActivity.trip_id == trip_id).all()
    day_map: Dict[int, List[Dict[str, Any]]] = {}
    for act in db_acts:
        day_map.setdefault(act.day_number, []).append({
            "id": act.id,
            "time": act.time_slot or "09:00",
            "title": act.title,
            "description": act.description or "",
            "location": act.location or dest_name,
            "lat": act.latitude or dest_lat,
            "lng": act.longitude or dest_lng,
            "category": act.category or "Activity",
            "cost": act.cost or 0.0,
            "duration": act.duration or "2 hours",
            "transitTime": act.transit_time or "15 mins transit",
            "icon": act.icon or "Compass",
        })

    itinerary_days = [
        {"day": d_num, "title": f"Day {d_num}: Exploration", "activities": day_map[d_num]}
        for d_num in sorted(day_map.keys())
    ]

    response_data = {
        "tripId": db_trip.id,
        "status": db_trip.status or "completed",
        "origin": {"name": db_trip.origin_name, "latitude": db_trip.origin_lat, "longitude": db_trip.origin_lng},
        "destination": {"name": dest_name, "country": dest_country, "latitude": dest_lat, "longitude": dest_lng},
        "startDate": db_trip.start_date,
        "endDate": db_trip.end_date,
        "summary": db_trip.summary or f"Personalized expedition to {dest_name}",
        "durationDays": db_trip.duration_days,
        "travelers": db_trip.travelers,
        "estimatedBudget": {"totalEstimated": db_trip.budget, "currency": db_trip.currency or "INR"},
        "weatherOverview": weather_overview,
        "transportRecommendation": {"origin": db_trip.origin_name, "destination": dest_name, "bookingStatus": "EXTERNAL_CHECKOUT"},
        "hotelRecommendation": {"name": f"{dest_name} Accommodation Search", "bookingStatus": "EXTERNAL_CHECKOUT"},
        "safetyAdvisories": {"advisories": ["Standard tourist corridor safe"], "emergencyContacts": {"police": "112"}},
        "packingChecklist": [],
        "itinerary": itinerary_days,
        "agentEvents": agent_events,
        "conflictsDetected": [],
        "optimizationsApplied": ["Reconstructed from database"],
    }
    response_data = _attach_revisions_and_bookings(response_data, trip_id, db)
    return TripPlanResponse(**response_data)


@router.get("", response_model=List[TripPlanResponse])
async def list_trips():
    try:
        with SessionLocal() as db:
            db_trips = db.query(Trip).order_by(Trip.created_at.desc()).all()
            if not db_trips:
                return []
            results = []
            seen_ids = set()
            for db_trip in db_trips:
                if db_trip.id in seen_ids:
                    continue
                seen_ids.add(db_trip.id)
                results.append(_convert_db_trip_to_response(db_trip, db))
            return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database trips retrieval error: {str(e)}")


@router.post("", response_model=TripPlanResponse)
async def create_trip(request: TripPlanRequest):
    plan = await SupervisorAgent.orchestrate_plan(request)
    _TRIP_STORE[plan.tripId] = plan
    _persist_trip_to_db(plan)
    return plan


@router.post("/plan", response_model=TripPlanResponse)
async def plan_trip(request: TripPlanRequest):
    try:
        cache_key = f"{request.origin.name.lower()}:{request.destination.name.lower()}:{request.startDate}:{request.durationDays}:{request.travelers}:{request.budget}"
        now_ts = datetime.now(timezone.utc).timestamp()

        if cache_key in _RECENT_PLAN_CACHE:
            cached_entry = _RECENT_PLAN_CACHE[cache_key]
            if now_ts - cached_entry.get("time", 0) < 10.0:
                return cached_entry.get("plan")

        plan = await SupervisorAgent.orchestrate_plan(request)
        _TRIP_STORE[plan.tripId] = plan
        _persist_trip_to_db(plan)
        _RECENT_PLAN_CACHE[cache_key] = {"time": now_ts, "plan": plan}
        return plan
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI Trip Planning orchestration error: {str(e)}")


@router.get("/{trip_id}", response_model=TripPlanResponse)
async def get_trip(trip_id: str):
    try:
        with SessionLocal() as db:
            db_trip = db.query(Trip).filter(Trip.id == trip_id).first()
            if not db_trip:
                raise HTTPException(status_code=404, detail="Trip not found")
            return _convert_db_trip_to_response(db_trip, db)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database trip retrieval error: {str(e)}")


async def _execute_and_persist_replan(trip_id: str, request: TripReplanRequest) -> TripReplanResponse:
    preserved = []
    before_itinerary = request.currentTrip.get("itinerary", request.currentTrip.get("days", []))
    try:
        with SessionLocal() as db:
            b_rows = db.query(BookingRecord).filter(BookingRecord.trip_id == trip_id).all()
            preserved = [
                {
                    "id": b.id,
                    "serviceType": b.service_type,
                    "status": b.status,
                    "supplierReference": b.supplier_reference,
                    "itemTitle": b.item_title,
                }
                for b in b_rows
                if b.status in ("CONFIRMED", "SANDBOX_CONFIRMED", "EXTERNAL_CHECKOUT")
            ]
    except Exception:
        pass

    replan = await SupervisorAgent.replan_trip(request, preserved_bookings=preserved)

    # Save revision snapshot & update persisted Trip payload
    try:
        with SessionLocal() as db:
            existing_count = db.query(TripRevision).filter(TripRevision.trip_id == trip_id).count()
            after_dump = [d.model_dump() for d in replan.updatedItinerary]
            rev = TripRevision(
                id=f"rev-{uuid.uuid4().hex[:8]}",
                trip_id=trip_id,
                revision_number=existing_count + 1,
                condition_change=request.conditionChange,
                disruption_type=request.disruptionType,
                summary=replan.replanSummary,
                before_snapshot_json=json.dumps(before_itinerary),
                after_snapshot_json=json.dumps(after_dump),
                preserved_bookings_json=json.dumps(preserved),
            )
            db.add(rev)

            db_trip = db.query(Trip).filter(Trip.id == trip_id).first()
            if db_trip and db_trip.plan_payload_json:
                payload = json.loads(db_trip.plan_payload_json)
                payload["itinerary"] = after_dump
                db_trip.plan_payload_json = json.dumps(payload)

            db.commit()
    except Exception:
        pass

    if trip_id in _TRIP_STORE:
        _TRIP_STORE[trip_id].itinerary = replan.updatedItinerary

    return replan


@router.post("/{trip_id}/replan", response_model=TripReplanResponse)
async def replan_specific_trip(trip_id: str, request: TripReplanRequest):
    try:
        request.tripId = trip_id
        return await _execute_and_persist_replan(trip_id, request)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI Dynamic Replanning error: {str(e)}")


@router.post("/replan", response_model=TripReplanResponse)
async def replan_trip(request: TripReplanRequest):
    try:
        return await _execute_and_persist_replan(request.tripId, request)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI Dynamic Replanning error: {str(e)}")


@router.post("/{trip_id}/modify")
async def conversational_modify_trip(trip_id: str, body: ConversationalModifyRequest):
    """Applies natural-language conversational edits to an existing trip without full regeneration."""
    with SessionLocal() as db:
        db_trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if not db_trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        current_resp = _convert_db_trip_to_response(db_trip, db)
        result = await ConversationalAgent.modify_trip(current_resp.model_dump(), body.instruction)
        if result.get("modified"):
            before_itin = current_resp.model_dump().get("itinerary", [])
            after_itin = result["itinerary"]
            existing_count = db.query(TripRevision).filter(TripRevision.trip_id == trip_id).count()
            db.add(
                TripRevision(
                    id=f"rev-{uuid.uuid4().hex[:8]}",
                    trip_id=trip_id,
                    revision_number=existing_count + 1,
                    condition_change=body.instruction,
                    disruption_type="custom",
                    summary=result.get("message", "Conversational edit"),
                    before_snapshot_json=json.dumps(before_itin),
                    after_snapshot_json=json.dumps(after_itin),
                )
            )
            if db_trip.plan_payload_json:
                payload = json.loads(db_trip.plan_payload_json)
                payload["itinerary"] = after_itin
                db_trip.plan_payload_json = json.dumps(payload)
            db.commit()
        return result


@router.get("/{trip_id}/monitor")
async def monitor_trip(trip_id: str):
    """On-demand MonitoringAgent check for live weather delta & persisted booking state."""
    with SessionLocal() as db:
        db_trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if not db_trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        current_resp = _convert_db_trip_to_response(db_trip, db)
        b_rows = db.query(BookingRecord).filter(BookingRecord.trip_id == trip_id).all()
        db_bookings = [
            {"id": b.id, "service_type": b.service_type, "status": b.status, "provider": b.provider, "supplier_reference": b.supplier_reference}
            for b in b_rows
        ]
        return await MonitoringAgent.check_trip_status(current_resp.model_dump(), db_bookings)


@router.get("/{trip_id}/events", response_model=List[AgentTelemetryEvent])
async def get_trip_events(trip_id: str):
    try:
        with SessionLocal() as db:
            db_events = db.query(AgentEvent).filter(AgentEvent.trip_id == trip_id).all()
            if db_events:
                return [
                    AgentTelemetryEvent(
                        agent=ev.agent_name,
                        status=ev.status or "completed",
                        message=ev.message,
                        timestamp=ev.timestamp or "00:00:00",
                    )
                    for ev in db_events
                ]
    except Exception:
        pass
    if trip_id in _TRIP_STORE:
        return _TRIP_STORE[trip_id].agentEvents
    raise HTTPException(status_code=404, detail="Trip not found")


def _load_persisted_trip(trip_id: str) -> TripPlanResponse:
    if trip_id in _TRIP_STORE:
        return _TRIP_STORE[trip_id]
    with SessionLocal() as db:
        db_trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if db_trip:
            return _convert_db_trip_to_response(db_trip, db)
    raise HTTPException(status_code=404, detail="Trip not found")


@router.get("/{trip_id}/budget")
async def get_trip_budget(trip_id: str):
    """Returns confirmed, estimated, and unknown budget breakdown for a persisted trip."""
    plan = _load_persisted_trip(trip_id)
    return plan.estimatedBudget


@router.get("/{trip_id}/export/ics")
async def export_trip_ics(trip_id: str):
    """Exports itinerary events as a standard RFC-5545 iCalendar (.ics) file."""
    plan = _load_persisted_trip(trip_id)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AITrip//Agentic AI Travel Planner//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{plan.destination.name} Travel Plan",
    ]
    for day in plan.itinerary:
        d_str = (day.date or plan.startDate or datetime.now(timezone.utc).strftime("%Y-%m-%d")).replace("-", "")
        for act in day.activities:
            t_parts = (act.time or "09:00").split(":")
            hh = int(t_parts[0]) if t_parts[0].isdigit() else 9
            mm = t_parts[1][:2] if len(t_parts) > 1 and t_parts[1][:2].isdigit() else "00"
            end_hh = min(23, hh + 2)
            start_dt = f"{d_str}T{hh:02d}{mm}00"
            end_dt = f"{d_str}T{end_hh:02d}{mm}00"
            desc = (act.description or "").replace("\n", " ").replace(",", "\\,")
            loc = (act.location or plan.destination.name).replace(",", "\\,")
            title = (act.title or "Itinerary Activity").replace(",", "\\,")
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{act.id}-{trip_id}@aitrip",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{start_dt}",
                f"DTEND:{end_dt}",
                f"SUMMARY:{title}",
                f"DESCRIPTION:{desc}",
                f"LOCATION:{loc}",
                "STATUS:TENTATIVE",
                "END:VEVENT",
            ])
    lines.append("END:VCALENDAR")
    return Response(
        content="\r\n".join(lines),
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="{trip_id}-itinerary.ics"'},
    )
