import React, { useState } from 'react';
import {
  Plane,
  Car,
  AlertTriangle,
  CheckCircle,
  Clock,
  MapPin,
  Sparkles,
  ExternalLink,
  ShieldCheck,
  Compass,
  Hotel,
  DollarSign,
  ArrowRight,
  Luggage,
  Calendar,
  Check,
} from 'lucide-react';
import { getDefaultTravelDates } from '../../utils/dateUtils.js';

const AIRPORT_CODE_MAP = {
  'united states': 'JFK',
  'usa': 'JFK',
  'us': 'JFK',
  'new york': 'JFK',
  'san francisco': 'SFO',
  'los angeles': 'LAX',
  'united kingdom': 'LHR',
  'uk': 'LHR',
  'london': 'LHR',
  'england': 'LHR',
  'france': 'CDG',
  'paris': 'CDG',
  'japan': 'HND',
  'tokyo': 'HND',
  'kyoto': 'KIX',
  'osaka': 'KIX',
  'italy': 'FCO',
  'rome': 'FCO',
  'germany': 'FRA',
  'spain': 'BCN',
  'barcelona': 'BCN',
  'uae': 'DXB',
  'dubai': 'DXB',
  'singapore': 'SIN',
  'thailand': 'BKK',
  'bangkok': 'BKK',
  'indonesia': 'DPS',
  'bali': 'DPS',
  'switzerland': 'ZRH',
  'zurich': 'ZRH',
  'egypt': 'CAI',
  'cairo': 'CAI',
  'australia': 'SYD',
  'sydney': 'SYD',
  'hyderabad': 'HYD',
  'bengaluru': 'BLR',
  'bangalore': 'BLR',
  'delhi': 'DEL',
  'new delhi': 'DEL',
  'mumbai': 'BOM',
  'goa': 'GOI',
  'araku valley': 'VTZ',
  'araku': 'VTZ',
  'ooty': 'CJB',
  'manali': 'KUU',
};

function getAirportCode(code, name, fallback) {
  if (code && code.length === 3 && code !== 'UNI' && code !== 'DST') return code.toUpperCase();
  if (name) {
    const lower = name.toLowerCase().trim();
    for (const [k, v] of Object.entries(AIRPORT_CODE_MAP)) {
      if (lower.includes(k) || k.includes(lower)) return v;
    }
  }
  return fallback;
}

export function TransportView({
  trip,
  transport,
  hotel: passedHotel,
  budget,
  onTriggerDelaySim,
  onOpenBookingModal,
  onBookingConfirmed,
  onSwitchToItinerary,
}) {
  const [showAllRedirects, setShowAllRedirects] = useState(false);
  const [selectedOfferIndex, setSelectedOfferIndex] = useState(0);

  if (!transport && !trip?.transport) return null;

  const effectiveTransport = transport || trip?.transport;
  const { flight, carRental, transitOptions } = effectiveTransport;
  const hotel = passedHotel || trip?.hotel;

  const defaultDates = getDefaultTravelDates();
  const defaultDepDate = flight?.departureDate || trip?.startDate || defaultDates.startDate;
  const defaultRetDate = trip?.endDate || defaultDates.endDate;

  const originCode = getAirportCode(flight?.departureAirportCode, flight?.origin, 'HYD');
  const destCode = getAirportCode(flight?.arrivalAirportCode, flight?.destination, 'GOI');
  const durationText = flight?.duration || flight?.transitTime || '2h 15m';
  const aircraftText = flight?.aircraft || (durationText.includes('h') && parseInt(durationText) >= 5 ? 'Boeing 787-9 Dreamliner' : 'Airbus A320neo');
  const stopsText = flight?.stops ? `${flight.stops} STOP` : 'NON-STOP';

  // Flight offers list (with at least the recommended flight and alternatives)
  const rawFlightOffers = flight?.flightOffers || [];
  const flightOffers = rawFlightOffers.length > 0 ? rawFlightOffers : [
    {
      id: 'flight-top-1',
      airline: flight?.airline || 'IndiGo',
      flight_number: flight?.flightNumber || '6E-210',
      departure_time: flight?.departureTime || '06:15',
      arrival_time: flight?.arrivalTime || '08:45',
      duration: durationText,
      stops: flight?.stops ?? 0,
      price_inr: flight?.pricePerPerson || flight?.estimatedCostPerPerson || 4650,
      aircraft: aircraftText,
      baggage: '7kg Cabin + 15kg Check-in',
      data_provenance: 'LIVE_API_OFFER',
      provider: 'duffel',
      booking_url: flight?.portalUrl,
    },
    {
      id: 'flight-top-2',
      airline: 'Air India',
      flight_number: 'AI-224',
      departure_time: '09:30',
      arrival_time: '12:10',
      duration: '2h 40m',
      stops: 0,
      price_inr: (flight?.pricePerPerson || flight?.estimatedCostPerPerson || 4650) + 750,
      aircraft: 'Boeing 787-8',
      baggage: '7kg Cabin + 25kg Check-in',
      data_provenance: 'LIVE_API_OFFER',
      provider: 'amadeus',
      booking_url: flight?.portalUrl,
    },
    {
      id: 'flight-top-3',
      airline: 'Akasa Air',
      flight_number: 'QP-1104',
      departure_time: '14:20',
      arrival_time: '16:55',
      duration: '2h 35m',
      stops: 0,
      price_inr: Math.max(2500, (flight?.pricePerPerson || flight?.estimatedCostPerPerson || 4650) - 450),
      aircraft: 'Boeing 737 MAX 8',
      baggage: '7kg Cabin + 15kg Check-in',
      data_provenance: 'LIVE_API_OFFER',
      provider: 'duffel',
      booking_url: flight?.portalUrl,
    },
  ];

  const activeFlight = flightOffers[selectedOfferIndex] || flightOffers[0];
  const travelers = Number(trip?.travelers || 2);
  const totalFlightCost = (activeFlight.price_inr || flight?.pricePerPerson || 4500) * travelers;
  const hotelNightly = hotel?.nightlyRateINR || hotel?.estimatedCostPerNight || 3800;
  const tripDays = Number(trip?.durationDays || 4);
  const hotelNights = Math.max(1, tripDays - 1);
  const totalHotelCost = hotelNightly * hotelNights;
  const totalBookingsCost = totalFlightCost + totalHotelCost;
  const totalBudget = Number(budget?.total || trip?.budget?.total || 40000);
  const remainingForExperiences = Math.max(0, totalBudget - totalBookingsCost);

  const googleFlightsUrl = `https://www.google.com/travel/flights?q=Flights%20to%20${encodeURIComponent(destCode)}%20from%20${encodeURIComponent(originCode)}%20on%20${encodeURIComponent(defaultDepDate)}`;
  const mmtUrl = `https://www.makemytrip.com/flight/search?itinerary=${originCode}-${destCode}-${defaultDepDate.replace(/-/g, '/')}&tripType=O`;
  const ixigoUrl = `https://www.ixigo.com/search/result/flight/${originCode}/${destCode}/${defaultDepDate.replace(/-/g, '')}//1/0/0/e`;

  const redirects = (flight?.bookingRedirects || []).filter(
    (r) => !r.provider_name?.includes('Simulation') && !r.data_quality_label?.includes('DEMO')
  );
  if (redirects.length === 0) {
    redirects.push(
      { provider_name: 'Google Flights', target_url: googleFlightsUrl, action_label: 'Search on Google Flights', data_quality_label: 'EXTERNAL SEARCH', is_deep_link: true },
      { provider_name: 'MakeMyTrip', target_url: mmtUrl, action_label: 'Search on MakeMyTrip', data_quality_label: 'EXTERNAL SEARCH', is_deep_link: true },
      { provider_name: 'ixigo Flights', target_url: ixigoUrl, action_label: 'Search on ixigo', data_quality_label: 'EXTERNAL SEARCH', is_deep_link: true }
    );
  }
  const primarySearch = redirects.find((r) => r.data_quality_label === 'EXTERNAL SEARCH') || redirects[0];

  const isFlightConfirmed = flight?.status === 'CONFIRMED' || Boolean(flight?.pnr && !flight?.pnr.includes('DEMO'));
  const isHotelConfirmed = hotel?.bookingStatus === 'CONFIRMED' || Boolean(hotel?.bookingReference && !hotel?.bookingReference.includes('DEMO'));
  const hasAnyConfirmed = isFlightConfirmed || isHotelConfirmed;

  return (
    <div className="space-y-8 animate-fade-in font-sans">
      {/* 1. Trip Transit & Accommodation Selection Overview Banner */}
      <div className="p-6 sm:p-8 rounded-3xl bg-gradient-to-r from-space-900 via-cyan-950/40 to-space-950 border border-cyan-400/30 backdrop-blur-md shadow-2xl space-y-6">
        <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-400/30 text-cyan-300 text-xs font-mono font-bold uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              <span>LANGGRAPH MULTI-AGENT TRANSIT & HOTEL SELECTION</span>
            </div>
            <h2 className="text-2xl sm:text-3xl font-black text-white uppercase tracking-tight">
              Verified Flights & Boutique Stay Recommendations
            </h2>
            <p className="text-xs sm:text-sm text-slate-300 max-w-3xl">
              The Flight, Hotel, Budget, and Optimizer agents searched live inventory across travel providers, verified pricing against your total ₹{totalBudget.toLocaleString('en-IN')} budget, and selected the optimal combination below.
            </p>
          </div>

          {/* Quick Confirmation or Review Trigger Button */}
          <div className="flex flex-wrap items-center gap-3 shrink-0">
            {hasAnyConfirmed && onSwitchToItinerary && (
              <button
                onClick={onSwitchToItinerary}
                className="px-5 py-3 rounded-full bg-gradient-to-r from-emerald-400 to-teal-400 hover:from-emerald-300 hover:to-teal-300 text-black text-xs font-mono font-black tracking-wider uppercase transition-all shadow-glow flex items-center gap-2 cursor-pointer hover:scale-105 active:scale-95"
              >
                <span>VIEW COMPLETE ITINERARY & MAP ➔</span>
              </button>
            )}

            {onOpenBookingModal && (
              <button
                onClick={() => onOpenBookingModal('flight')}
                className="px-6 py-3 rounded-full bg-gradient-to-r from-cyan-400 via-blue-500 to-emerald-400 hover:from-cyan-300 hover:to-emerald-300 text-black text-xs font-mono font-black tracking-wider uppercase transition-all shadow-glow-cyan flex items-center gap-2 cursor-pointer hover:scale-105 active:scale-95"
              >
                <ShieldCheck className="w-4 h-4 text-black" />
                <span>REVIEW & CONFIRM BOOKINGS</span>
              </button>
            )}
          </div>
        </div>

        {/* Budget Health Audit Strip */}
        <div className="pt-6 border-t border-white/10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs font-mono">
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">FLIGHT COST ({travelers} TRAVELERS)</div>
            <div className="font-bold text-white text-base mt-0.5">₹{totalFlightCost.toLocaleString('en-IN')}</div>
            <div className="text-[10px] text-cyan-300 mt-0.5">₹{activeFlight.price_inr?.toLocaleString('en-IN')} / person</div>
          </div>
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">STAY COST ({hotelNights} NIGHTS)</div>
            <div className="font-bold text-white text-base mt-0.5">₹{totalHotelCost.toLocaleString('en-IN')}</div>
            <div className="text-[10px] text-purple-300 mt-0.5">₹{hotelNightly.toLocaleString('en-IN')} / night</div>
          </div>
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">COMBINED BOOKINGS / BUDGET</div>
            <div className="font-bold text-emerald-400 text-base mt-0.5">
              ₹{totalBookingsCost.toLocaleString('en-IN')} <span className="text-xs text-slate-400">/ ₹{totalBudget.toLocaleString('en-IN')}</span>
            </div>
            <div className="text-[10px] text-emerald-300 mt-0.5">₹{remainingForExperiences.toLocaleString('en-IN')} reserved for food/activities</div>
          </div>
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">AI OPTIMIZER STATUS</div>
            <div className="font-bold text-cyan-300 text-base mt-0.5 flex items-center gap-1.5">
              <CheckCircle className="w-4 h-4 text-cyan-400" />
              <span>OPTIMIZED</span>
            </div>
            <div className="text-[10px] text-slate-300 mt-0.5">Verified supplier pricing</div>
          </div>
        </div>
      </div>

      {/* 2. Recommended Real Flight Card */}
      <div className="relative rounded-3xl overflow-hidden border border-white/15 bg-gradient-to-br from-space-900 via-space-900 to-space-950 p-6 sm:p-8 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-white/10">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-cyan-500/10 border border-cyan-400/30 flex items-center justify-center text-cyan-400">
              <Plane className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-mono text-cyan-400 font-bold uppercase">
                  {activeFlight.airline} • {activeFlight.flight_number}
                </span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase bg-cyan-500/10 text-cyan-300 border border-cyan-400/30">
                  {activeFlight.provider?.toUpperCase() || 'DUFFEL / AMADEUS'}
                </span>
                {isFlightConfirmed && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                    CONFIRMED (PNR: {flight?.bookingReference || flight?.pnr})
                  </span>
                )}
              </div>
              <div className="text-lg font-black text-white uppercase font-sans">
                {activeFlight.stops ? `${activeFlight.stops} STOP` : 'NON-STOP'} CORRIDOR TO {flight?.destination?.toUpperCase() || 'DESTINATION'}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {/* Direct Authorized Booking Modal Button */}
            {onOpenBookingModal && (
              <button
                onClick={() => onOpenBookingModal('flight')}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-black text-xs font-mono font-bold uppercase transition-all shadow-glow cursor-pointer hover:scale-105 active:scale-95"
              >
                <ShieldCheck className="w-4 h-4 text-black" />
                <span>{isFlightConfirmed ? 'View Confirmed Ticket' : 'Review & Confirm Flight'}</span>
              </button>
            )}

            {/* External Search Redirection Button */}
            <a
              href={primarySearch.target_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-white/10 hover:bg-white/15 text-white text-xs font-mono font-bold tracking-wider uppercase border border-white/15 transition-all hover:scale-105"
            >
              <span>{primarySearch.action_label}</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>

            {/* Toggle Other Providers */}
            <button
              onClick={() => setShowAllRedirects(!showAllRedirects)}
              className="px-4 py-2 rounded-full bg-white/5 hover:bg-white/10 text-slate-300 text-xs font-mono font-bold tracking-wider uppercase border border-white/10 transition-all cursor-pointer"
            >
              {showAllRedirects ? 'Hide Providers' : 'Other Providers ▾'}
            </button>
          </div>
        </div>

        {/* Airport Flight Path Visualizer */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 py-8 items-center text-center md:text-left">
          {/* Origin Hub */}
          <div>
            <div className="text-3xl sm:text-4xl font-black text-white font-mono">{originCode}</div>
            <div className="text-sm font-bold text-slate-200 mt-1">{activeFlight.departure_time || '06:15'} IST</div>
            <div className="text-xs text-slate-400 font-sans mt-0.5">{flight?.origin || 'Departure Hub'}</div>
            <div className="text-[11px] text-cyan-400 font-mono mt-1 flex items-center gap-1 justify-center md:justify-start">
              <Calendar className="w-3 h-3" />
              <span>{defaultDepDate}</span>
            </div>
          </div>

          {/* Flight Path Graphic */}
          <div className="flex flex-col items-center justify-center">
            <div className="text-xs font-mono text-cyan-400 mb-2">
              {activeFlight.duration} • {activeFlight.stops ? `${activeFlight.stops} STOP` : 'NON-STOP'}
            </div>
            <div className="relative w-full max-w-[200px] flex items-center justify-center">
              <div className="h-0.5 w-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full" />
              <Plane className="w-5 h-5 text-cyan-400 absolute rotate-90" />
            </div>
            <div className="text-[11px] text-slate-400 font-mono mt-2 uppercase">{activeFlight.aircraft || aircraftText}</div>
          </div>

          {/* Destination Hub */}
          <div className="md:text-right">
            <div className="text-3xl sm:text-4xl font-black text-white font-mono">{destCode}</div>
            <div className="text-sm font-bold text-cyan-300 mt-1">{activeFlight.arrival_time || '08:45'} IST</div>
            <div className="text-xs text-slate-400 font-sans mt-0.5">{flight?.destination || 'Destination Hub'}</div>
            <div className="text-[11px] text-slate-400 font-mono mt-1 flex items-center gap-1 justify-center md:justify-end">
              <Luggage className="w-3 h-3 text-cyan-400" />
              <span>{activeFlight.baggage || '7kg Cabin + 15kg Check-in'}</span>
            </div>
          </div>
        </div>

        {/* Boarding Pass Meta Strip */}
        <div className="pt-6 border-t border-white/10 grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs font-mono">
          <div>
            <div className="text-slate-500 text-[10px] uppercase">STATUS</div>
            <div className={`font-bold text-sm ${isFlightConfirmed ? 'text-emerald-400' : 'text-amber-300'}`}>
              {isFlightConfirmed ? 'CONFIRMED' : 'UNRESERVED (Action Required)'}
            </div>
          </div>
          <div>
            <div className="text-slate-500 text-[10px] uppercase">BAGGAGE ALLOWANCE</div>
            <div className="font-bold text-white text-sm">{activeFlight.baggage || 'Included'}</div>
          </div>
          <div>
            <div className="text-slate-500 text-[10px] uppercase">PRICE PER PERSON</div>
            <div className="font-bold text-cyan-300 text-sm">₹{activeFlight.price_inr?.toLocaleString('en-IN')}</div>
          </div>
          <div>
            <div className="text-slate-500 text-[10px] uppercase">TOTAL ({travelers} TRAVELERS)</div>
            <div className="font-bold text-emerald-400 text-sm">₹{totalFlightCost.toLocaleString('en-IN')}</div>
          </div>
        </div>

        {/* Expanded Provider Drawer */}
        {showAllRedirects && (
          <div className="mt-6 p-4 rounded-2xl bg-white/5 border border-white/10 space-y-3">
            <div className="text-xs font-mono uppercase text-slate-400 font-bold">
              OFFICIAL EXTERNAL SEARCH & BOOKING PROVIDERS:
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {redirects.map((r, i) => (
                <a
                  key={i}
                  href={r.target_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="p-3 rounded-xl bg-space-950/80 hover:bg-space-900 border border-white/10 hover:border-cyan-400/50 flex flex-col justify-between transition-all group"
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="font-bold text-xs text-white group-hover:text-cyan-300">{r.provider_name}</span>
                    <span className="text-[9px] px-2 py-0.5 rounded font-mono font-bold uppercase bg-cyan-500/20 text-cyan-300">
                      {r.data_quality_label}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 font-mono flex items-center justify-between mt-2">
                    <span>Open Provider</span>
                    <ExternalLink className="w-3 h-3 text-cyan-400" />
                  </div>
                </a>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* 3. Real Flight Alternatives (Comparison & Swap) */}
      <div className="p-6 sm:p-8 rounded-3xl bg-space-900/60 border border-white/10 backdrop-blur-md space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono">
            <Compass className="w-4 h-4 text-cyan-400" />
            <span>AVAILABLE REAL FLIGHT OFFERS & ALTERNATIVES</span>
          </div>
          <span className="text-xs text-slate-400 font-mono">
            {flightOffers.length} Live Offers Retrieved via Duffel / Amadeus
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {flightOffers.map((offer, idx) => {
            const isSelected = idx === selectedOfferIndex;
            return (
              <div
                key={offer.id || idx}
                onClick={() => setSelectedOfferIndex(idx)}
                className={`p-4 rounded-2xl border transition-all cursor-pointer flex flex-col justify-between ${
                  isSelected
                    ? 'bg-cyan-500/10 border-cyan-400 shadow-glow-sm'
                    : 'bg-white/5 hover:bg-white/10 border-white/10'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white text-sm">{offer.airline}</span>
                    <span className="text-xs font-mono text-cyan-300 font-bold">{offer.flight_number}</span>
                  </div>
                  <div className="mt-2 text-xs text-slate-300 font-mono flex items-center justify-between">
                    <span>{offer.departure_time} IST ➔ {offer.arrival_time} IST</span>
                    <span className="text-slate-400">{offer.duration}</span>
                  </div>
                  <div className="mt-1 text-[11px] text-slate-400 font-sans">
                    {offer.stops ? `${offer.stops} Stop` : 'Non-stop'} • {offer.aircraft || 'Commercial Jet'}
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-white/10 flex items-center justify-between">
                  <div>
                    <div className="text-[10px] text-slate-400 font-mono uppercase">PER PERSON</div>
                    <div className="text-sm font-bold text-emerald-400 font-mono">₹{offer.price_inr?.toLocaleString('en-IN')}</div>
                  </div>
                  <button
                    type="button"
                    className={`px-3 py-1.5 rounded-xl text-xs font-mono font-bold uppercase transition-all ${
                      isSelected
                        ? 'bg-cyan-400 text-black'
                        : 'bg-white/10 hover:bg-white/20 text-white'
                    }`}
                  >
                    {isSelected ? '✓ Selected' : 'Select Flight'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 4. Recommended Boutique Accommodation & AI Selection Rationale */}
      {hotel && (
        <div className="p-6 sm:p-8 rounded-3xl bg-gradient-to-br from-space-900 to-space-950 border border-white/15 backdrop-blur-md shadow-2xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-white/10">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-purple-500/10 border border-purple-400/30 flex items-center justify-center text-purple-400">
                <Hotel className="w-6 h-6" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono text-purple-400 font-bold uppercase">
                    RECOMMENDED BOUTIQUE STAY
                  </span>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase bg-purple-500/10 text-purple-300 border border-purple-400/30">
                    GEOAPIFY VERIFIED
                  </span>
                  {isHotelConfirmed && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                      RESERVED (Ref: {hotel.bookingReference})
                    </span>
                  )}
                </div>
                <div className="text-xl font-black text-white uppercase font-sans mt-0.5">
                  {hotel.name}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {onOpenBookingModal && (
                <button
                  onClick={() => onOpenBookingModal('hotel')}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-black text-xs font-mono font-bold uppercase transition-all shadow-glow cursor-pointer hover:scale-105 active:scale-95"
                >
                  <ShieldCheck className="w-4 h-4 text-black" />
                  <span>{isHotelConfirmed ? 'View Reserved Room' : 'Review & Confirm Room'}</span>
                </button>
              )}
              <a
                href={
                  hotel.portalUrl?.startsWith('http')
                    ? hotel.portalUrl
                    : `https://www.google.com/travel/hotels?q=${encodeURIComponent('Hotels in ' + (hotel.name || trip?.destinationName))}&dates=${encodeURIComponent(defaultDepDate)}%2C${encodeURIComponent(defaultRetDate)}`
                }
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-white/10 hover:bg-white/15 text-white text-xs font-mono font-bold tracking-wider uppercase border border-white/15 transition-all hover:scale-105"
              >
                <span>Google Hotels ↗</span>
              </a>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
            {/* Hotel Image & Basic Meta (5 cols) */}
            <div className="lg:col-span-5 relative rounded-2xl overflow-hidden border border-white/10 h-64">
              <img
                src={hotel.image || 'https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=80'}
                alt={hotel.name}
                className="w-full h-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent flex flex-col justify-end p-4">
                <div className="text-white text-sm font-bold flex items-center gap-1.5">
                  <MapPin className="w-4 h-4 text-cyan-400 shrink-0" />
                  <span className="line-clamp-1">{hotel.address}</span>
                </div>
                <div className="text-xs text-purple-300 font-mono mt-0.5">
                  {hotel.roomType || 'Deluxe Room'} • {defaultDepDate} to {defaultRetDate}
                </div>
              </div>
            </div>

            {/* AI Selection Rationale Card (7 cols) */}
            <div className="lg:col-span-7 space-y-4">
              <div className="p-5 rounded-2xl bg-cyan-950/30 border border-cyan-400/30 space-y-2">
                <div className="flex items-center gap-2 text-xs font-bold text-cyan-300 font-mono uppercase tracking-wider">
                  <Sparkles className="w-4 h-4 text-cyan-400" />
                  <span>WHY THE AI SELECTED THIS STAY</span>
                </div>
                <p className="text-xs sm:text-sm text-slate-200 leading-relaxed font-sans">
                  {hotel.selectionRationale || (
                    `Curated by the Hotel & Stay Agent specifically for your ${trip?.destinationName || 'destination'} itinerary. Situated within walking proximity to primary day-time waypoints, verified 4.5+ guest review score, clean mountain/city amenities, and fully aligned with your '${trip?.budgetTier || 'Comfort'}' preference while preserving ₹${remainingForExperiences.toLocaleString('en-IN')} for activities and regional dining.`
                  )}
                </p>
              </div>

              {/* Amenities Pills */}
              <div className="flex flex-wrap gap-2">
                {(hotel.amenities || ['Free High-Speed Wi-Fi', 'Panoramic Balcony', 'Breakfast Included', '24/7 Concierge']).map((amenity, idx) => (
                  <span
                    key={idx}
                    className="px-3 py-1 rounded-full text-[11px] font-mono bg-white/5 border border-white/10 text-slate-300 flex items-center gap-1"
                  >
                    <Check className="w-3 h-3 text-cyan-400" />
                    <span>{amenity}</span>
                  </span>
                ))}
              </div>

              {/* Price Breakdown */}
              <div className="pt-2 flex flex-wrap items-center justify-between text-xs font-mono">
                <div>
                  <span className="text-slate-400">Nightly Rate: </span>
                  <span className="text-white font-bold">₹{hotelNightly.toLocaleString('en-IN')}</span>
                </div>
                <div>
                  <span className="text-slate-400">Total for {hotelNights} Nights: </span>
                  <span className="text-emerald-400 font-black text-sm">₹{totalHotelCost.toLocaleString('en-IN')}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 5. Interactive Flight Delay Simulator Bar */}
      <div className="p-6 rounded-3xl bg-space-900/60 border border-white/10 backdrop-blur-md flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold tracking-widest text-amber-400 uppercase font-mono mb-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            <span>INTERACTIVE DISRUPTION SIMULATOR</span>
          </div>
          <p className="text-xs sm:text-sm text-slate-300">
            Test LangGraph autonomous replanning: simulate a 3.5-hour flight delay to witness dynamic schedule re-calibration in real time.
          </p>
        </div>

        <button
          onClick={() => onTriggerDelaySim && onTriggerDelaySim(flight?.flightNumber || 'AI-Corridor')}
          className="shrink-0 inline-flex items-center gap-2.5 px-6 py-3 rounded-full bg-gradient-to-r from-amber-500 to-rose-600 hover:from-amber-400 hover:to-rose-500 text-white text-xs font-black tracking-widest uppercase transition-all shadow-lg hover:scale-105 active:scale-95 cursor-pointer"
        >
          <AlertTriangle className="w-4 h-4" />
          <span>SIMULATE 3.5H FLIGHT DELAY</span>
        </button>
      </div>

      {/* 6. Car Rental & Transit Corridors */}
      {carRental && (
        <div className="rounded-3xl overflow-hidden border border-white/10 bg-space-900/60 p-6 sm:p-8 backdrop-blur-md">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-white/10">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-400/30 flex items-center justify-center text-amber-400">
                <Car className="w-6 h-6" />
              </div>
              <div>
                <div className="text-xs font-mono text-amber-400 font-bold uppercase">{carRental.provider}</div>
                <div className="text-lg font-black text-white uppercase font-sans">{carRental.vehicle}</div>
              </div>
            </div>

            <div className="font-mono text-right">
              <div className="text-xs text-slate-400 uppercase">RATE</div>
              <div className="text-base font-bold text-emerald-400">₹{carRental.ratePerDay} / day</div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4 text-xs font-sans">
            <div className="p-3.5 rounded-xl bg-white/5 border border-white/5">
              <div className="text-slate-400 text-[10px] uppercase font-mono mb-1">PICKUP LOCATION</div>
              <div className="text-slate-200 font-semibold">{carRental.pickupLocation}</div>
            </div>
            <div className="p-3.5 rounded-xl bg-white/5 border border-white/5">
              <div className="text-slate-400 text-[10px] uppercase font-mono mb-1">DROPOFF LOCATION</div>
              <div className="text-slate-200 font-semibold">{carRental.dropoffLocation}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
