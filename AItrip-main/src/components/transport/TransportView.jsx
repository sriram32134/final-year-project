import React, { useState } from 'react';
import {
  Plane,
  Car,
  AlertTriangle,
  CheckCircle,
  MapPin,
  Sparkles,
  ExternalLink,
  ShieldCheck,
  Compass,
  Hotel,
  Luggage,
  Calendar,
  Check,
  Info,
} from 'lucide-react';
import { getDefaultTravelDates } from '../../utils/dateUtils.js';

const AIRPORT_CODE_MAP = {
  'united states': 'JFK', 'usa': 'JFK', 'new york': 'JFK', 'san francisco': 'SFO',
  'los angeles': 'LAX', 'united kingdom': 'LHR', 'uk': 'LHR', 'london': 'LHR',
  'france': 'CDG', 'paris': 'CDG', 'japan': 'HND', 'tokyo': 'HND', 'kyoto': 'KIX',
  'italy': 'FCO', 'rome': 'FCO', 'germany': 'FRA', 'spain': 'BCN', 'barcelona': 'BCN',
  'uae': 'DXB', 'dubai': 'DXB', 'singapore': 'SIN', 'thailand': 'BKK', 'bangkok': 'BKK',
  'indonesia': 'DPS', 'bali': 'DPS', 'switzerland': 'ZRH', 'zurich': 'ZRH',
  'australia': 'SYD', 'sydney': 'SYD', 'hyderabad': 'HYD', 'bengaluru': 'BLR',
  'bangalore': 'BLR', 'delhi': 'DEL', 'new delhi': 'DEL', 'mumbai': 'BOM',
  'goa': 'GOI', 'araku valley': 'VTZ', 'araku': 'VTZ', 'ooty': 'CJB', 'manali': 'KUU',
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
  onSwitchToItinerary,
}) {
  const [showAllRedirects, setShowAllRedirects] = useState(false);
  const [selectedOfferIndex, setSelectedOfferIndex] = useState(0);

  if (!transport && !trip?.transport) return null;

  const effectiveTransport = transport || trip?.transport;
  const { flight, carRental, alternativeTransport } = effectiveTransport;
  const hotel = passedHotel || trip?.hotel;

  const defaultDates = getDefaultTravelDates();
  const defaultDepDate = flight?.departureDate || trip?.startDate || defaultDates.startDate;
  const defaultRetDate = trip?.endDate || defaultDates.endDate;

  const originCode = getAirportCode(flight?.departureAirportCode, flight?.origin, 'HYD');
  const destCode = getAirportCode(flight?.arrivalAirportCode, flight?.destination, 'DEL');
  const durationText = flight?.duration || flight?.transitTime || '2h–3h (Estimated)';
  const aircraftText = flight?.aircraft || 'Verify Carrier Aircraft';

  // Use ONLY offers returned by backend UnifiedTravelService — never fabricate synthetic airlines on the client!
  const flightOffers = flight?.flightOffers && flight.flightOffers.length > 0
    ? flight.flightOffers
    : [
        {
          id: 'corridor-summary',
          airline: flight?.airline || `Air Corridor (${originCode} → ${destCode})`,
          flight_number: flight?.flightNumber || 'ESTIMATED-CORRIDOR',
          departure_time: flight?.departureTime || 'Check Live Schedule',
          arrival_time: flight?.arrivalTime || 'Check Live Schedule',
          duration: durationText,
          stops: flight?.stops ?? 0,
          price_inr: flight?.pricePerPerson || flight?.estimatedCostPerPerson || 4500,
          aircraft: aircraftText,
          baggage: 'Verify on Airline / Google Flights',
          data_provenance: flight?.dataQuality || 'ESTIMATED_CORRIDOR',
          is_live_api: Boolean(flight?.isLiveApi),
          provider: flight?.provider || 'corridor_estimator',
          booking_url: flight?.portalUrl,
          unavailable_reason: flight?.unavailableReason,
        },
      ];

  const activeFlight = flightOffers[selectedOfferIndex] || flightOffers[0];
  const isLiveOffer = Boolean(activeFlight.is_live_api || ['API_SH_LIVE', 'LIVE_API'].includes(activeFlight.data_provenance));

  const travelers = Number(trip?.travelers || 2);
  const totalFlightCost = isLiveOffer
    ? (
        activeFlight.price_is_total_all_passengers && activeFlight.total_price_inr
          ? Number(activeFlight.total_price_inr)
          : Number(activeFlight.price_inr || flight?.pricePerPerson || 0) * travelers
      )
    : Number(flight?.totalFlightPriceINR ?? 0);
  const hotelTotal = hotel?.totalPriceINR ? Number(hotel.totalPriceINR) : 0;
  const tripDays = Number(trip?.durationDays || 4);
  const hotelNights = Math.max(1, Number(hotel?.nights || tripDays - 1));
  const totalHotelCost = hotel?.isLiveRate ? hotelTotal : 0;
  const totalBookingsCost = totalFlightCost + totalHotelCost;
  const totalBudget = Number(budget?.total || trip?.budget?.total || 40000);
  const remainingForExperiences = totalBudget - totalBookingsCost;

  const googleFlightsUrl = `https://www.google.com/travel/flights?q=Flights%20to%20${encodeURIComponent(destCode)}%20from%20${encodeURIComponent(originCode)}%20on%20${encodeURIComponent(defaultDepDate)}`;
  const mmtUrl = `https://www.makemytrip.com/flight/search?itinerary=${originCode}-${destCode}-${defaultDepDate.replace(/-/g, '/')}&tripType=O`;
  const ixigoUrl = `https://www.ixigo.com/search/result/flight/${originCode}/${destCode}/${defaultDepDate.replace(/-/g, '')}//1/0/0/e`;

  const redirects = (flight?.bookingRedirects || []).filter(
    (r) => !r.provider_name?.includes('Simulation') && !r.data_quality_label?.includes('DEMO')
  );
  if (redirects.length === 0) {
    redirects.push(
      { provider_name: 'Google Flights', target_url: googleFlightsUrl, action_label: 'Search on Google Flights', data_quality_label: 'EXTERNAL SEARCH' },
      { provider_name: 'MakeMyTrip', target_url: mmtUrl, action_label: 'Search on MakeMyTrip', data_quality_label: 'EXTERNAL SEARCH' },
      { provider_name: 'ixigo Flights', target_url: ixigoUrl, action_label: 'Search on ixigo', data_quality_label: 'EXTERNAL SEARCH' }
    );
  }
  const primarySearch = redirects[0];

  const flightState = flight?.status || 'EXTERNAL_CHECKOUT';
  const isFlightConfirmed = flightState === 'CONFIRMED' || flightState === 'SANDBOX_CONFIRMED';
  const hotelRef = hotel?.bookingReference;
  const isHotelConfirmed = hotel?.bookingStatus === 'CONFIRMED' || hotel?.bookingStatus === 'SANDBOX_CONFIRMED';

  return (
    <div className="space-y-8 animate-fade-in font-sans">
      {/* Honest API Availability Notice when live airline keys are not active */}
      {!isLiveOffer && (
        <div className="p-4 sm:p-5 rounded-2xl bg-amber-950/40 border border-amber-500/40 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs">
          <div className="flex items-start gap-3">
            <Info className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-mono font-bold text-amber-300 uppercase">
                LIVE FLIGHT FARES UNAVAILABLE — EXTERNAL PORTAL SEARCH ACTIVE
              </div>
              <p className="text-slate-300 mt-1">
                {activeFlight.unavailable_reason ||
                  'No live airline fare was returned for these dates/airports. AITrip refuses to invent flight fares — use verified HTTPS deep links to Google Flights, MakeMyTrip, and ixigo.'}
              </p>
            </div>
          </div>
          <a
            href={primarySearch.target_url}
            target="_blank"
            rel="noopener noreferrer"
            className="shrink-0 px-4 py-2 rounded-full bg-amber-400 hover:bg-amber-300 text-black font-mono font-black uppercase flex items-center gap-1.5"
          >
            <span>Live Fares on {primarySearch.provider_name}</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
        </div>
      )}

      {/* 1. Overview & Combined Budget Bar */}
      <div className="p-6 sm:p-8 rounded-3xl bg-gradient-to-r from-space-900 via-cyan-950/40 to-space-950 border border-cyan-400/30 backdrop-blur-md shadow-2xl space-y-6">
        <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-400/30 text-cyan-300 text-xs font-mono font-bold uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              <span>MULTI-AGENT TRANSIT & ACCOMMODATION SELECTION</span>
            </div>
            <h2 className="text-2xl sm:text-3xl font-black text-white uppercase tracking-tight">
              Flights, Alternatives & Curated Stay
            </h2>
            <p className="text-xs sm:text-sm text-slate-300 max-w-3xl">
              Review flight and stay options below against your total ₹{totalBudget.toLocaleString('en-IN')} trip budget before approving reservation or external checkout.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            {onSwitchToItinerary && (
              <button
                onClick={onSwitchToItinerary}
                className="px-5 py-3 rounded-full bg-white/10 hover:bg-white/20 border border-white/20 text-white text-xs font-mono font-black tracking-wider uppercase transition-all cursor-pointer"
              >
                VIEW COMPLETE ITINERARY & MAP ➔
              </button>
            )}
            {onOpenBookingModal && (
              <button
                onClick={() => onOpenBookingModal('flight')}
                className="px-6 py-3 rounded-full bg-gradient-to-r from-cyan-400 via-blue-500 to-emerald-400 hover:from-cyan-300 hover:to-emerald-300 text-black text-xs font-mono font-black tracking-wider uppercase transition-all shadow-glow-cyan flex items-center gap-2 cursor-pointer"
              >
                <ShieldCheck className="w-4 h-4 text-black" />
                <span>REVIEW & CONFIRM BOOKINGS</span>
              </button>
            )}
          </div>
        </div>

        <div className="pt-6 border-t border-white/10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs font-mono">
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">FLIGHT TOTAL ({travelers} TRAVELERS)</div>
            <div className="font-bold text-white text-base mt-0.5">
              {totalFlightCost > 0 ? `₹${totalFlightCost.toLocaleString('en-IN')}` : 'Unavailable'}
            </div>
            <div className="text-[10px] text-cyan-300 mt-0.5">
              {isLiveOffer ? `Live Fare (${activeFlight.provider || 'API.SH'})` : 'Verify Live Airline Search'}
            </div>
          </div>
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">STAY TOTAL ({hotelNights} NIGHTS)</div>
            <div className="font-bold text-white text-base mt-0.5">
              {totalHotelCost > 0 ? `₹${totalHotelCost.toLocaleString('en-IN')}` : 'Unavailable'}
            </div>
            <div className="text-[10px] text-purple-300 mt-0.5">
              {hotel?.isLiveRate
                ? (hotel?.taxesKnown ? `Incl. ₹${Number(hotel.taxesINR || 0).toLocaleString('en-IN')} taxes/fees` : 'Excludes unverified taxes')
                : 'Geoapify GIS Discovery Only'}
            </div>
          </div>
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">COMBINED / USER BUDGET</div>
            <div className={`font-bold text-base mt-0.5 ${remainingForExperiences >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              ₹{totalBookingsCost.toLocaleString('en-IN')} / ₹{totalBudget.toLocaleString('en-IN')}
            </div>
            <div className="text-[10px] text-slate-300 mt-0.5">
              {remainingForExperiences >= 0
                ? `₹${remainingForExperiences.toLocaleString('en-IN')} headroom remaining`
                : `Deficit of ₹${Math.abs(remainingForExperiences).toLocaleString('en-IN')} flagged`}
            </div>
          </div>
          <div className="p-3.5 rounded-2xl bg-white/5 border border-white/5">
            <div className="text-slate-400 text-[10px] uppercase">RESERVATION STATE</div>
            <div className="font-bold text-cyan-300 text-sm mt-1">{flightState}</div>
            <div className="text-[10px] text-slate-400 mt-0.5">External handoff • Zero fake PNR</div>
          </div>
        </div>
      </div>

      {/* 2. Flight / Air Corridor Card */}
      <div className="relative rounded-3xl overflow-hidden border border-white/15 bg-gradient-to-br from-space-900 to-space-950 p-6 sm:p-8 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-white/10">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-cyan-500/10 border border-cyan-400/30 flex items-center justify-center text-cyan-400">
              <Plane className="w-6 h-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-mono text-cyan-400 font-bold uppercase">
                  {activeFlight.airline} • {activeFlight.flight_number}
                </span>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase border ${
                  isLiveOffer ? 'bg-emerald-500/20 text-emerald-300 border-emerald-400/30' : 'bg-amber-500/15 text-amber-300 border-amber-400/30'
                }`}>
                  {activeFlight.data_provenance || (isLiveOffer ? 'LIVE_API' : 'ESTIMATED_CORRIDOR')}
                </span>
                {isFlightConfirmed && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                    {flightState} (REF: {flight?.bookingReference})
                  </span>
                )}
              </div>
              <div className="text-lg font-black text-white uppercase font-sans mt-0.5">
                {originCode} ➔ {destCode} AIR CORRIDOR
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {onOpenBookingModal && (
              <button
                onClick={() => onOpenBookingModal('flight')}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-black text-xs font-mono font-bold uppercase cursor-pointer"
              >
                <ShieldCheck className="w-4 h-4 text-black" />
                <span>{isFlightConfirmed ? 'View Booking Record' : 'Revalidate & Checkout'}</span>
              </button>
            )}
            <a
              href={primarySearch.target_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-white/10 hover:bg-white/15 text-white text-xs font-mono font-bold uppercase border border-white/15"
            >
              <span>{primarySearch.action_label}</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
            <button
              onClick={() => setShowAllRedirects(!showAllRedirects)}
              className="px-4 py-2 rounded-full bg-white/5 hover:bg-white/10 text-slate-300 text-xs font-mono font-bold uppercase border border-white/10 cursor-pointer"
            >
              {showAllRedirects ? 'Hide Portals' : 'All Portals ▾'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 py-8 items-center text-center md:text-left">
          <div>
            <div className="text-3xl sm:text-4xl font-black text-white font-mono">{originCode}</div>
            <div className="text-sm font-bold text-slate-200 mt-1">{activeFlight.departure_time}</div>
            <div className="text-xs text-slate-400 mt-0.5">{flight?.origin}</div>
            <div className="text-[11px] text-cyan-400 font-mono mt-1 flex items-center gap-1 justify-center md:justify-start">
              <Calendar className="w-3 h-3" />
              <span>{defaultDepDate}</span>
            </div>
          </div>

          <div className="flex flex-col items-center justify-center">
            <div className="text-xs font-mono text-cyan-400 mb-2">{activeFlight.duration}</div>
            <div className="relative w-full max-w-[200px] flex items-center justify-center">
              <div className="h-0.5 w-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full" />
              <Plane className="w-5 h-5 text-cyan-400 absolute rotate-90" />
            </div>
            <div className="text-[11px] text-slate-400 font-mono mt-2 uppercase">{activeFlight.aircraft || aircraftText}</div>
          </div>

          <div className="md:text-right">
            <div className="text-3xl sm:text-4xl font-black text-white font-mono">{destCode}</div>
            <div className="text-sm font-bold text-cyan-300 mt-1">{activeFlight.arrival_time}</div>
            <div className="text-xs text-slate-400 mt-0.5">{flight?.destination}</div>
            <div className="text-[11px] text-slate-400 font-mono mt-1 flex items-center gap-1 justify-center md:justify-end">
              <Luggage className="w-3 h-3 text-cyan-400" />
              <span>{activeFlight.baggage || 'Verify Baggage'}</span>
            </div>
          </div>
        </div>

        {showAllRedirects && (
          <div className="mt-4 p-4 rounded-2xl bg-white/5 border border-white/10 grid grid-cols-1 sm:grid-cols-3 gap-3">
            {redirects.map((r, i) => (
              <a
                key={i}
                href={r.target_url}
                target="_blank"
                rel="noopener noreferrer"
                className="p-3 rounded-xl bg-space-950/80 border border-white/10 hover:border-cyan-400/50 flex items-center justify-between text-xs text-white"
              >
                <span className="font-bold">{r.provider_name}</span>
                <ExternalLink className="w-3.5 h-3.5 text-cyan-400" />
              </a>
            ))}
          </div>
        )}
      </div>

      {/* 3. Available Offers Comparison */}
      {flightOffers.length > 1 && (
        <div className="p-6 sm:p-8 rounded-3xl bg-space-900/60 border border-white/10 space-y-4">
          <div className="flex items-center justify-between text-xs font-mono">
            <span className="text-cyan-400 font-bold uppercase flex items-center gap-2">
              <Compass className="w-4 h-4" />
              <span>RETRIEVED OPTIONS ({flightOffers.length})</span>
            </span>
            <span className="text-slate-400">Provenance: {isLiveOffer ? 'API.SH / Live Supplier' : 'External Portal Search'}</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {flightOffers.map((offer, idx) => (
              <div
                key={offer.id || idx}
                onClick={() => setSelectedOfferIndex(idx)}
                className={`p-4 rounded-2xl border cursor-pointer flex items-center justify-between ${
                  idx === selectedOfferIndex ? 'bg-cyan-500/10 border-cyan-400' : 'bg-white/5 border-white/10'
                }`}
              >
                <div>
                  <div className="text-sm font-bold text-white">{offer.airline} • {offer.flight_number}</div>
                  <div className="text-xs font-mono text-slate-400">
                    {offer.departure_time} ➔ {offer.arrival_time} • {offer.duration} • {offer.stops === 0 ? 'Nonstop' : `${offer.stops} stop(s)`}
                  </div>
                </div>
                <div className="text-right font-mono">
                  <div className="text-sm font-black text-emerald-400">
                    {Number(offer.total_price_inr ?? offer.price_inr ?? 0) > 0
                      ? `₹${Number(offer.total_price_inr ?? offer.price_inr).toLocaleString('en-IN')}`
                      : 'Unavailable'}
                  </div>
                  <div className="text-[10px] text-cyan-300">{idx === selectedOfferIndex ? '✓ Selected' : 'Select'}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 4. Alternative Transport Modes (AlternativeTransportAgent) */}
      {alternativeTransport && alternativeTransport.length > 0 && (
        <div className="p-6 sm:p-8 rounded-3xl bg-space-900/60 border border-white/10 space-y-4">
          <div className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono flex items-center gap-2">
            <Compass className="w-4 h-4" />
            <span>ALTERNATIVE TRANSPORT AGENT COMPARISON</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {alternativeTransport.map((alt, idx) => (
              <div key={idx} className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono text-cyan-300 uppercase font-bold">{alt.mode}</span>
                  <span className="text-[9px] px-2 py-0.5 rounded bg-white/10 text-slate-300 font-mono">{alt.provenance}</span>
                </div>
                <div className="text-sm font-bold text-white">{alt.title}</div>
                <div className="text-xs text-slate-400">{alt.note}</div>
                <div className="pt-2 border-t border-white/10 flex justify-between text-xs font-mono">
                  <span className="text-slate-400">{alt.estimatedDuration}</span>
                  <span className={alt.totalForGroupINR != null ? 'text-emerald-400 font-bold' : 'text-amber-300 font-bold'}>
                    {alt.totalForGroupINR != null ? `₹${Number(alt.totalForGroupINR).toLocaleString('en-IN')}` : 'Check Operator Fare'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 5. Recommended Boutique Stay & AI Selection Rationale */}
      {hotel && (
        <div className="p-6 sm:p-8 rounded-3xl bg-gradient-to-br from-space-900 to-space-950 border border-white/15 shadow-2xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-white/10">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-purple-500/10 border border-purple-400/30 flex items-center justify-center text-purple-400">
                <Hotel className="w-6 h-6" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-mono text-purple-400 font-bold uppercase">
                    {hotel.isLiveRate ? 'BOOKING.COM VERIFIED STAY' : 'HOTEL LOCATION DISCOVERY'}
                  </span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase border ${
                    hotel.isLiveRate
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30'
                      : 'bg-amber-500/15 text-amber-300 border-amber-400/30'
                  }`}>
                    {hotel.isLiveRate
                      ? `TOTAL STAY: ₹${Number(hotel.totalPriceINR || 0).toLocaleString('en-IN')}${hotel.taxesKnown ? ' INCL. TAXES' : ''}`
                      : 'RATE UNAVAILABLE (Check Provider)'}
                  </span>
                  {hotel.reviewScore && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-cyan-500/15 text-cyan-300 border border-cyan-400/30">
                      {hotel.reviewScore}/10 Score
                    </span>
                  )}
                  {isHotelConfirmed && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase bg-emerald-500/20 text-emerald-300">
                      REF: {hotelRef}
                    </span>
                  )}
                </div>
                <div className="text-xl font-black text-white uppercase font-sans mt-0.5">{hotel.name}</div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {onOpenBookingModal && (
                <button
                  onClick={() => onOpenBookingModal('hotel')}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 text-black text-xs font-mono font-bold uppercase cursor-pointer"
                >
                  <ShieldCheck className="w-4 h-4 text-black" />
                  <span>Review & Check Stay</span>
                </button>
              )}
              <a
                href={hotel.portalUrl?.startsWith('http') ? hotel.portalUrl : `https://www.google.com/travel/hotels?q=${encodeURIComponent(hotel.name || trip?.destinationName)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-white/10 hover:bg-white/15 text-white text-xs font-mono font-bold uppercase border border-white/15"
              >
                <span>Google Hotels ↗</span>
              </a>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
            <div className="lg:col-span-5 relative rounded-2xl overflow-hidden border border-white/10 h-60 bg-gradient-to-br from-slate-900 via-indigo-950/60 to-purple-950/50">
              {hotel.image ? (
                <img
                  src={hotel.image}
                  alt={hotel.name}
                  className="w-full h-full object-cover"
                />
              ) : (
                <div className="w-full h-full flex flex-col items-center justify-center p-6 text-center">
                  <Hotel className="w-12 h-12 text-purple-300/70 mb-2" />
                  <span className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                    {hotel.provenance === 'API_SH_LIVE' ? 'Booking.com Verified Property' : 'Geoapify GIS Verified Property'}
                  </span>
                </div>
              )}
              <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-transparent to-transparent flex flex-col justify-end p-4">
                <div className="text-white text-sm font-bold flex items-center gap-1.5">
                  <MapPin className="w-4 h-4 text-cyan-400 shrink-0" />
                  <span className="line-clamp-1">{hotel.address}</span>
                </div>
                <div className="text-xs text-purple-300 font-mono mt-0.5">
                  {defaultDepDate} to {defaultRetDate}
                </div>
              </div>
            </div>

            <div className="lg:col-span-7 space-y-4">
              <div className="p-5 rounded-2xl bg-cyan-950/30 border border-cyan-400/30 space-y-2">
                <div className="flex items-center gap-2 text-xs font-bold text-cyan-300 font-mono uppercase tracking-wider">
                  <Sparkles className="w-4 h-4 text-cyan-400" />
                  <span>WHY THE AI SELECTED THIS STAY</span>
                </div>
                <p className="text-xs sm:text-sm text-slate-200 leading-relaxed font-sans">
                  {hotel.selectionRationale || hotel.disclaimer}
                </p>
                {hotel.roomName && (
                  <div className="text-xs font-mono text-purple-200 pt-1">
                    Room: <span className="font-bold">{hotel.roomName}</span>
                    {hotel.taxesINR > 0 && ` • Taxes: ₹${Number(hotel.taxesINR).toLocaleString('en-IN')}`}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                {hotel.mealPlan && (
                  <span className="px-3 py-1 rounded-full text-[11px] font-mono bg-emerald-500/15 border border-emerald-400/30 text-emerald-300 flex items-center gap-1">
                    <Check className="w-3 h-3 text-emerald-400" />
                    <span>{hotel.mealPlan}</span>
                  </span>
                )}
                {hotel.cancellationType && (
                  <span className="px-3 py-1 rounded-full text-[11px] font-mono bg-cyan-500/15 border border-cyan-400/30 text-cyan-300 flex items-center gap-1">
                    <Check className="w-3 h-3 text-cyan-400" />
                    <span>{hotel.cancellationType}</span>
                  </span>
                )}
                {(hotel.amenities || []).map((amenity, idx) => (
                  <span key={idx} className="px-3 py-1 rounded-full text-[11px] font-mono bg-white/5 border border-white/10 text-slate-300 flex items-center gap-1">
                    <Check className="w-3 h-3 text-cyan-400" />
                    <span>{amenity}</span>
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 6. Clearly Labeled Simulated Disruption Trigger */}
      <div className="p-6 rounded-3xl bg-space-900/60 border border-amber-500/20 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold tracking-widest text-amber-400 uppercase font-mono mb-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            <span>[SIMULATED DISRUPTION FOR DEMO] — DYNAMIC REPLANNING TRIGGER</span>
          </div>
          <p className="text-xs sm:text-sm text-slate-300">
            Test LangGraph disruption recovery (clearly labeled simulation, not a live airline event): shifts Day 1 arrival buffers & stores before/after revision in DB.
          </p>
        </div>

        <button
          onClick={() => onTriggerDelaySim && onTriggerDelaySim(flight?.flightNumber || 'ESTIMATED')}
          className="shrink-0 inline-flex items-center gap-2.5 px-6 py-3 rounded-full bg-gradient-to-r from-amber-500 to-rose-600 text-white text-xs font-black tracking-widest uppercase cursor-pointer"
        >
          <AlertTriangle className="w-4 h-4" />
          <span>SIMULATE 3.5H FLIGHT DELAY [DEMO]</span>
        </button>
      </div>
    </div>
  );
}
