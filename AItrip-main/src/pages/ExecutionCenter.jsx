import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { tripService, executionService, pdfService } from '../services/index.js';
import {
  Download,
  Calendar,
  FileText,
  Share2,
  CheckCircle,
  ExternalLink,
  ShieldCheck,
  Plane,
  Compass,
} from 'lucide-react';

export function ExecutionCenterPage() {
  const [trips, setTrips] = useState([]);
  const [trip, setTrip] = useState(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    tripService.getAllTrips().then((list) => {
      setTrips(list || []);
      if (list && list.length > 0) {
        setTrip(list[0]);
      }
    });
  }, []);

  if (!trip) {
    return (
      <div className="min-h-screen bg-space-950 font-sans py-16 px-4 flex items-center justify-center">
        <div className="max-w-lg w-full p-8 rounded-3xl bg-space-900/70 border border-white/10 text-center space-y-5">
          <Compass className="w-10 h-10 text-cyan-400 mx-auto" />
          <h1 className="text-2xl font-black text-white uppercase">No Active Trip to Execute</h1>
          <p className="text-xs text-slate-300">
            Generate a trip in the AI Planner first to export calendar files (.ics), PDF plans, or check booking references.
          </p>
          <Link
            to="/planner"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-cyan-500 text-black font-black text-xs uppercase tracking-wider"
          >
            <span>Open AI Planner ➔</span>
          </Link>
        </div>
      </div>
    );
  }

  const handleCopyLink = () => {
    navigator.clipboard.writeText(window.location.origin + `/trips/${trip.id}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const flightRef = trip.transport?.flight?.bookingReference || trip.transport?.flight?.pnr;
  const flightStatus = trip.transport?.flight?.status || 'EXTERNAL_CHECKOUT';
  const hotelRef = trip.hotel?.bookingReference;

  return (
    <div className="min-h-screen bg-space-950 font-sans py-12">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
        {/* Page Header */}
        <div className="mb-10 text-center space-y-4">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-cyan-500/10 border border-cyan-400/30 text-cyan-300 text-xs font-bold tracking-[0.25em] uppercase font-mono">
            <ShieldCheck className="w-3.5 h-3.5 text-cyan-400" />
            <span>TRAVEL EXECUTION & EXPORT HUB</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-black text-white uppercase tracking-tight font-sans">
            EXECUTION CENTER
          </h1>

          <p className="text-slate-300 text-sm max-w-xl mx-auto">
            Active Trip: <span className="text-cyan-300 font-bold">{trip.title}</span> ({trip.durationDays} Days)
          </p>

          {trips.length > 1 && (
            <div className="max-w-md mx-auto">
              <select
                value={trip.id}
                onChange={(e) => {
                  const found = trips.find((t) => t.id === e.target.value);
                  if (found) setTrip(found);
                }}
                className="w-full bg-space-900 border border-white/15 rounded-xl px-4 py-2.5 text-xs font-mono text-white"
              >
                {trips.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.destinationName} — {t.startDate || `${t.durationDays} Days`} ({t.id})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* 4 Action Feature Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 mb-12">
          <div className="p-8 rounded-3xl bg-space-900/60 border border-white/10 flex flex-col justify-between space-y-6 hover:border-cyan-500/30 transition-colors">
            <div className="space-y-3">
              <div className="w-12 h-12 rounded-2xl bg-cyan-500/10 border border-cyan-400/30 flex items-center justify-center text-cyan-400">
                <Calendar className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-black text-white uppercase font-sans">GOOGLE & APPLE CALENDAR (.ICS)</h3>
              <p className="text-xs text-slate-300 leading-relaxed font-sans">
                Exports an RFC 5545 iCalendar file with exact itinerary dates, timings, and coordinates for {trip.destinationName}.
              </p>
            </div>
            <button
              onClick={() => executionService.downloadICS(trip)}
              className="w-full py-3.5 rounded-full bg-cyan-500 hover:bg-cyan-400 text-black text-xs font-black tracking-widest uppercase transition-all shadow-glow-cyan flex items-center justify-center gap-2 cursor-pointer"
            >
              <Download className="w-4 h-4" />
              <span>DOWNLOAD .ICS FILE</span>
            </button>
          </div>

          <div className="p-8 rounded-3xl bg-space-900/60 border border-white/10 flex flex-col justify-between space-y-6 hover:border-cyan-500/30 transition-colors">
            <div className="space-y-3">
              <div className="w-12 h-12 rounded-2xl bg-blue-500/10 border border-blue-400/30 flex items-center justify-center text-blue-400">
                <FileText className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-black text-white uppercase font-sans">OFFLINE ITINERARY (PLAN.PDF)</h3>
              <p className="text-xs text-slate-300 leading-relaxed font-sans">
                Generates vector PDF documentation containing daily schedules, hotel details, budget breakdown, and safety contacts.
              </p>
            </div>
            <button
              onClick={() => pdfService.downloadTripPDF(trip, 'plan.pdf')}
              className="w-full py-3.5 rounded-full bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs font-black tracking-widest uppercase transition-all flex items-center justify-center gap-2 cursor-pointer"
            >
              <Download className="w-4 h-4" />
              <span>DOWNLOAD PLAN.PDF</span>
            </button>
          </div>

          <div className="p-8 rounded-3xl bg-space-900/60 border border-white/10 flex flex-col justify-between space-y-6 hover:border-cyan-500/30 transition-colors">
            <div className="space-y-3">
              <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-400/30 flex items-center justify-center text-amber-400">
                <Share2 className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-black text-white uppercase font-sans">SHARE TRIP LINK</h3>
              <p className="text-xs text-slate-300 leading-relaxed font-sans">
                Copy the direct dashboard link to collaborate or reopen this trip across sessions.
              </p>
            </div>
            <button
              onClick={handleCopyLink}
              className="w-full py-3.5 rounded-full bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs font-black tracking-widest uppercase transition-all flex items-center justify-center gap-2 cursor-pointer"
            >
              {copied ? (
                <>
                  <CheckCircle className="w-4 h-4 text-emerald-400" />
                  <span className="text-emerald-300">LINK COPIED!</span>
                </>
              ) : (
                <>
                  <Share2 className="w-4 h-4" />
                  <span>COPY TRIP LINK</span>
                </>
              )}
            </button>
          </div>

          <div className="p-8 rounded-3xl bg-space-900/60 border border-white/10 flex flex-col justify-between space-y-6 hover:border-cyan-500/30 transition-colors">
            <div className="space-y-3">
              <div className="w-12 h-12 rounded-2xl bg-emerald-500/10 border border-emerald-400/30 flex items-center justify-center text-emerald-400">
                <Plane className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-black text-white uppercase font-sans">SUPPLIER RESERVATION STATUS</h3>
              <p className="text-xs text-slate-300 leading-relaxed font-sans">
                Flight: <span className="text-cyan-300 font-mono">{flightRef ? `${flightStatus} (${flightRef})` : flightStatus}</span>
                <br />
                Hotel: <span className="text-purple-300 font-mono">{hotelRef ? `REF ${hotelRef}` : (trip.hotel?.status || 'EXTERNAL_CHECKOUT')}</span>
              </p>
            </div>
            <Link
              to={`/trip/${trip.id}?tab=transport`}
              className="w-full py-3.5 rounded-full bg-emerald-600/30 hover:bg-emerald-600/40 border border-emerald-500/40 text-emerald-200 text-xs font-black tracking-widest uppercase transition-all flex items-center justify-center gap-2"
            >
              <ExternalLink className="w-4 h-4" />
              <span>REVIEW BOOKINGS & REFERENCES</span>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
