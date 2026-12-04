import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  CheckCircle,
  Sparkles,
  ArrowRight,
  Terminal,
  Sun,
  Plane,
  Hotel,
  RefreshCw,
  AlertTriangle,
} from 'lucide-react';
import { submitTripPlan } from '../services/locationResolverService.js';
import { tripService } from '../services/index.js';
import { resolveExactPlaceImage } from '../components/globe/destinationImages.js';
import { computeDayDate, getDefaultTravelDates } from '../utils/dateUtils.js';

export function GenerationPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const tripConfig = location.state || {
    origin: 'Hyderabad',
    destination: {
      name: 'Bengaluru',
      country: 'India',
      latitude: 12.9716,
      longitude: 77.5946,
    },
    days: 4,
    travelers: 2,
    budget: 40000,
    travelStyle: 'Bespoke Cultural & Scenic Discovery',
  };

  const [telemetryLogs, setTelemetryLogs] = useState([]);
  const [agentEvents, setAgentEvents] = useState([]);
  const [generatedTripId, setGeneratedTripId] = useState(null);
  const [isComplete, setIsComplete] = useState(false);
  const [isFailed, setIsFailed] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [liveMetrics, setLiveMetrics] = useState(null);
  const [countdown, setCountdown] = useState(3);
  const [runNonce, setRunNonce] = useState(0);

  const agents = [
    { id: 'weather', name: 'Weather & Safety Agents', role: 'Fetches Open-Meteo 16-day forecast & weather advisories', icon: Sun },
    { id: 'transport', name: 'Flight & Alt-Transit Agents', role: 'Queries API.SH Google Flights (INR) & external search links', icon: Plane },
    { id: 'hotel', name: 'Hotel, Routing & Optimizer Agents', role: 'Queries Booking.com rooms/taxes via API.SH, Geoapify Routing & Budget Optimizer', icon: Hotel },
  ];

  // Automatic navigation to Flights & Transit tab when generation succeeds
  useEffect(() => {
    if (!isComplete || !generatedTripId) return;
    if (countdown <= 0) {
      navigate(`/trip/${generatedTripId}?tab=transport`);
      return;
    }
    const timer = setTimeout(() => setCountdown((prev) => prev - 1), 1000);
    return () => clearTimeout(timer);
  }, [isComplete, generatedTripId, countdown, navigate]);

  const executedNonceRef = useRef(-1);

  useEffect(() => {
    if (executedNonceRef.current === runNonce) return;
    executedNonceRef.current = runNonce;

    async function executeAgentPipeline() {
      setIsFailed(false);
      setErrorMessage('');
      setIsComplete(false);

      const destRaw = tripConfig.destination;
      const destName = typeof destRaw === 'string' ? destRaw.split(',')[0].trim() : (destRaw?.name || 'Bengaluru');
      const destCountry = typeof destRaw === 'string' ? (destRaw.split(',')[1]?.trim() || 'Global') : (destRaw?.country || 'Global');
      const dLat = Number(destRaw?.latitude ?? destRaw?.lat ?? 12.9716);
      const dLng = Number(destRaw?.longitude ?? destRaw?.lng ?? 77.5946);
      const defaults = getDefaultTravelDates();

      setTelemetryLogs([
        `[SupervisorAgent] Dispatching POST /api/trips/plan for ${tripConfig.origin || 'Hyderabad'} -> ${destName}, ${destCountry}...`,
        `[SupervisorAgent] Awaiting genuine LangGraph StateGraph completion (no simulated timers)...`,
      ]);

      const planRequest = {
        origin: {
          name: tripConfig.origin || 'Hyderabad',
          latitude: 17.385,
          longitude: 78.4867,
          country: 'India',
        },
        destination: {
          name: destName,
          country: destCountry,
          region: typeof destRaw === 'object' ? destRaw?.region : null,
          latitude: dLat,
          longitude: dLng,
          type: typeof destRaw === 'object' ? destRaw?.type : 'city',
          image: typeof destRaw === 'object' ? destRaw?.image : null,
          shortDescription: typeof destRaw === 'object' ? destRaw?.shortDescription : null,
        },
        durationDays: Number(tripConfig.days) || 4,
        travelers: Number(tripConfig.travelers) || 2,
        budget: Number(tripConfig.budget) || (tripConfig.budgetTier?.includes('Luxury') ? 70000 : 40000),
        budgetTier: tripConfig.budgetTier || 'Comfort (Curated Boutique)',
        travelStyle: tripConfig.travelStyle || 'Bespoke Cultural & Scenic Discovery',
        pace: tripConfig.pace || 'Moderate (Balanced Exploration)',
        preferences: ['nature', 'scenic', 'heritage', 'relaxed', 'culinary'],
        startDate: tripConfig.startDate || defaults.startDate,
        endDate: tripConfig.endDate || defaults.endDate,
        userPrompt: tripConfig.userPrompt,
      };

      try {
        const response = await submitTripPlan(planRequest);
        if (!response || !response.tripId) {
          throw new Error('Backend returned empty orchestration response.');
        }

        setLiveMetrics(response);
        const realEvents = response.agentEvents || response.agent_events || [];
        setAgentEvents(realEvents);
        setTelemetryLogs(
          realEvents.length > 0
            ? realEvents.map((ev) => `[${ev.agent} | ${ev.timestamp || 'UTC'}] ${ev.message}`)
            : ['[SupervisorAgent] LangGraph multi-agent workflow completed cleanly.']
        );

        const formattedDays = (response.itinerary || []).map((day, idx) => ({
          day: day.day || idx + 1,
          date: day.date || computeDayDate(planRequest.startDate, idx),
          title: day.title || `Day ${idx + 1}: Discovering ${destName}`,
          theme: day.theme || 'Signature exploration and regional gastronomy.',
          activities: (day.activities || []).map((act, actIdx) => ({
            id: act.id || `act-${idx + 1}-${actIdx + 1}`,
            time: act.time || '10:00',
            title: act.title || 'Curated Exploration Node',
            description: act.description || `Experience highlights in ${destName}.`,
            location: act.location || `${destName} Central`,
            lat: act.lat || dLat + 0.005 * (actIdx + 1),
            lng: act.lng || dLng + 0.004 * (actIdx + 1),
            category: act.category || 'Sightseeing',
            cost: act.cost || 0,
            duration: act.duration || '2 hours',
            transitTime: act.transitTime || '15 mins transit',
            icon: act.icon || 'Compass',
          })),
        }));

        const tr = response.transportRecommendation || {};
        const hr = response.hotelRecommendation || {};

        const newTrip = await tripService.createTrip({
          id: response.tripId,
          title: `${destName} Multi-Agent Expedition`,
          origin: planRequest.origin.name,
          destinationName: `${destName}, ${destCountry}`,
          coverImage:
            (typeof destRaw === 'object' && destRaw.image) ||
            response.destination?.image ||
            resolveExactPlaceImage(destName, destCountry) ||
            'https://images.unsplash.com/photo-1488646953014-85cb44e25828?auto=format&fit=crop&w=1600&q=80',
          startDate: response.startDate || planRequest.startDate,
          endDate: response.endDate || planRequest.endDate,
          durationDays: planRequest.durationDays,
          travelers: planRequest.travelers,
          tripStyle: tripConfig.travelStyle || 'Bespoke Curated Travel',
          pace: tripConfig.pace || 'Moderate (Balanced Exploration)',
          budgetTier: planRequest.budgetTier,
          summary: response.summary,
          budget: {
            total: response.estimatedBudget?.userBudget || planRequest.budget,
            totalEstimated: response.estimatedBudget?.totalEstimated || planRequest.budget,
            spent: 0,
            breakdown: response.estimatedBudget || {},
          },
          weather: response.weatherOverview || {},
          transport: {
            mode: tr.primaryMode || 'Flight / Air Corridor',
            transitTime: tr.transitTime || tr.duration || 'Estimated Corridor',
            alternativeTransport: response.alternativeTransport || [],
            flight: {
              airline: tr.airline || tr.provider || 'Air Corridor',
              flightNumber: tr.flightNumber || 'ESTIMATED-CORRIDOR',
              origin: tr.origin || planRequest.origin.name,
              destination: tr.destination || destName,
              departureDate: response.startDate || planRequest.startDate,
              departureAirport: tr.departureAirport || `${planRequest.origin.name} Gateway`,
              arrivalAirport: tr.arrivalAirport || `${destName} Terminal`,
              departureTime: tr.departureTime || 'Check Portal',
              arrivalTime: tr.arrivalTime || 'Check Portal',
              duration: tr.duration || tr.transitTime || 'Estimated',
              aircraft: tr.aircraft || 'Verify Carrier',
              stops: tr.stops ?? 0,
              status: tr.bookingStatus || 'EXTERNAL_CHECKOUT',
              bookingMode: tr.isLiveApi ? 'sandbox' : 'external_checkout',
              isLiveApi: Boolean(tr.isLiveApi),
              dataQuality: tr.dataQuality || 'ESTIMATED_CORRIDOR',
              unavailableReason: tr.unavailableReason,
              pricePerPerson: tr.estimatedCostPerPerson || 4500,
              estimatedCostPerPerson: tr.estimatedCostPerPerson || 4500,
              pnr: null,
              bookingReference: null,
              portalUrl: tr.portalUrl,
              bookingRedirects: tr.bookingRedirects || [],
              flightOffers: response.flightOffers || [],
            },
          },
          hotel: {
            ...hr,
            portalUrl: hr.portalUrl,
            bookingRedirects: hr.bookingRedirects || [],
            hotelOffers: response.hotelOffers || [],
            status: hr.bookingStatus || 'EXTERNAL_CHECKOUT',
            bookingReference: null,
          },
          packingList: response.packingChecklist || [],
          emergencyContacts: Array.isArray(response.safetyAdvisories?.emergencyContacts)
            ? response.safetyAdvisories.emergencyContacts
            : [
                { role: 'Police Emergency', number: response.safetyAdvisories?.emergencyContacts?.police || '112 / 100' },
                { role: 'Medical & Ambulance', number: response.safetyAdvisories?.emergencyContacts?.ambulance || '108 / 102' },
                { role: 'National Tourist Helpline', number: response.safetyAdvisories?.emergencyContacts?.touristHelpline || '1363' },
              ],
          days: formattedDays,
          agentEvents: realEvents,
          conflictsDetected: response.conflictsDetected || [],
          optimizationsApplied: response.optimizationsApplied || [],
          routeMetrics: response.routeMetrics || null,
          monitoringStatus: response.monitoringStatus || null,
          groupBalance: response.groupBalance || null,
          providerAvailability: response.providerAvailability || null,
          replanHistory: response.replanHistory || [],
        });

        setGeneratedTripId(newTrip.id);
        setIsComplete(true);
      } catch (err) {
        console.error('LangGraph backend orchestration failed:', err);
        setIsFailed(true);
        setErrorMessage(err?.message || 'Unable to reach FastAPI LangGraph backend at http://127.0.0.1:8000.');
        setTelemetryLogs((prev) => [
          ...prev,
          `[ERROR] Multi-agent backend execution failed: ${err?.message || 'Network/API error'}.`,
        ]);
      }
    }

    executeAgentPipeline();
  }, [runNonce]);

  return (
    <div className="min-h-screen bg-space-950 font-sans py-12">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 space-y-8">
        {/* Header Status Bar */}
        <div className="text-center space-y-3">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-cyan-500/10 border border-cyan-400/30 text-cyan-300 text-xs font-bold tracking-[0.25em] uppercase font-mono">
            {isComplete ? (
              <>
                <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />
                <span className="text-emerald-300">LANGGRAPH MULTI-AGENT SYNTHESIS COMPLETE ({agentEvents.length} EVENTS)</span>
              </>
            ) : isFailed ? (
              <>
                <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                <span className="text-rose-300">ORCHESTRATION ERROR — RETRY REQUIRED</span>
              </>
            ) : (
              <>
                <RefreshCw className="w-3.5 h-3.5 text-cyan-400 animate-spin" />
                <span>EXECUTING REAL LANGGRAPH AGENTS (NO SIMULATED TIMERS)</span>
              </>
            )}
          </div>
          <h1 className="text-3xl sm:text-5xl font-black text-white uppercase tracking-tight font-sans">
            {isComplete ? 'ITINERARY SYNTHESIZED & OPTIMIZED' : isFailed ? 'PLANNING INTERRUPTED' : 'ORCHESTRATING LIVE TRAVEL AGENTS'}
          </h1>
          <p className="text-slate-300 text-sm max-w-2xl mx-auto">
            LangGraph agents are resolving real weather forecasts, flight/corridor options, Geoapify hotels, route optimization, and budget feasibility.
          </p>

          {isFailed && (
            <div className="max-w-2xl mx-auto mt-4 p-5 rounded-2xl bg-rose-950/60 border border-rose-500/40 flex flex-col sm:flex-row items-center justify-between gap-4">
              <div className="flex items-center gap-3 text-left">
                <AlertTriangle className="w-6 h-6 text-rose-400 shrink-0" />
                <div>
                  <div className="text-sm font-bold text-white uppercase">Backend Pipeline Failed</div>
                  <div className="text-xs text-rose-200 font-mono">{errorMessage}</div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  onClick={() => navigate('/planner')}
                  className="px-4 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-mono font-bold uppercase cursor-pointer"
                >
                  Back to Planner
                </button>
                <button
                  onClick={() => setRunNonce((n) => n + 1)}
                  className="px-5 py-2 rounded-xl bg-rose-500 hover:bg-rose-400 text-white text-xs font-black uppercase cursor-pointer flex items-center gap-1.5"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>Retry</span>
                </button>
              </div>
            </div>
          )}

          {isComplete && generatedTripId && (
            <div className="max-w-2xl mx-auto mt-4 p-4 rounded-2xl bg-cyan-950/80 border border-cyan-400/60 shadow-xl shadow-cyan-950/50 flex flex-col sm:flex-row items-center justify-between gap-4 animate-fade-in">
              <div className="flex items-center gap-3 text-left">
                <CheckCircle className="w-6 h-6 text-cyan-400 shrink-0" />
                <div>
                  <div className="text-sm font-black text-white uppercase tracking-wider font-sans">
                    Multi-Agent Synthesis Complete!
                  </div>
                  <div className="text-xs text-cyan-300 font-mono">
                    Opening Flights & Transit with verified offers in {countdown}s...
                  </div>
                </div>
              </div>
              <button
                onClick={() => navigate(`/trip/${generatedTripId}?tab=transport`)}
                className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-400 to-emerald-400 hover:from-cyan-300 hover:to-emerald-300 text-black text-xs font-black uppercase tracking-wider transition-all shadow-glow-cyan flex items-center gap-1.5 cursor-pointer"
              >
                <span>REVIEW FLIGHTS & OFFERS ➔</span>
              </button>
            </div>
          )}
        </div>

        {/* Main Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          <div className="lg:col-span-7 space-y-3">
            <div className="text-xs font-mono uppercase tracking-widest text-slate-400 font-semibold mb-2">
              {agentEvents.length > 0 ? `VERIFIED LANGGRAPH EXECUTION LOG (${agentEvents.length} STEPS)` : 'SPECIALIZED WORKER GROUPS'}
            </div>

            {agentEvents.length > 0 ? (
              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {agentEvents.map((ev, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-2xl border bg-space-900/70 border-white/10 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-cyan-300 font-mono uppercase">{ev.agent}</span>
                        <span className="text-[10px] font-mono text-slate-500">{ev.timestamp}</span>
                      </div>
                      <div className="text-xs text-slate-200 font-sans mt-0.5">{ev.message}</div>
                    </div>
                    <CheckCircle className={`w-4 h-4 shrink-0 ${ev.status === 'warning' ? 'text-amber-400' : 'text-emerald-400'}`} />
                  </div>
                ))}
              </div>
            ) : (
              <div className="space-y-2.5">
                {agents.map((agent) => {
                  const IconComponent = agent.icon;
                  return (
                    <div key={agent.id} className="p-3.5 rounded-2xl border bg-cyan-950/30 border-cyan-400/40 flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-9 h-9 rounded-xl bg-cyan-500/20 text-cyan-300 flex items-center justify-center">
                          <IconComponent className="w-4 h-4" />
                        </div>
                        <div>
                          <div className="text-xs font-bold text-white uppercase">{agent.name}</div>
                          <div className="text-[11px] text-slate-400">{agent.role}</div>
                        </div>
                      </div>
                      {!isFailed && <RefreshCw className="w-4 h-4 text-cyan-400 animate-spin" />}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="lg:col-span-5 space-y-6">
            <div className="p-5 rounded-3xl bg-black/80 border border-white/15 backdrop-blur-xl shadow-2xl space-y-3">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <div className="flex items-center gap-2 text-xs font-mono text-cyan-400">
                  <Terminal className="w-4 h-4" />
                  <span>LIVE AGENT TELEMETRY</span>
                </div>
              </div>

              <div className="h-64 overflow-y-auto space-y-2 text-xs font-mono text-slate-300 pr-1">
                {telemetryLogs.map((log, index) => (
                  <div key={index} className="leading-relaxed">
                    <span className="text-cyan-400">{log.slice(0, log.indexOf(']') + 1)}</span>
                    <span className="text-slate-200">{log.slice(log.indexOf(']') + 1)}</span>
                  </div>
                ))}
                {!isComplete && !isFailed && (
                  <div className="flex items-center gap-2 text-cyan-400 animate-pulse pt-2">
                    <span className="w-2 h-2 rounded-full bg-cyan-400" />
                    <span>Running backend LangGraph nodes & external API calls...</span>
                  </div>
                )}
              </div>
            </div>

            {liveMetrics && (
              <div className="p-5 rounded-3xl bg-space-900/60 border border-white/15 space-y-3 animate-fade-in">
                <div className="text-xs font-mono uppercase tracking-widest text-cyan-300 font-semibold flex items-center gap-2">
                  <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
                  <span>LIVE SYNTHESIS METRICS</span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                  <div className="p-3 rounded-2xl bg-white/5 border border-white/10">
                    <div className="text-[10px] text-slate-400">METEOROLOGY</div>
                    <div className="text-sm font-bold text-amber-400 mt-0.5">
                      {liveMetrics.weatherOverview?.tempC ?? '--'}°C
                    </div>
                    <div className="text-[10px] text-slate-300 truncate">
                      {liveMetrics.weatherOverview?.condition || 'Observed'}
                    </div>
                  </div>

                  <div className="p-3 rounded-2xl bg-white/5 border border-white/10">
                    <div className="text-[10px] text-slate-400">ESTIMATED TOTAL COST</div>
                    <div className="text-sm font-bold text-emerald-400 mt-0.5">
                      ₹{Number(liveMetrics.estimatedBudget?.totalEstimated || 0).toLocaleString('en-IN')}
                    </div>
                    <div className="text-[10px] text-slate-300 truncate">
                      User Budget: ₹{Number(liveMetrics.estimatedBudget?.userBudget || 0).toLocaleString('en-IN')}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {isComplete && generatedTripId && (
              <button
                onClick={() => navigate(`/trip/${generatedTripId}?tab=transport`)}
                className="w-full py-4 rounded-full bg-gradient-to-r from-emerald-500 to-cyan-500 hover:from-emerald-400 hover:to-cyan-400 text-black text-xs sm:text-sm font-black tracking-widest uppercase transition-all shadow-glow-cyan hover:scale-[1.02] flex items-center justify-center gap-3 cursor-pointer"
              >
                <span>OPEN FLIGHTS & TRANSIT REVIEW</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
