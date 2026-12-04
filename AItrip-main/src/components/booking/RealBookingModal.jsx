import React, { useState } from 'react';
import {
  X,
  Plane,
  Hotel,
  ShieldCheck,
  CheckCircle,
  AlertCircle,
  AlertTriangle,
  RefreshCw,
  ExternalLink,
  CreditCard,
  User,
  Mail,
  Phone,
  ArrowRight,
} from 'lucide-react';
import { getDefaultTravelDates } from '../../utils/dateUtils.js';

export function RealBookingModal({
  isOpen,
  onClose,
  trip,
  initialServiceType = 'flight',
  onBookingConfirmed,
}) {
  const [activeTab, setActiveTab] = useState(initialServiceType);
  const [selectedOffer, setSelectedOffer] = useState(null);
  // Explicit 9-state workflow tracker
  const [bookingState, setBookingState] = useState('SEARCHED'); // SEARCHED | OFFER_SELECTED | REVALIDATION_REQUIRED | PENDING_USER_APPROVAL | SANDBOX_CONFIRMED | EXTERNAL_CHECKOUT | CONFIRMED | FAILED | CANCELLED
  const [loading, setLoading] = useState(false);
  const [revalidationData, setRevalidationData] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [orderResult, setOrderResult] = useState(null);

  const [customerName, setCustomerName] = useState('Traveler');
  const [customerEmail, setCustomerEmail] = useState('traveler@example.com');
  const [customerPhone, setCustomerPhone] = useState('9876543210');
  const [agreedTerms, setAgreedTerms] = useState(false);
  const [attemptNonce, setAttemptNonce] = useState(() => Date.now().toString(36));

  if (!isOpen) return null;

  const backendUrl = import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000';
  const defaultDates = getDefaultTravelDates();

  const flightOffers = trip?.transport?.flight?.flightOffers || [];
  const hotelOffers = trip?.hotel?.hotelOffers || [];

  const totalBudget = Number(trip?.budget?.total || 40000);
  const flightEst = Number(trip?.transport?.flight?.totalFlightPriceINR ?? trip?.transport?.flight?.pricePerPerson ?? 0);
  const hotelEst = Number(trip?.hotel?.totalPriceINR ?? 0);
  const combinedTotal = flightEst + hotelEst;
  const remainingBudget = totalBudget - combinedTotal;

  const handleSelectAndRevalidate = async (offer, type) => {
    setSelectedOffer({ ...offer, serviceType: type });
    setErrorMsg('');
    setBookingState('REVALIDATION_REQUIRED');
    setLoading(true);
    setAgreedTerms(false);
    setAttemptNonce(Date.now().toString(36));

    try {
      const resp = await fetch(`${backendUrl}/api/booking/revalidate-offer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          offer_id: offer.id,
          service_type: type,
          provider: offer.provider || 'external_search',
          expected_price_inr: Number(offer.total_price_inr ?? offer.price_inr ?? offer.nightly_price_inr ?? 0),
          return_date: trip?.endDate || defaultDates.endDate,
          passengers: Number(trip?.travelers || 1),
        }),
      });

      if (!resp.ok) {
        throw new Error(`Revalidation HTTP ${resp.status}`);
      }
      const data = await resp.json();
      setRevalidationData(data);
      if (!data.is_valid) {
        setBookingState('FAILED');
        setErrorMsg(data.message || 'Offer expired or failed live supplier revalidation.');
      } else {
        setBookingState(data.state || 'PENDING_USER_APPROVAL');
      }
    } catch (err) {
      setBookingState('FAILED');
      setErrorMsg(`Unable to revalidate offer with backend (${err.message}).`);
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmOrder = async () => {
    if (!agreedTerms) {
      setErrorMsg('Explicit user authorization is required: please check the approval box below.');
      return;
    }
    setErrorMsg('');
    setLoading(true);

    const price =
      selectedOffer?.serviceType === 'flight'
        ? (
            selectedOffer?.price_is_total_all_passengers
              ? Number(revalidationData?.current_price_inr ?? selectedOffer.total_price_inr ?? 0)
              : Number(revalidationData?.current_price_inr ?? selectedOffer.price_inr ?? 0) * Number(trip?.travelers || 1)
          )
        : Number(revalidationData?.current_price_inr ?? selectedOffer?.total_price_inr ?? 0);

    const idempotencyKey = `idem-${trip?.id || 'trip'}-${selectedOffer?.id || 'off'}-${attemptNonce}`;

    const payload = {
      trip_id: trip?.id || null,
      service_type: selectedOffer?.serviceType || 'flight',
      offer_id: selectedOffer?.id || 'off-1',
      provider: selectedOffer?.provider || 'external_directory',
      customer_name: customerName,
      customer_email: customerEmail,
      customer_phone: customerPhone,
      item_title:
        selectedOffer?.serviceType === 'flight'
          ? `${selectedOffer.airline} ${selectedOffer.flight_number} (${trip?.origin || 'Origin'} -> ${trip?.destinationName || 'Destination'})`
          : `${selectedOffer.name} (${selectedOffer.room_type || 'Boutique Stay'})`,
      departure_or_checkin: trip?.startDate || defaultDates.startDate,
      arrival_or_checkout: trip?.endDate || defaultDates.endDate,
      passengers_or_guests: Number(trip?.travelers || 1),
      total_price_inr: price,
      agreed_terms: true,
      user_approved: true,
      booking_mode: revalidationData?.booking_mode || 'external_checkout',
      idempotency_key: idempotencyKey,
      redirect_url: selectedOffer?.booking_url || trip?.transport?.flight?.portalUrl || trip?.hotel?.portalUrl,
      payment_method: revalidationData?.booking_mode || 'external_checkout',
    };

    try {
      const resp = await fetch(`${backendUrl}/api/booking/create-order`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const result = await resp.json();
      if (!resp.ok || !result.success) {
        setBookingState('FAILED');
        setOrderResult(result);
        setErrorMsg(result.error || result.detail || `Order creation returned HTTP ${resp.status}.`);
        return;
      }

      setOrderResult(result);
      setBookingState(result.status); // SANDBOX_CONFIRMED, EXTERNAL_CHECKOUT, or CONFIRMED

      if (onBookingConfirmed) {
        onBookingConfirmed({
          serviceType: selectedOffer.serviceType,
          orderId: result.order_id,
          reference: result.supplier_reference,
          itemTitle: result.item_title,
          totalPrice: result.total_price_inr,
          status: result.status,
          bookingMode: result.booking_mode,
          isSandbox: result.is_sandbox,
          redirectUrl: result.redirect_url,
        });
      }
    } catch (err) {
      setBookingState('FAILED');
      setErrorMsg(`Booking failed: ${err.message}. No reservation or PNR was created.`);
    } finally {
      setLoading(false);
    }
  };

  const renderStatePill = () => {
    const colorMap = {
      SEARCHED: 'bg-slate-700/40 text-slate-300 border-slate-500/40',
      OFFER_SELECTED: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40',
      REVALIDATION_REQUIRED: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
      PENDING_USER_APPROVAL: 'bg-cyan-500/20 text-cyan-200 border-cyan-400/50',
      SANDBOX_CONFIRMED: 'bg-indigo-500/20 text-indigo-300 border-indigo-400/50',
      EXTERNAL_CHECKOUT: 'bg-blue-500/20 text-blue-300 border-blue-400/50',
      CONFIRMED: 'bg-emerald-500/20 text-emerald-300 border-emerald-400/50',
      FAILED: 'bg-rose-500/20 text-rose-300 border-rose-500/50',
      CANCELLED: 'bg-slate-600/30 text-slate-400 border-slate-500/40',
    };
    return (
      <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase border ${colorMap[bookingState] || colorMap.SEARCHED}`}>
        STATE: {bookingState}
      </span>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
      <div className="relative w-full max-w-3xl rounded-3xl bg-space-900 border border-white/20 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="p-6 border-b border-white/10 flex items-center justify-between bg-space-950/60">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-400/30 flex items-center justify-center text-cyan-400">
              {activeTab === 'flight' ? <Plane className="w-5 h-5" /> : <Hotel className="w-5 h-5" />}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-lg font-black text-white uppercase tracking-tight">Review & Confirm Booking</h3>
                {renderStatePill()}
              </div>
              <p className="text-xs text-slate-400 font-sans mt-0.5">
                {trip?.origin || 'Origin'} ➔ {trip?.destinationName || 'Destination'} • {trip?.travelers || 2} Travelers
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="w-9 h-9 rounded-full bg-white/5 hover:bg-white/15 border border-white/10 flex items-center justify-center text-slate-400 hover:text-white transition-all cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Combined Cost & Budget Bar */}
        <div className="px-6 py-3 bg-white/5 border-b border-white/10 flex flex-wrap items-center justify-between gap-3 text-[11px] font-mono">
          <span>
            Est. Combined Trip Bookings: <strong className="text-white">₹{combinedTotal.toLocaleString('en-IN')}</strong>
          </span>
          <span>
            User Budget: <strong className="text-cyan-300">₹{totalBudget.toLocaleString('en-IN')}</strong>
          </span>
          <span className={remainingBudget >= 0 ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
            {remainingBudget >= 0
              ? `Remaining Buffer: ₹${remainingBudget.toLocaleString('en-IN')}`
              : `Over Budget by: ₹${Math.abs(remainingBudget).toLocaleString('en-IN')}`}
          </span>
        </div>

        {/* Tabs in SEARCHED state */}
        {bookingState === 'SEARCHED' && (
          <div className="flex border-b border-white/10 bg-space-950/40 px-6 pt-3 gap-4">
            <button
              onClick={() => setActiveTab('flight')}
              className={`pb-3 text-xs font-mono font-bold uppercase tracking-wider flex items-center gap-2 border-b-2 cursor-pointer ${
                activeTab === 'flight' ? 'border-cyan-400 text-cyan-400' : 'border-transparent text-slate-400 hover:text-white'
              }`}
            >
              <Plane className="w-4 h-4" />
              <span>Flight Options ({flightOffers.length})</span>
            </button>
            <button
              onClick={() => setActiveTab('hotel')}
              className={`pb-3 text-xs font-mono font-bold uppercase tracking-wider flex items-center gap-2 border-b-2 cursor-pointer ${
                activeTab === 'hotel' ? 'border-cyan-400 text-cyan-400' : 'border-transparent text-slate-400 hover:text-white'
              }`}
            >
              <Hotel className="w-4 h-4" />
              <span>Hotel Discovery ({hotelOffers.length})</span>
            </button>
          </div>
        )}

        {/* Modal Body */}
        <div className="p-6 overflow-y-auto space-y-4 flex-1">
          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-500/20 border border-rose-500/40 text-rose-200 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
              <span>{errorMsg}</span>
            </div>
          )}

          {/* LIST: FLIGHTS */}
          {bookingState === 'SEARCHED' && activeTab === 'flight' && (
            <div className="space-y-3">
              {flightOffers.length === 0 ? (
                <div className="p-6 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 space-y-2">
                  <div className="font-bold uppercase">No Live Airline API Offers Retrieved</div>
                  <p>Configure Duffel or Amadeus credentials in backend `.env` for direct supplier offers, or use Google Flights / MakeMyTrip search redirects.</p>
                </div>
              ) : (
                flightOffers.map((f, idx) => (
                  <div key={f.id || idx} className="p-5 rounded-2xl bg-white/5 border border-white/10 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-bold text-white">{f.airline} • {f.flight_number}</span>
                          <span className={`px-2 py-0.5 rounded text-[9px] font-mono font-bold uppercase ${
                            f.is_live_api ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'
                          }`}>
                            {f.data_provenance || (f.is_live_api ? 'LIVE_API' : 'ESTIMATED_CORRIDOR')}
                          </span>
                        </div>
                        <div className="text-xs font-mono text-slate-400 mt-1">
                          {f.departure_time} ➔ {f.arrival_time} • {f.duration} • {f.baggage || 'Verify Baggage'}
                        </div>
                        {f.unavailable_reason && (
                          <div className="text-[11px] text-amber-300/90 mt-1">{f.unavailable_reason}</div>
                        )}
                      </div>
                      <div className="text-right">
                        <div className="text-xl font-black text-cyan-400 font-mono">
                          {Number(f.total_price_inr ?? f.price_inr ?? 0) > 0
                            ? `₹${Number(f.total_price_inr ?? f.price_inr).toLocaleString('en-IN')}`
                            : 'Unavailable'}
                        </div>
                        <div className="text-[10px] text-slate-400 font-mono">
                          {f.is_live_api
                            ? (f.price_is_total_all_passengers ? 'Live Total (All Pax)' : 'Live Quote')
                            : 'External Search Required'}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-end gap-2 pt-3 border-t border-white/10">
                      {f.booking_url && (
                        <a
                          href={f.booking_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white text-[11px] font-mono flex items-center gap-1"
                        >
                          <span>Search Provider Site</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                      <button
                        onClick={() => handleSelectAndRevalidate(f, 'flight')}
                        className="px-4 py-1.5 rounded-lg bg-cyan-400 hover:bg-cyan-300 text-black text-xs font-black uppercase font-mono cursor-pointer"
                      >
                        Select & Revalidate ➔
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* LIST: HOTELS */}
          {bookingState === 'SEARCHED' && activeTab === 'hotel' && (
            <div className="space-y-3">
              {hotelOffers.length === 0 ? (
                <div className="p-6 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200">
                  No hotel discovery properties available. Search directly via Booking.com or Google Hotels.
                </div>
              ) : (
                hotelOffers.map((h, idx) => (
                  <div key={h.id || idx} className="p-5 rounded-2xl bg-white/5 border border-white/10 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-bold text-white">{h.name}</span>
                          <span className={`px-2 py-0.5 rounded text-[9px] font-mono font-bold uppercase ${
                            h.is_live_rate ? 'bg-emerald-500/20 text-emerald-300' : 'bg-purple-500/20 text-purple-300'
                          }`}>
                            {h.is_live_rate ? 'LIVE_RATE' : 'GEOAPIFY_VERIFIED (Estimate)'}
                          </span>
                        </div>
                        <div className="text-xs text-slate-400 mt-0.5">{h.address}</div>
                      </div>
                      <div className="text-right">
                        <div className="text-xl font-black text-cyan-400 font-mono">₹{Number(h.nightly_price_inr).toLocaleString('en-IN')}</div>
                        <div className="text-[10px] text-slate-400 font-mono">{h.is_live_rate ? 'Live Rate / night' : 'Estimated Rate / night'}</div>
                      </div>
                    </div>

                    <div className="flex items-center justify-end gap-2 pt-3 border-t border-white/10">
                      {h.booking_url && (
                        <a
                          href={h.booking_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white text-[11px] font-mono flex items-center gap-1"
                        >
                          <span>Check Availability ↗</span>
                        </a>
                      )}
                      <button
                        onClick={() => handleSelectAndRevalidate(h, 'hotel')}
                        className="px-4 py-1.5 rounded-lg bg-cyan-400 hover:bg-cyan-300 text-black text-xs font-black uppercase font-mono cursor-pointer"
                      >
                        Select & Review Stay ➔
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* REVALIDATION LOADING */}
          {bookingState === 'REVALIDATION_REQUIRED' && loading && (
            <div className="py-14 text-center space-y-4">
              <RefreshCw className="w-10 h-10 text-cyan-400 animate-spin mx-auto" />
              <div className="text-base font-bold text-white">Revalidating Offer with Supplier Backend...</div>
              <p className="text-xs text-slate-400 font-mono max-w-md mx-auto">
                Checking live supplier availability, price changes, and required booking mode before requesting your approval.
              </p>
            </div>
          )}

          {/* PENDING USER APPROVAL */}
          {bookingState === 'PENDING_USER_APPROVAL' && selectedOffer && (
            <div className="space-y-5 animate-fade-in">
              <div className="p-4 rounded-2xl bg-cyan-500/10 border border-cyan-400/30 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="text-[11px] font-mono text-cyan-300 font-bold uppercase">
                    MODE: {(revalidationData?.booking_mode || 'external_checkout').toUpperCase()} • REVALIDATED
                  </div>
                  <div className="text-sm font-bold text-white mt-0.5">
                    {selectedOffer.serviceType === 'flight'
                      ? `${selectedOffer.airline} (${selectedOffer.flight_number})`
                      : selectedOffer.name}
                  </div>
                  <div className="text-[11px] text-slate-300 mt-1">{revalidationData?.message}</div>
                </div>
                <div className="text-right font-mono">
                  <div className="text-lg font-black text-cyan-400">
                    ₹
                    {selectedOffer.serviceType === 'flight'
                      ? Number((revalidationData?.current_price_inr || selectedOffer.price_inr) * (trip?.travelers || 1)).toLocaleString('en-IN')
                      : Number((revalidationData?.current_price_inr || selectedOffer.nightly_price_inr) * Math.max(1, (trip?.durationDays || 4) - 1)).toLocaleString('en-IN')}
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {revalidationData?.is_live_api ? 'Live Supplier Fare' : 'Estimated Budget Allocation'}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-mono text-slate-400 mb-1">Full Legal Name</label>
                  <div className="relative">
                    <User className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                    <input
                      type="text"
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                      className="w-full bg-white/5 border border-white/10 rounded-xl px-9 py-2.5 text-xs text-white"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-[11px] font-mono text-slate-400 mb-1">Email Address</label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                    <input
                      type="email"
                      value={customerEmail}
                      onChange={(e) => setCustomerEmail(e.target.value)}
                      className="w-full bg-white/5 border border-white/10 rounded-xl px-9 py-2.5 text-xs text-white"
                    />
                  </div>
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-[11px] font-mono text-slate-400 mb-1">Phone Number</label>
                  <div className="relative">
                    <Phone className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                    <input
                      type="tel"
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      className="w-full bg-white/5 border border-white/10 rounded-xl px-9 py-2.5 text-xs text-white"
                    />
                  </div>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-white/5 border border-white/10 space-y-2 text-xs font-mono">
                <div className="flex items-center gap-2 text-cyan-300 font-bold">
                  <ShieldCheck className="w-4 h-4" />
                  <span>Cancellation & Booking Mode Disclosure</span>
                </div>
                <p className="text-[11px] text-slate-300 font-sans">{revalidationData?.cancellation_policy}</p>
                <label className="flex items-start gap-2 pt-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={agreedTerms}
                    onChange={(e) => setAgreedTerms(e.target.checked)}
                    className="mt-0.5 rounded border-white/20 bg-white/10 text-cyan-400"
                  />
                  <span className="text-[11px] text-white font-sans">
                    I explicitly authorize submitting this{' '}
                    <strong>{(revalidationData?.booking_mode || 'external_checkout').toUpperCase()}</strong> request and understand that external/sandbox modes do not issue live commercial tickets unless confirmed by a production supplier.
                  </span>
                </label>
              </div>

              <div className="flex items-center justify-between pt-2">
                <button
                  onClick={() => setBookingState('SEARCHED')}
                  className="px-4 py-2 rounded-xl bg-white/5 hover:bg-white/15 text-slate-300 text-xs font-mono cursor-pointer"
                >
                  ← Back to Offers
                </button>
                <button
                  onClick={handleConfirmOrder}
                  disabled={loading}
                  className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-400 to-emerald-400 hover:from-cyan-300 hover:to-emerald-300 text-black text-xs font-black uppercase font-mono flex items-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <CreditCard className="w-4 h-4" />}
                  <span>
                    {revalidationData?.booking_mode === 'sandbox'
                      ? 'Submit Duffel Sandbox Order ➔'
                      : revalidationData?.booking_mode === 'production'
                      ? 'Confirm Production Booking ➔'
                      : 'Record & Open Provider Checkout ➔'}
                  </span>
                </button>
              </div>
            </div>
          )}

          {/* TERMINAL STATES: SANDBOX_CONFIRMED / EXTERNAL_CHECKOUT / CONFIRMED */}
          {(bookingState === 'SANDBOX_CONFIRMED' || bookingState === 'EXTERNAL_CHECKOUT' || bookingState === 'CONFIRMED') && orderResult && (
            <div className="py-6 text-center space-y-5 animate-fade-in">
              <div className={`w-16 h-16 rounded-full mx-auto flex items-center justify-center border ${
                bookingState === 'CONFIRMED'
                  ? 'bg-emerald-500/20 border-emerald-400/40 text-emerald-400'
                  : bookingState === 'SANDBOX_CONFIRMED'
                  ? 'bg-indigo-500/20 border-indigo-400/40 text-indigo-300'
                  : 'bg-blue-500/20 border-blue-400/40 text-blue-300'
              }`}>
                <CheckCircle className="w-8 h-8" />
              </div>

              <div className="space-y-1">
                <div className="text-xs font-mono font-bold uppercase tracking-widest text-cyan-300">
                  {bookingState === 'SANDBOX_CONFIRMED'
                    ? '✓ DUFFEL TEST SANDBOX ORDER CREATED (NOT A REAL TICKET)'
                    : bookingState === 'CONFIRMED'
                    ? '✓ LIVE SUPPLIER BOOKING CONFIRMED'
                    : '➔ APPROVED FOR OFFICIAL EXTERNAL CHECKOUT'}
                </div>
                <h4 className="text-xl font-black text-white uppercase">{orderResult.item_title}</h4>
                <p className="text-xs text-slate-300 max-w-lg mx-auto">{orderResult.summary}</p>
                <p className="text-xs text-slate-400 font-mono">
                  Order ID: <strong className="text-white">{orderResult.order_id}</strong>
                  {orderResult.supplier_reference && (
                    <> • Supplier Ref: <strong className="text-cyan-300">{orderResult.supplier_reference}</strong></>
                  )}
                </p>
              </div>

              {orderResult.redirect_url && (
                <a
                  href={orderResult.redirect_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-blue-500 to-cyan-500 text-white text-xs font-black uppercase tracking-wider"
                >
                  <span>Complete Purchase on Provider Site</span>
                  <ExternalLink className="w-4 h-4" />
                </a>
              )}

              <div>
                <button
                  onClick={onClose}
                  className="px-6 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-mono font-bold uppercase cursor-pointer"
                >
                  Return to Trip Dashboard
                </button>
              </div>
            </div>
          )}

          {/* FAILED STATE */}
          {bookingState === 'FAILED' && (
            <div className="py-10 text-center space-y-5">
              <AlertTriangle className="w-12 h-12 text-rose-400 mx-auto" />
              <div className="text-lg font-black text-white uppercase">Booking / Revalidation Failed</div>
              <p className="text-xs text-rose-200 max-w-md mx-auto font-mono">{errorMsg}</p>
              <div className="flex items-center justify-center gap-3">
                <button
                  onClick={() => {
                    setErrorMsg('');
                    setBookingState('SEARCHED');
                  }}
                  className="px-5 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-mono font-bold uppercase cursor-pointer"
                >
                  ← Select Different Offer
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
