from typing import TypedDict, List, Dict, Any, Optional
from backend.models.location import (
    TripOrigin,
    TripDestination,
    DayItinerary,
    AgentTelemetryEvent,
)

class TripPlanningState(TypedDict, total=False):
    # Core User Request & Context
    trip_id: Optional[str]
    tripId: Optional[str]
    user_request: Optional[str]
    origin: Dict[str, Any]
    destination: Dict[str, Any]
    destinations: Optional[List[Dict[str, Any]]] # Multi-city support
    travel_dates: Optional[Dict[str, str]]
    startDate: Optional[str]
    endDate: Optional[str]
    departureDate: Optional[str]
    date: Optional[str]
    duration_days: int
    travelers: int
    budget: float
    currency: str
    budget_tier: str
    travel_style: str
    pace: str
    preferences: List[str]
    traveler_profiles: List[Dict[str, Any]]
    user_prompt: Optional[str]

    # Location & Provider Context
    location_context: Dict[str, Any]
    memory_context: Dict[str, Any]
    group_balance: Dict[str, Any]
    provider_availability: Dict[str, Any]

    # Agent Deliverables
    research: Dict[str, Any]
    weather_data: Dict[str, Any]
    transport: Dict[str, Any]
    transport_options: Dict[str, Any]
    alternative_transport: List[Dict[str, Any]]
    flight_offers: Optional[List[Dict[str, Any]]]
    hotel_options: Dict[str, Any]
    hotel_offers: Optional[List[Dict[str, Any]]]
    booking_verification: Dict[str, Any]
    attractions: List[Dict[str, Any]]
    local_experiences: List[Dict[str, Any]]
    route_metrics: Dict[str, Any]
    safety_information: Dict[str, Any]
    budget_analysis: Dict[str, Any]
    packing_list: List[Dict[str, Any]]
    monitoring_status: Dict[str, Any]
    warnings: List[str]

    # Multi-Agent Coordination, Bounded Loops, Conflict Resolution & Synthesis
    optimization_attempts: int
    max_optimization_attempts: int
    conflicts: List[Dict[str, Any]]
    optimizations: List[str]
    itinerary: List[Dict[str, Any]]
    updated_itinerary: Optional[List[Dict[str, Any]]]
    agent_events: List[Dict[str, Any]]
    summary: str
    final_response: Dict[str, Any]

    # Dynamic Replanning State
    condition_change: Optional[str]
    disruption_type: Optional[str]
    preserved_bookings: List[Dict[str, Any]]
    replan_summary: Optional[str]
    adaptations_applied: List[str]
