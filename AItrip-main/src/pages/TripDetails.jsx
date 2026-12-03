import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { tripService, executionService, pdfService } from '../services/index.js';
import { DayTimeline } from '../components/itinerary/DayTimeline.jsx';
import { RouteMap } from '../components/itinerary/RouteMap.jsx';
import { BudgetView } from '../components/budget/BudgetView.jsx';
import { TransportView } from '../components/transport/TransportView.jsx';
import { RealBookingModal } from '../components/booking/RealBookingModal.jsx';
import { resolveExactPlaceImage } from '../components/globe/destinationImages.js';
import { getDefaultTravelDates } from '../utils/dateUtils.js';
import {
  Map,
  DollarSign,
  Plane,
  Hotel,
  Sun,
  ShieldAlert,
  Calendar,
  Share2,
  Download,
  FileText,
  AlertTriangle,
  Sparkles,
  CheckCircle,
  Clock,
  Car,
  Compass,
  RefreshCw,
  Zap,
  X,
  Send,
  CloudRain,
  Building,
  ArrowRight,
  Cpu,
  Terminal,
  Activity,
} from 'lucide-react';

export function TripDetailsPage({ onTriggerDelaySim }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const bookingSuccess = searchParams.get('booking');
  const pnrParam = searchParams.get('pnr');
  const flightParam = searchParams.get('flight');
  const hotelRefParam = searchParams.get('hotelRef');
  const hotelNameParam = searchParams.get('hotelName');
  const [bookingNoticeDismissed, setBookingNoticeDismissed] = useState(false);
  const [pdfDownloadNotice, setPdfDownloadNotice] = useState(false);
  const [isBookingModalOpen, setIsBookingModalOpen] = useState(false);
  const [bookingModalType, setBookingModalType] = useState('flight');

  const [trip, setTrip] = useState(null);

  const handleBookingConfirmed = (bookingData) => {
    setTrip((prev) => {
      if (!prev) return prev;
      if (bookingData.serviceType === 'flight') {
        return {
          ...prev,
          transport: {
            ...prev.transport,
            flight: {
              ...prev.transport?.flight,
              pnr: bookingData.reference || null,
              bookingReference: bookingData.reference || null,
              bookingMode: bookingData.bookingMode || 'external_checkout',
              status: bookingData.status || 'EXTERNAL_CHECKOUT',
            },
          },
        };
      } else {
        return {
          ...prev,
          hotel: {
            ...prev.hotel,
            bookingReference: bookingData.reference || null,
            bookingMode: bookingData.bookingMode || 'external_checkout',
            bookingStatus: bookingData.status || 'EXTERNAL_CHECKOUT',
          },
        };
      }
    });
  };
  const urlTab = searchParams.get('tab');
  const [activeTab, setActiveTab] = useState(
    urlTab || (
      bookingSuccess === 'flight_success'
        ? 'transport'
        : bookingSuccess === 'hotel_success'
        ? 'hotel'
        : 'transport' // As requested: default to Flights & Transit tab after planning
    )
  );

  useEffect(() => {
    const tabParam = searchParams.get('tab');
    if (tabParam) {
      setActiveTab(tabParam);
    }
  }, [searchParams]);
  const [activeDayIndex, setActiveDayIndex] = useState(0);
  const [selectedActivity, setSelectedActivity] = useState(null);
  const [packingList, setPackingList] = useState([]);

  // Dynamic Replanning & Conversational / Monitoring State
  const [isReplanModalOpen, setIsReplanModalOpen] = useState(false);
  const [isReplanning, setIsReplanning] = useState(false);
  const [replanSuccessMessage, setReplanSuccessMessage] = useState(null);
  const [customDisruption, setCustomDisruption] = useState('');
  const [chatInstruction, setChatInstruction] = useState('');
  const [isModifying, setIsModifying] = useState(false);
  const [modifyFeedback, setModifyFeedback] = useState(null);
  const [monitorReport, setMonitorReport] = useState(null);
  const [isMonitoring, setIsMonitoring] = useState(false);

  const handleConversationalModify = async (e) => {
    e.preventDefault();
    if (!chatInstruction.trim() || !trip?.id) return;
    setIsModifying(true);
    setModifyFeedback(null);
    const backendUrl = import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000';
    try {
      const res = await fetch(`${backendUrl}/api/trips/${trip.id}/modify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: chatInstruction.trim() }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.itinerary) {
          setTrip((prev) => ({ ...prev, days: data.itinerary }));
        }
        setModifyFeedback(data.message || 'Targeted itinerary update applied.');
        setChatInstruction('');
      } else {
        setModifyFeedback('Conversational modification failed — trip may not be persisted on backend.');
      }
    } catch (err) {
      setModifyFeedback(`Error: ${err.message}`);
    } finally {
      setIsModifying(false);
    }
  };

  const handleRunMonitor = async () => {
    if (!trip?.id) return;
    setIsMonitoring(true);
    const backendUrl = import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000';
    try {
      const res = await fetch(`${backendUrl}/api/trips/${trip.id}/monitor`);
      if (res.ok) {
        setMonitorReport(await res.json());
      }
    } catch (err) {
      console.warn('Monitor check error:', err);
    } finally {
      setIsMonitoring(false);
    }
  };

  useEffect(() => {
    if (!id) return;
    tripService.getTripById(id).then((data) => {
      let finalTrip = data;
      if (finalTrip) {
        if (bookingSuccess === 'full_success' || (pnrParam && hotelRefParam)) {
          finalTrip = {
            ...finalTrip,
            transport: {
              ...finalTrip.transport,
              flight: {
                ...finalTrip.transport?.flight,
                pnr: pnrParam || finalTrip.transport?.flight?.pnr || 'DEMO-QP1591',
                status: 'Confirmed (AI Agent)',
                flightNumber: flightParam || finalTrip.transport?.flight?.flightNumber || 'DEMO-AIR',
              },
            },
            hotel: {
              ...finalTrip.hotel,
              bookingReference: hotelRefParam || finalTrip.hotel?.bookingReference || 'HT-DEMO-CONFIRMED',
              bookingStatus: 'Confirmed (AI Agent)',
              name: hotelNameParam || finalTrip.hotel?.name,
            },
          };
        } else if (bookingSuccess === 'flight_success' && pnrParam) {
          finalTrip = {
            ...finalTrip,
            transport: {
              ...finalTrip.transport,
              flight: {
                ...finalTrip.transport?.flight,
                pnr: pnrParam,
                status: 'Confirmed (Demo)',
                flightNumber: flightParam || finalTrip.transport?.flight?.flightNumber || 'DEMO-AIR',
              },
            },
          };
        } else if (bookingSuccess === 'hotel_success' && hotelRefParam) {
          finalTrip = {
            ...finalTrip,
            hotel: {
              ...finalTrip.hotel,
              bookingReference: hotelRefParam,
              bookingStatus: 'Confirmed (Demo)',
              name: hotelNameParam || finalTrip.hotel?.name,
            },
          };
        }
      }
      setTrip(finalTrip);
      if (finalTrip?.packingList) {
        setPackingList(finalTrip.packingList);
      }
      if (finalTrip?.days?.[0]?.activities?.[0]) {
        setSelectedActivity(finalTrip.days[0].activities[0]);
      }
    });
  }, [id, bookingSuccess, pnrParam, flightParam, hotelRefParam, hotelNameParam]);

  if (!trip) {
    return (
      <div className="min-h-screen bg-space-950 flex items-center justify-center text-slate-400 font-mono text-sm">
        Loading itinerary and satellite coordinates...
      </div>
    );
  }

  const currentDay = trip.days?.[activeDayIndex] || trip.days?.[0] || { activities: [] };
  const activeActivities = currentDay?.activities || [];

  const handleTogglePackItem = (packId) => {
    setPackingList((prev) =>
      prev.map((item) =>
        item.id === packId ? { ...item, checked: !item.checked } : item
      )
    );
  };

  const handleExecuteReplan = async (conditionText, disruptionType = 'custom') => {
    setIsReplanning(true);
    try {
      const updated = await tripService.applyReplan(trip.id, conditionText, disruptionType);
      if (updated) {
        setTrip(updated);
        setReplanSuccessMessage({
          condition: conditionText,
          summary: updated.replanHistory?.[updated.replanHistory.length - 1]?.summary ||
            `Successfully re-synchronized itinerary for: '${conditionText}'.`,
          adaptations: updated.replanHistory?.[updated.replanHistory.length - 1]?.adaptations || [
            'Adjusted Day 1 arrival buffer to accommodate transit timing.',
            'Preserved evening reservations and balanced daily pacing.',
          ],
        });
        if (updated.days?.[0]?.activities?.[0]) {
          setSelectedActivity(updated.days[0].activities[0]);
        }
      }
    } catch (err) {
      console.error('Dynamic replan failed:', err);
    } finally {
      setIsReplanning(false);
      setIsReplanModalOpen(false);
      setCustomDisruption('');
    }
  };

  const handleDownloadPDF = () => {
    if (!trip) return;
    try {
      pdfService.downloadTripPDF(trip, 'plan.pdf');
      setPdfDownloadNotice(true);
      setTimeout(() => setPdfDownloadNotice(false), 5000);
    } catch (err) {
      console.error('PDF generation error:', err);
    }
  };

  const tabs = [
    { id: 'transport', label: 'FLIGHTS & TRANSIT', icon: Plane },
    { id: 'itinerary', label: 'ITINERARY & MAP', icon: Map },
    { id: 'budget', label: 'BUDGET & EXPENSES', icon: DollarSign },
    { id: 'hotel', label: 'BOUTIQUE STAY', icon: Hotel },
    { id: 'packing', label: 'WEATHER & PACKING', icon: Sun },
    { id: 'emergency', label: 'SAFETY & EMERGENCY', icon: ShieldAlert },
    { id: 'agents', label: 'AGENTS & OPS', icon: Cpu },
  ];

  const hasConfirmedBookings = bookingSuccess === 'full_success' || Boolean(trip?.transport?.flight?.pnr && trip?.hotel?.bookingReference) || Boolean(pnrParam && hotelRefParam);

  return (
    <div className="min-h-screen bg-space-950 font-sans pb-20">
      {/* Editorial Trip Hero Banner */}
      <div className="relative h-80 sm:h-96 w-full overflow-hidden border-b border-white/10">
        <img
          src={
            trip.coverImage && !trip.coverImage.includes('photo-1512343879784')
              ? trip.coverImage
              : (resolveExactPlaceImage(trip.destinationName) || trip.coverImage || 'https://images.unsplash.com/photo-1488646953014-85cb44e25828?auto=format&fit=crop&w=1600&q=80')
          }
          alt={trip.title}
          className="w-full h-full object-cover object-center"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-space-950 via-space-950/60 to-black/30" />

        <div className="absolute bottom-0 left-0 right-0 p-6 sm:p-10 max-w-7xl mx-auto">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="max-w-3xl space-y-2">
              <div className="flex items-center gap-2 text-xs font-bold tracking-[0.2em] text-cyan-400 uppercase font-mono">
                <Compass className="w-4 h-4 text-cyan-400" />
                <span>{trip.destinationName}</span>
                <span className="text-white/30">•</span>
                <span>{trip.tripStyle}</span>
              </div>

              <h1 className="text-2xl sm:text-4xl lg:text-5xl font-black text-white uppercase tracking-tight font-sans leading-tight">
                {trip.title}
              </h1>

              <div className="flex flex-wrap items-center gap-4 text-xs font-mono text-slate-300 pt-1">
                <span>{trip.durationDays || trip.days?.length || 4} Days</span>
                <span>•</span>
                <span>{trip.travelers || 2} Travelers</span>
                <span>•</span>
                <span className="text-emerald-400 font-bold flex items-center gap-1.5">
                  <CheckCircle className="w-3.5 h-3.5" />
                  <span>LangGraph Autonomous Plan</span>
                </span>
              </div>
            </div>

            {/* Quick Action Buttons */}
            <div className="flex flex-wrap items-center gap-3">
              {/* Prominent PDF Download Button */}
              <button
                onClick={handleDownloadPDF}
                className="px-5 py-2.5 rounded-full bg-gradient-to-r from-emerald-400 to-teal-400 hover:from-emerald-300 hover:to-teal-300 text-black border border-emerald-300 text-xs font-black tracking-widest uppercase transition-all duration-300 shadow-xl flex items-center gap-2 cursor-pointer hover:scale-105 active:scale-95"
                title="Download complete trip itinerary as plan.pdf"
              >
                <FileText className="w-4 h-4 text-black" />
                <span>DOWNLOAD PLAN (.PDF)</span>
              </button>

              {/* Dynamic Replanning Trigger */}
              <button
                onClick={() => setIsReplanModalOpen(true)}
                className="px-4 py-2.5 rounded-full bg-gradient-to-r from-amber-500/20 to-orange-500/20 border border-amber-400/50 text-amber-300 hover:text-white hover:bg-amber-500 text-xs font-bold font-mono uppercase transition-all duration-300 flex items-center gap-2 shadow-lg cursor-pointer"
                title="Launch Dynamic Replanning Engine"
              >
                <Zap className="w-3.5 h-3.5 text-amber-400" />
                <span>DYNAMIC REPLANNING</span>
              </button>

              <button
                onClick={() => executionService.downloadICS(trip)}
                className="px-5 py-2.5 rounded-full bg-cyan-500 text-white border border-cyan-400 text-xs font-black tracking-widest uppercase transition-all duration-300 hover:bg-white hover:text-black hover:border-white shadow-xl flex items-center gap-2 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>ADD TO CALENDAR (.ICS)</span>
              </button>

              <button
                onClick={() => navigate('/execution')}
                className="px-5 py-2.5 rounded-full bg-black/60 border border-white/20 text-white text-xs font-bold uppercase tracking-wider transition-all duration-300 hover:bg-white hover:text-black hover:border-white cursor-pointer"
              >
                <span>EXECUTION CENTER</span>
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Reservation / External Checkout Status Banner */}
      {!bookingNoticeDismissed &&
        (['CONFIRMED', 'SANDBOX_CONFIRMED', 'EXTERNAL_CHECKOUT'].includes(trip?.transport?.flight?.status) ||
          ['CONFIRMED', 'SANDBOX_CONFIRMED', 'EXTERNAL_CHECKOUT'].includes(trip?.hotel?.bookingStatus)) && (
        <div className="bg-gradient-to-r from-cyan-950/95 via-space-900 to-emerald-950/95 border-b border-cyan-400/50 py-4 px-4 sm:px-8 shadow-2xl animate-fade-in">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-emerald-500/20 border border-emerald-400/40 flex items-center justify-center text-emerald-400 shrink-0">
                <CheckCircle className="w-5 h-5" />
              </div>
              <div>
                <div className="text-xs font-mono font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-2">
                  <span>
                    {trip.transport?.flight?.status === 'CONFIRMED' || trip.hotel?.bookingStatus === 'CONFIRMED'
                      ? '✓ LIVE SUPPLIER BOOKING CONFIRMED'
                      : trip.transport?.flight?.status === 'SANDBOX_CONFIRMED'
                      ? '✓ DUFFEL SANDBOX TEST ORDER CONFIRMED (NON-LIVE)'
                      : '➔ BOOKING SELECTION RECORDED FOR EXTERNAL CHECKOUT'}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 text-[10px] border border-emerald-500/30">Persisted in DB</span>
                </div>
                <div className="text-sm font-bold text-white font-sans mt-0.5">
                  {trip.transport?.flight?.status && ['CONFIRMED', 'SANDBOX_CONFIRMED', 'EXTERNAL_CHECKOUT'].includes(trip.transport?.flight?.status) &&
                    `Flight: ${trip.transport.flight.status}${trip.transport.flight.bookingReference ? ` (${trip.transport.flight.bookingReference})` : ''}`}
                  {trip.hotel?.bookingStatus && ['CONFIRMED', 'SANDBOX_CONFIRMED', 'EXTERNAL_CHECKOUT'].includes(trip.hotel?.bookingStatus) &&
                    ` • Stay: ${trip.hotel.bookingStatus}${trip.hotel.bookingReference ? ` (${trip.hotel.bookingReference})` : ''}`}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={handleDownloadPDF}
                className="px-4 py-2 rounded-full bg-emerald-400 hover:bg-emerald-300 text-black font-black text-xs uppercase tracking-wider font-mono transition-all shadow cursor-pointer flex items-center gap-1.5 hover:scale-105"
                title="Download plan.pdf"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download plan.pdf</span>
              </button>
              <button
                onClick={() => setBookingNoticeDismissed(true)}
                className="text-slate-400 hover:text-white p-1 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Dynamic Replanning Alert Banner (If replanned) */}
      {replanSuccessMessage && (
        <div className="bg-gradient-to-r from-amber-950/80 via-space-900 to-amber-950/80 border-b border-amber-500/30 py-3.5 px-4 sm:px-8">
          <div className="max-w-7xl mx-auto flex items-start sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <Zap className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <div className="text-xs font-mono font-bold text-amber-300 uppercase tracking-wider">
                  LANGGRAPH DYNAMIC REPLAN ADAPTATION APPLIED
                </div>
                <div className="text-xs text-slate-200 font-sans">
                  {replanSuccessMessage.summary}
                </div>
              </div>
            </div>
            <button
              onClick={() => setReplanSuccessMessage(null)}
              className="text-slate-400 hover:text-white p-1"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Navigation Sub-Tabs */}
      <div className="sticky top-20 z-40 bg-black/95 backdrop-blur-md border-b border-white/10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2 overflow-x-auto py-3 no-scrollbar">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 px-5 py-2.5 rounded-full text-xs font-bold tracking-widest uppercase transition-all duration-300 shrink-0 cursor-pointer ${
                    isActive
                      ? 'bg-white text-black shadow-lg border border-white'
                      : 'bg-black/60 text-slate-300 border border-white/15 hover:bg-white hover:text-black hover:border-white'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Main Tab Content View */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-8">
        {/* TAB 1: ITINERARY & SYNCHRONIZED MAP */}
        {activeTab === 'itinerary' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            {/* Left Column: Timeline (7 cols) */}
            <div className="lg:col-span-7">
              <DayTimeline
                days={trip.days || []}
                activeDayIndex={activeDayIndex}
                onSelectDay={(idx) => {
                  setActiveDayIndex(idx);
                  if (trip.days?.[idx]?.activities?.[0]) {
                    setSelectedActivity(trip.days[idx].activities[0]);
                  }
                }}
                onSelectActivity={(act) => setSelectedActivity(act)}
                selectedActivityId={selectedActivity?.id}
              />
            </div>

            {/* Right Column: Sticky Leaflet Map (5 cols) */}
            <div className="lg:col-span-5 lg:sticky lg:top-36 space-y-4">
              <RouteMap
                activities={activeActivities}
                selectedActivity={selectedActivity}
                onSelectActivity={(act) => setSelectedActivity(act)}
                className="h-[520px]"
              />

              {/* Selected Activity Pin Detail Card */}
              {selectedActivity && (
                <div className="p-4 rounded-2xl bg-space-900/80 border border-white/10 backdrop-blur-md text-xs">
                  <div className="flex items-center justify-between text-[10px] font-mono text-cyan-400 font-bold uppercase mb-1">
                    <span>ACTIVE WAYPOINT</span>
                    <span>{selectedActivity.time}</span>
                  </div>
                  <div className="font-bold text-white text-sm mb-1">
                    {selectedActivity.title}
                  </div>
                  <div className="text-slate-300 line-clamp-2">
                    {selectedActivity.description}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 2: BUDGET VIEW */}
        {activeTab === 'budget' && (
          <BudgetView budget={trip.budget} />
        )}

        {/* TAB 3: TRANSPORT VIEW */}
        {activeTab === 'transport' && (
          <TransportView
            trip={trip}
            transport={trip.transport}
            hotel={trip.hotel}
            budget={trip.budget}
            onTriggerDelaySim={() => handleExecuteReplan('Flight arrival delayed by 3.5 hours', 'flight_delay')}
            onOpenBookingModal={(type) => {
              setBookingModalType(type || 'flight');
              setIsBookingModalOpen(true);
            }}
            onBookingConfirmed={handleBookingConfirmed}
            onSwitchToItinerary={() => setActiveTab('itinerary')}
          />
        )}

        {/* TAB 4: HOTEL & STAY VIEW */}
        {activeTab === 'hotel' && trip.hotel && (
          <div className="space-y-8">
            <div className="relative rounded-3xl overflow-hidden border border-white/15 bg-space-900 shadow-2xl">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-0">
                <div className="lg:col-span-5 relative min-h-[300px]">
                  <img
                    src={trip.hotel.image || 'https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=80'}
                    alt={trip.hotel.name}
                    className="w-full h-full object-cover"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-space-950 via-transparent to-transparent lg:hidden" />
                </div>

                <div className="lg:col-span-7 p-6 sm:p-10 flex flex-col justify-between space-y-6">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono mb-2">
                        CURATED BOUTIQUE STAY
                      </div>
                      <h2 className="text-2xl sm:text-3xl font-black text-white uppercase tracking-tight font-sans mb-2">
                        {trip.hotel.name}
                      </h2>
                      <p className="text-xs sm:text-sm text-slate-300 font-sans">
                        {trip.hotel.address}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-3 self-start">
                      <button
                        onClick={() => {
                          setBookingModalType('hotel');
                          setIsBookingModalOpen(true);
                        }}
                        className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-black text-xs font-mono font-bold tracking-wider uppercase transition-all shadow-md hover:scale-105 cursor-pointer"
                      >
                        <Hotel className="w-3.5 h-3.5" />
                        <span>Book / Compare Rooms</span>
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-black/20 text-black font-bold">LIVE</span>
                      </button>
                      <a
                        href={
                          trip.hotel?.portalUrl?.startsWith('http')
                            ? trip.hotel.portalUrl
                            : `https://www.google.com/travel/hotels?q=${encodeURIComponent('Hotels in ' + (trip.hotel.name || trip.destinationName))}&dates=${encodeURIComponent(trip.startDate || getDefaultTravelDates().startDate)}%2C${encodeURIComponent(trip.endDate || getDefaultTravelDates().endDate)}`
                        }
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white text-xs font-mono font-bold tracking-wider uppercase transition-all shadow-md"
                      >
                        <span>Google Hotels ↗</span>
                      </a>
                      <a
                        href={`https://www.booking.com/searchresults.html?ss=${encodeURIComponent(trip.destinationName || 'Paris')}&checkin=${encodeURIComponent(trip.startDate || getDefaultTravelDates().startDate)}&checkout=${encodeURIComponent(trip.endDate || getDefaultTravelDates().endDate)}&group_adults=${trip.travelers || 2}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-blue-600/20 hover:bg-blue-600/30 text-blue-300 border border-blue-500/30 text-xs font-mono font-bold tracking-wider uppercase transition-all"
                      >
                        <span>Booking.com ↗</span>
                      </a>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-4 border-t border-white/10 text-xs font-mono">
                    <div>
                      <div className="text-slate-500 uppercase text-[10px]">CHECK-IN</div>
                      <div className="font-bold text-white">{trip.hotel.checkIn || '14:00'}</div>
                    </div>
                    <div>
                      <div className="text-slate-500 uppercase text-[10px]">CHECK-OUT</div>
                      <div className="font-bold text-white">{trip.hotel.checkOut || '11:00'}</div>
                    </div>
                    <div>
                      <div className="text-slate-500 uppercase text-[10px]">ROOM TYPE</div>
                      <div className="font-bold text-cyan-300 truncate">{trip.hotel.roomType || 'Curated Deluxe Suite'}</div>
                    </div>
                    <div>
                      <div className="text-slate-500 uppercase text-[10px]">STATUS</div>
                      <div className="font-bold text-amber-400 truncate">
                        {trip.hotel.bookingReference ? `CONFIRMED: ${trip.hotel.bookingReference}` : 'UNRESERVED (Search Required)'}
                      </div>
                    </div>
                  </div>

                  <p className="text-[11px] text-slate-400 italic">
                    Disclaimer: AITrip provides personalized boutique accommodation recommendations. Room availability, cancellation policies, and final reservations are completed on official booking platforms.
                  </p>

                  <div className="space-y-2">
                    <div className="text-xs font-mono uppercase text-slate-400 font-bold">
                      PROPERTY AMENITIES
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {(trip.hotel.amenities || ['Scenic View', 'Wi-Fi', 'Breakfast']).map((amenity) => (
                        <span
                          key={amenity}
                          className="px-3 py-1 rounded-full bg-white/5 border border-white/10 text-slate-200 text-xs font-medium"
                        >
                          ✦ {amenity}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 5: WEATHER & PACKING CHECKLIST */}
        {activeTab === 'packing' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            {/* Weather Forecast */}
            <div className="p-6 sm:p-8 rounded-3xl bg-space-900/60 border border-white/10 space-y-6">
              <div className="flex items-center gap-2 text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono">
                <Sun className="w-4 h-4 text-cyan-400" />
                <span>METEOROLOGICAL TELEMETRY</span>
              </div>
              <h3 className="text-xl font-black text-white uppercase font-sans">
                {trip.weather?.condition || 'Optimal Exploration Conditions'}
              </h3>
              <p className="text-xs text-slate-300 leading-relaxed font-sans">
                {trip.weather?.advisory || `Typical daytime temperatures average ${trip.weather?.typicalRange || '24°C'} with favorable touring atmosphere.`}
              </p>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                {trip.weather?.dailyForecasts && trip.weather.dailyForecasts.length > 0 ? (
                  trip.weather.dailyForecasts.slice(0, 4).map((df, i) => (
                    <div key={df.date || i} className="p-3 rounded-2xl bg-white/5 border border-white/5">
                      <div className="text-[10px] font-mono text-slate-400 uppercase">{df.date || `Day ${i + 1}`}</div>
                      <div className="text-lg font-bold text-amber-400 my-1">
                        {df.max_temp != null ? `${Math.round(df.max_temp)}°C` : '--'}
                      </div>
                      <div className="text-[10px] text-slate-300">
                        Rain: {df.precipitation_prob ?? 0}%
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="col-span-full p-4 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-200 font-mono text-left">
                    Weather provenance: {trip.weather?.dataQuality || 'OPEN-METEO BASELINE'} — multi-day forecast array unavailable beyond 16-day forecast window.
                  </div>
                )}
              </div>
            </div>

            {/* Interactive Packing Checklist */}
            <div className="p-6 sm:p-8 rounded-3xl bg-space-900/60 border border-white/10 space-y-6">
              <div className="flex items-center justify-between">
                <div className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono">
                  PACKING CHECKLIST
                </div>
                <div className="text-xs font-mono text-slate-400">
                  {packingList.filter((p) => p.checked).length} of {packingList.length} packed
                </div>
              </div>

              <div className="space-y-3">
                {packingList.map((item) => (
                  <label
                    key={item.id}
                    className="flex items-center gap-3 p-3.5 rounded-xl bg-white/5 border border-white/5 cursor-pointer hover:bg-white/10 transition-colors"
                  >
                    <input
                      type="checkbox"
                      checked={item.checked}
                      onChange={() => handleTogglePackItem(item.id)}
                      className="w-4 h-4 rounded text-cyan-500 bg-space-950 border-white/20 focus:ring-0 cursor-pointer"
                    />
                    <span
                      className={`text-xs font-sans flex-1 ${
                        item.checked ? 'line-through text-slate-500' : 'text-slate-200'
                      }`}
                    >
                      {item.item}
                    </span>
                    <span className="text-[10px] font-mono text-slate-500 uppercase">
                      {item.category}
                    </span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TAB 7: AGENTS, CONFLICTS, MONITORING & CONVERSATIONAL MODIFICATION */}
        {activeTab === 'agents' && (
          <div className="space-y-8 animate-fade-in">
            {/* Conversational Modification & On-Demand Monitoring */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <form onSubmit={handleConversationalModify} className="p-6 rounded-3xl bg-space-900/70 border border-white/10 space-y-4">
                <div className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono flex items-center gap-2">
                  <Sparkles className="w-4 h-4" />
                  <span>CONVERSATIONAL TRIP MODIFIER</span>
                </div>
                <p className="text-xs text-slate-300">
                  Modify itinerary activities via natural language without regenerating confirmed flights or stays.
                </p>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={chatInstruction}
                    onChange={(e) => setChatInstruction(e.target.value)}
                    placeholder="e.g. Swap Day 1 morning for a local food market walk"
                    className="flex-1 bg-space-950 border border-white/15 rounded-xl px-4 py-2.5 text-xs text-white"
                  />
                  <button
                    type="submit"
                    disabled={isModifying || !chatInstruction.trim()}
                    className="px-4 py-2.5 rounded-xl bg-cyan-400 hover:bg-cyan-300 text-black text-xs font-black uppercase font-mono cursor-pointer disabled:opacity-50"
                  >
                    {isModifying ? 'Updating...' : 'Apply'}
                  </button>
                </div>
                {modifyFeedback && (
                  <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-xs text-emerald-200 font-mono">
                    {modifyFeedback}
                  </div>
                )}
              </form>

              <div className="p-6 rounded-3xl bg-space-900/70 border border-white/10 space-y-4">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-bold tracking-widest text-amber-400 uppercase font-mono flex items-center gap-2">
                    <Activity className="w-4 h-4" />
                    <span>MONITORING AGENT & PROVIDER DIAGNOSTICS</span>
                  </div>
                  <button
                    onClick={handleRunMonitor}
                    disabled={isMonitoring}
                    className="px-4 py-1.5 rounded-full bg-white/10 hover:bg-white/20 text-white text-xs font-mono uppercase cursor-pointer"
                  >
                    {isMonitoring ? 'Checking...' : 'Run Live Check'}
                  </button>
                </div>
                {monitorReport ? (
                  <div className="p-3 rounded-xl bg-white/5 border border-white/10 text-xs font-mono space-y-1">
                    <div className="text-cyan-300">Checked: {monitorReport.checkedAt}</div>
                    <div>Weather: {monitorReport.weatherSnapshot?.tempC}°C ({monitorReport.weatherSnapshot?.condition}, {monitorReport.weatherSnapshot?.rainProbability}% rain)</div>
                    <div className="text-slate-400 text-[11px]">{monitorReport.flightStatusSource}</div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-400 font-mono">
                    Duffel API: {trip.providerAvailability?.duffel?.mode || 'unconfigured'} • Amadeus API: {trip.providerAvailability?.amadeus?.mode || 'unconfigured'} • Geoapify GIS: active
                  </div>
                )}
              </div>
            </div>

            {/* Conflicts & Optimization Passes */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="p-6 rounded-3xl bg-space-900/60 border border-white/10 space-y-4">
                <div className="text-xs font-bold tracking-widest text-amber-400 uppercase font-mono">
                  CONFLICT RESOLUTION TIMELINE ({(trip.conflictsDetected || []).length})
                </div>
                {(trip.conflictsDetected || []).length === 0 ? (
                  <div className="text-xs text-emerald-300 font-mono">✓ Zero unresolved schedule or budget conflicts detected.</div>
                ) : (
                  (trip.conflictsDetected || []).map((c, idx) => (
                    <div key={idx} className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-xs space-y-1">
                      <div className="font-mono font-bold text-amber-300 uppercase">{c.type} • Severity: {c.severity}</div>
                      <div className="text-white">{c.message}</div>
                      <div className="text-slate-300 italic">{c.suggestedResolution}</div>
                    </div>
                  ))
                )}

                <div className="pt-2 space-y-2">
                  <div className="text-[11px] font-mono text-cyan-400 uppercase font-bold">OPTIMIZATIONS APPLIED:</div>
                  {(trip.optimizationsApplied || []).map((opt, idx) => (
                    <div key={idx} className="text-xs text-slate-300 flex items-start gap-2">
                      <CheckCircle className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{opt}</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Real LangGraph Execution Events */}
              <div className="p-6 rounded-3xl bg-space-900/60 border border-white/10 space-y-4">
                <div className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono flex items-center gap-2">
                  <Terminal className="w-4 h-4" />
                  <span>LANGGRAPH EXECUTION LOGS ({(trip.agentEvents || []).length} NODES)</span>
                </div>
                <div className="space-y-2 max-h-80 overflow-y-auto pr-1 text-xs font-mono">
                  {(trip.agentEvents || []).map((ev, idx) => (
                    <div key={idx} className="p-2.5 rounded-xl bg-black/40 border border-white/5">
                      <div className="flex justify-between text-[10px] text-cyan-300">
                        <span>{ev.agent}</span>
                        <span className="text-slate-500">{ev.timestamp}</span>
                      </div>
                      <div className="text-slate-200 font-sans mt-0.5">{ev.message}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Before/After Replanning History */}
            {(trip.replanHistory || []).length > 0 && (
              <div className="p-6 rounded-3xl bg-space-900/60 border border-white/10 space-y-4">
                <div className="text-xs font-bold tracking-widest text-purple-400 uppercase font-mono">
                  DYNAMIC REPLANNING REVISIONS (BEFORE / AFTER SNAPSHOTS)
                </div>
                <div className="space-y-3">
                  {trip.replanHistory.map((rev, idx) => (
                    <div key={idx} className="p-4 rounded-2xl bg-white/5 border border-white/10 text-xs space-y-2">
                      <div className="flex justify-between font-mono text-cyan-300">
                        <span>Revision #{rev.revisionNumber || idx + 1} • {rev.disruptionType || 'replan'}</span>
                        <span className="text-slate-400">{rev.timestamp}</span>
                      </div>
                      <div className="text-white font-bold">{rev.conditionChange || rev.condition}</div>
                      <div className="text-slate-300">{rev.summary}</div>
                      {rev.beforeSnapshot && rev.afterSnapshot && (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-white/10 text-[11px] font-mono">
                          <div className="p-2.5 rounded-xl bg-rose-950/30 border border-rose-500/20">
                            <div className="text-rose-300 font-bold mb-1">BEFORE (Day 1 First Activity):</div>
                            <div className="text-slate-300">{rev.beforeSnapshot[0]?.activities?.[0]?.title || 'N/A'}</div>
                          </div>
                          <div className="p-2.5 rounded-xl bg-emerald-950/30 border border-emerald-500/20">
                            <div className="text-emerald-300 font-bold mb-1">AFTER (Day 1 First Activity):</div>
                            <div className="text-slate-300">{rev.afterSnapshot[0]?.activities?.[0]?.title || 'N/A'}</div>
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 6: SAFETY & EMERGENCY DIRECTORY */}
        {activeTab === 'emergency' && trip.emergencyContacts && (
          <div className="max-w-3xl space-y-6">
            <div className="p-6 sm:p-8 rounded-3xl bg-space-900/60 border border-white/10 space-y-6">
              <div className="flex items-center gap-2 text-xs font-bold tracking-widest text-rose-400 uppercase font-mono">
                <ShieldAlert className="w-4 h-4 text-rose-400" />
                <span>SAFETY PROTOCOLS & EMERGENCY DIRECTORY</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {trip.emergencyContacts.map((contact) => (
                  <div
                    key={contact.role}
                    className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-1"
                  >
                    <div className="text-xs text-slate-400 font-sans">{contact.role}</div>
                    <div className="text-base font-bold text-white font-mono">{contact.number}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Dynamic Replanning Interactive Modal */}
      {isReplanModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4">
          <div className="w-full max-w-xl bg-space-900 border border-white/20 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6 animate-scale-up">
            <div className="flex items-center justify-between border-b border-white/10 pb-4">
              <div className="flex items-center gap-2">
                <Zap className="w-5 h-5 text-amber-400" />
                <h3 className="text-lg font-black text-white uppercase tracking-wider font-sans">
                  DYNAMIC REPLANNING SIMULATOR
                </h3>
              </div>
              <button
                onClick={() => setIsReplanModalOpen(false)}
                className="text-slate-400 hover:text-white p-1 rounded-full cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-slate-300 font-sans leading-relaxed">
              Trigger real-world condition changes. Our LangGraph Replanning Agent will dynamically re-evaluate constraints, mitigate conflicts, shift activity times, and preserve reservations.
            </p>

            <div className="space-y-2.5">
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                SELECT CONDITION CHANGE SCENARIO:
              </div>

              <button
                onClick={() => handleExecuteReplan('Flight delayed by 3 hours on arrival', 'flight_delay')}
                disabled={isReplanning}
                className="w-full p-3.5 rounded-2xl bg-white/5 hover:bg-amber-500/20 border border-white/10 hover:border-amber-400/40 text-left transition-all flex items-center justify-between group cursor-pointer"
              >
                <div className="flex items-center gap-3">
                  <Plane className="w-4 h-4 text-amber-400" />
                  <div>
                    <div className="text-xs font-bold text-white group-hover:text-amber-300">
                      Flight / Transit Delay (+3 Hours)
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Shifts arrival check-in and re-clusters Day 1 activities.
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-amber-400" />
              </button>

              <button
                onClick={() => handleExecuteReplan('Severe rainstorm forecasted; outdoor trail risk', 'weather_alert')}
                disabled={isReplanning}
                className="w-full p-3.5 rounded-2xl bg-white/5 hover:bg-cyan-500/20 border border-white/10 hover:border-cyan-400/40 text-left transition-all flex items-center justify-between group cursor-pointer"
              >
                <div className="flex items-center gap-3">
                  <CloudRain className="w-4 h-4 text-cyan-400" />
                  <div>
                    <div className="text-xs font-bold text-white group-hover:text-cyan-300">
                      Severe Weather / Storm Alert
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Swaps outdoor trails for indoor galleries and covered cultural spaces.
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-cyan-400" />
              </button>

              <button
                onClick={() => handleExecuteReplan('Key attraction closed for unexpected maintenance', 'attraction_closure')}
                disabled={isReplanning}
                className="w-full p-3.5 rounded-2xl bg-white/5 hover:bg-purple-500/20 border border-white/10 hover:border-purple-400/40 text-left transition-all flex items-center justify-between group cursor-pointer"
              >
                <div className="flex items-center gap-3">
                  <Building className="w-4 h-4 text-purple-400" />
                  <div>
                    <div className="text-xs font-bold text-white group-hover:text-purple-300">
                      Attraction Closure
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Substitutes landmark with nearby verified cultural spot.
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-purple-400" />
              </button>

              <button
                onClick={() => handleExecuteReplan('Budget reduction requested by 20%', 'budget_cut')}
                disabled={isReplanning}
                className="w-full p-3.5 rounded-2xl bg-white/5 hover:bg-emerald-500/20 border border-white/10 hover:border-emerald-400/40 text-left transition-all flex items-center justify-between group cursor-pointer"
              >
                <div className="flex items-center gap-3">
                  <DollarSign className="w-4 h-4 text-emerald-400" />
                  <div>
                    <div className="text-xs font-bold text-white group-hover:text-emerald-300">
                      Budget Optimization (-20% Spend)
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Re-allocates dining and transit to value-tier options.
                    </div>
                  </div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-emerald-400" />
              </button>
            </div>

            {/* Custom Disruption Input */}
            <div className="space-y-2 pt-2 border-t border-white/10">
              <label className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                OR SPECIFY CUSTOM DISRUPTION:
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={customDisruption}
                  onChange={(e) => setCustomDisruption(e.target.value)}
                  placeholder="e.g. Early morning mountain fog or train reschedule..."
                  className="flex-1 bg-space-950 border border-white/15 rounded-xl px-4 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-amber-400 font-sans"
                />
                <button
                  type="button"
                  onClick={() => customDisruption.trim() && handleExecuteReplan(customDisruption.trim(), 'custom')}
                  disabled={!customDisruption.trim() || isReplanning}
                  className="px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-black font-bold text-xs font-mono uppercase flex items-center gap-1.5 cursor-pointer"
                >
                  {isReplanning ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                  <span>REPLAN</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* PDF Download Success Notification Toast */}
      {pdfDownloadNotice && (
        <div className="fixed bottom-6 right-6 z-50 bg-space-900 border border-emerald-400/80 rounded-2xl p-4 shadow-2xl flex items-center gap-3 animate-fade-in text-xs font-mono backdrop-blur-md">
          <div className="w-9 h-9 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center shrink-0">
            <CheckCircle className="w-5 h-5" />
          </div>
          <div>
            <div className="font-bold text-white text-sm">plan.pdf Downloaded</div>
            <div className="text-slate-400 text-[11px]">Saved to your browser's download bar for this trip</div>
          </div>
          <button
            onClick={() => setPdfDownloadNotice(false)}
            className="text-slate-400 hover:text-white ml-2 p-1 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {/* Real Travel Booking & Offer Revalidation Modal */}
      <RealBookingModal
        isOpen={isBookingModalOpen}
        onClose={() => setIsBookingModalOpen(false)}
        trip={trip}
        initialServiceType={bookingModalType}
        onBookingConfirmed={handleBookingConfirmed}
      />
    </div>
  );
}
