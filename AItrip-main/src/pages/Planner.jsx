import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import {
  Sparkles,
  ArrowRight,
  Compass,
  Calendar,
  DollarSign,
  Users,
  Sliders,
  MessageSquare,
  MapPin,
  Navigation,
  Sun,
  Plane,
  Hotel,
  AlertTriangle,
  Wand2,
  CheckCircle2,
  Mic,
  MicOff,
} from 'lucide-react';
import { resolveLocation } from '../services/locationResolverService.js';
import { getDefaultTravelDates, validateTravelDates } from '../utils/dateUtils.js';

export function PlannerPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();

  const passedDestItem = location.state?.destinationItem;
  const initialDestQuery = searchParams.get('destination') || (passedDestItem ? passedDestItem.name : 'Bengaluru');

  const [origin, setOrigin] = useState(searchParams.get('origin') || 'Hyderabad');
  const [destinationInput, setDestinationInput] = useState(
    passedDestItem
      ? `${passedDestItem.name}${passedDestItem.country ? ', ' + passedDestItem.country : ''}`
      : initialDestQuery
  );
  const [resolvedDest, setResolvedDest] = useState(passedDestItem || null);
  const [isResolving, setIsResolving] = useState(false);

  const defaultDates = getDefaultTravelDates();
  const [startDate, setStartDate] = useState(searchParams.get('startDate') || defaultDates.startDate);
  const [endDate, setEndDate] = useState(searchParams.get('endDate') || defaultDates.endDate);
  const minDate = defaultDates.minDate;
  const [validationError, setValidationError] = useState('');

  const [days, setDays] = useState(5);
  const [travelers, setTravelers] = useState(2);
  const [budget, setBudget] = useState(40000);
  const [budgetTier, setBudgetTier] = useState('Comfort (Curated Boutique)');
  const [travelStyle, setTravelStyle] = useState('Bespoke Cultural & Scenic Discovery');
  const [pace, setPace] = useState('Moderate (Balanced Exploration)');
  const [userPrompt, setUserPrompt] = useState(
    `Plan a memorable journey to ${initialDestQuery} with scenic highlights, cultural landmarks, authentic regional cuisine, and verified boutique stays.`
  );
  const [extractedNotice, setExtractedNotice] = useState('');
  const [isListeningVoice, setIsListeningVoice] = useState(false);
  const [voiceError, setVoiceError] = useState('');

  const handleVoiceInput = () => {
    setVoiceError('');
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceError('Browser speech recognition unavailable here; type your travel request below.');
      return;
    }
    try {
      const recognition = new SpeechRec();
      recognition.lang = 'en-IN';
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;
      setIsListeningVoice(true);
      recognition.onresult = (event) => {
        const transcript = event?.results?.[0]?.[0]?.transcript || '';
        if (transcript) {
          setUserPrompt(transcript);
          parseNaturalLanguagePrompt(transcript);
        }
        setIsListeningVoice(false);
      };
      recognition.onerror = (ev) => {
        setIsListeningVoice(false);
        setVoiceError(`Voice input blocked/unavailable (${ev?.error || 'permission denied'}). Use text input.`);
      };
      recognition.onend = () => setIsListeningVoice(false);
      recognition.start();
    } catch (err) {
      setIsListeningVoice(false);
      setVoiceError(`Voice input error: ${err.message}`);
    }
  };

  const parseNaturalLanguagePrompt = (textToParse = userPrompt) => {
    const text = textToParse || '';
    if (!text.trim()) return;

    let detectedOrigin = null;
    let detectedDest = null;
    let detectedDays = null;
    let detectedTravelers = null;
    let detectedTier = null;

    // 1. Detect duration (e.g. "4 days", "4-day", "3-day trip", "a week", "5 days")
    const daysMatch = text.match(/(\d+)\s*[- ]?(?:day|days|night|nights)/i);
    if (daysMatch) {
      const parsedDays = parseInt(daysMatch[1], 10);
      if (parsedDays >= 1 && parsedDays <= 14) {
        detectedDays = parsedDays;
      }
    } else if (/weekend/i.test(text)) {
      detectedDays = 3;
    } else if (/two weeks|fortnight/i.test(text)) {
      detectedDays = 14;
    } else if (/week/i.test(text)) {
      detectedDays = 7;
    }

    // 2. Detect travelers (e.g. "3 people", "3 travelers", "for 4", "family of 4", "solo", "couple")
    const travMatch = text.match(/(\d+)\s*(?:people|travelers|passengers|persons|adults|friends)/i);
    if (travMatch) {
      detectedTravelers = parseInt(travMatch[1], 10);
    } else if (/solo/i.test(text)) {
      detectedTravelers = 1;
    } else if (/couple|partner|with my wife|with my husband/i.test(text)) {
      detectedTravelers = 2;
    } else {
      const forMatch = text.match(/for\s+(\d+)(?!\s*day|\s*night|\s*₹|\s*\$)/i);
      if (forMatch) {
        detectedTravelers = parseInt(forMatch[1], 10);
      }
    }

    // 3. Detect origin (e.g. "from Hyderabad", "departing Mumbai")
    const originMatch = text.match(/(?:from|departing|departing from|leaving from|out of)\s+([A-Za-z\s]+?)(?=\s+(?:to|for|with|in|under|on)|$|,|\.)/i);
    if (originMatch && originMatch[1]) {
      const o = originMatch[1].trim();
      if (o.length > 2 && !['a', 'the', 'my', 'our'].includes(o.toLowerCase())) {
        detectedOrigin = o;
      }
    }

    // 4. Detect destination (e.g. "to Goa", "trip to Paris", "explore Araku Valley", "Goa trip")
    const destMatch = text.match(/(?:to|visit|visiting|explore|exploring)\s+([A-Za-z\s]+?)(?=\s+(?:from|for|with|under|in \d|on)|$|,|\.)/i);
    if (destMatch && destMatch[1]) {
      const d = destMatch[1].trim();
      if (d.length > 2 && !['a', 'the', 'my', 'our'].includes(d.toLowerCase())) {
        detectedDest = d;
      }
    } else {
      const tripMatch = text.match(/([A-Za-z\s]+?)\s+(?:trip|vacation|getaway|expedition|tour)/i);
      if (tripMatch && tripMatch[1]) {
        const d = tripMatch[1].trim().replace(/^(plan|a|an|the|\d+[- ]day)\s+/i, '');
        if (d.length > 2 && !['road', 'weekend', 'summer', 'family', 'budget'].includes(d.toLowerCase())) {
          detectedDest = d;
        }
      }
    }

    // 5. Detect budget tier & exact numeric budget (e.g. "under ₹40,000" or "budget 25000")
    const budgetNumMatch = text.match(/(?:under|budget|max|within|rs\.?|inr|₹)\s*₹?\s*([\d,]{4,7})/i);
    if (budgetNumMatch && budgetNumMatch[1]) {
      const parsedBudget = parseInt(budgetNumMatch[1].replace(/,/g, ''), 10);
      if (parsedBudget >= 3000) {
        setBudget(parsedBudget);
        applied.push(`Budget: ₹${parsedBudget.toLocaleString('en-IN')}`);
      }
    }
    if (/luxury|5-star|premium|heritage/i.test(text)) {
      detectedTier = 'Ultra Luxury Heritage';
    } else if (/budget|backpacker|hostel|cheap|affordable|under ₹?1[0-5],?000/i.test(text)) {
      detectedTier = 'Backpacker / Value';
    } else if (/comfort|boutique/i.test(text)) {
      detectedTier = 'Comfort (Curated Boutique)';
    }

    const applied = [];
    if (detectedOrigin) {
      setOrigin(detectedOrigin);
      applied.push(`Origin: ${detectedOrigin}`);
    }
    if (detectedDest) {
      setDestinationInput(detectedDest);
      setIsResolving(true);
      resolveLocation(detectedDest)
        .then((res) => {
          if (res) setResolvedDest(res);
        })
        .finally(() => setIsResolving(false));
      applied.push(`Destination: ${detectedDest}`);
    }
    if (detectedDays) {
      setDays(detectedDays);
      applied.push(`Duration: ${detectedDays} Days`);
    }
    if (detectedTravelers) {
      setTravelers(detectedTravelers);
      applied.push(`Travelers: ${detectedTravelers}`);
    }
    if (detectedTier) {
      setBudgetTier(detectedTier);
      applied.push(`Tier: ${detectedTier}`);
    }

    if (applied.length > 0) {
      setExtractedNotice(`Auto-Detected: ${applied.join(' • ')}`);
      setTimeout(() => setExtractedNotice(''), 7000);
    } else {
      setExtractedNotice('No new parameters detected; current fields kept.');
      setTimeout(() => setExtractedNotice(''), 4000);
    }
  };

  // Review 1 Scope Agents
  const review1Agents = [
    {
      id: 'weather',
      name: 'WEATHER AGENT',
      icon: Sun,
      color: 'text-amber-400',
      badgeBg: 'bg-amber-500/10 border-amber-400/30 text-amber-300',
      description: 'Fetches weather information for the destination and travel dates.',
    },
    {
      id: 'transport',
      name: 'TRANSPORT AGENT',
      icon: Plane,
      color: 'text-cyan-400',
      badgeBg: 'bg-cyan-500/10 border-cyan-400/30 text-cyan-300',
      description: 'Handles flight search and transport booking for the trip.',
    },
    {
      id: 'hotel',
      name: 'HOTEL & STAY AGENT',
      icon: Hotel,
      color: 'text-purple-400',
      badgeBg: 'bg-purple-500/10 border-purple-400/30 text-purple-300',
      description: 'Finds accommodation and handles hotel booking for the trip.',
    },
  ];

  // Resolve location coordinates dynamically if not already provided
  useEffect(() => {
    if (passedDestItem) {
      setResolvedDest(passedDestItem);
      return;
    }

    let isMounted = true;
    setIsResolving(true);
    resolveLocation(initialDestQuery)
      .then((res) => {
        if (isMounted) {
          if (res) {
            setResolvedDest(res);
            setUserPrompt(
              `Plan an immersive ${days}-day trip to ${res.name}, ${res.country} focusing on scenic viewpoints, authentic local dining, and boutique accommodation.`
            );
          }
          setIsResolving(false);
        }
      })
      .catch(() => {
        if (isMounted) setIsResolving(false);
      });

    return () => {
      isMounted = false;
    };
  }, [initialDestQuery]);

  const handleDestinationBlur = async () => {
    if (!destinationInput.trim()) return;
    setIsResolving(true);
    try {
      const res = await resolveLocation(destinationInput.trim());
      if (res) {
        setResolvedDest(res);
      }
    } catch (e) {
      console.warn('Location resolution warning:', e);
    } finally {
      setIsResolving(false);
    }
  };

  const isAutoStart = searchParams.get('autoStart') === 'true';

  const handleLaunchOrchestration = async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    setValidationError('');

    const cleanOrigin = origin.trim();
    if (!cleanOrigin) {
      setValidationError('Please enter a departure origin.');
      return;
    }

    const cleanDest = destinationInput.trim();
    if (!cleanDest) {
      setValidationError('Please enter a destination.');
      return;
    }

    if (cleanOrigin.toLowerCase() === cleanDest.toLowerCase()) {
      setValidationError('Departure origin and destination cannot be the same location.');
      return;
    }

    if (Number(travelers) <= 0) {
      setValidationError('Travelers must be at least 1.');
      return;
    }

    const dateVal = validateTravelDates(startDate, endDate);
    if (!dateVal.valid) {
      setValidationError(dateVal.error);
      return;
    }

    // Geocoding validation
    let activeDest = resolvedDest;
    if (!activeDest || (activeDest.name.toLowerCase() !== cleanDest.toLowerCase() && !cleanDest.toLowerCase().includes(activeDest.name.toLowerCase()))) {
      setIsResolving(true);
      try {
        activeDest = await resolveLocation(cleanDest);
        if (activeDest) {
          setResolvedDest(activeDest);
        }
      } catch (err) {
        console.warn('Geocoding error:', err);
      } finally {
        setIsResolving(false);
      }
    }

    if (!activeDest) {
      setValidationError('Unable to identify this destination. Please enter a more specific location.');
      return;
    }

    let computedDays = days;
    if (startDate && endDate) {
      const diffTime = Math.abs(new Date(endDate) - new Date(startDate));
      const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24)) + 1;
      if (diffDays >= 1) computedDays = diffDays;
    }

    const destName = activeDest.name;
    const destCountry = activeDest.country || 'Global';
    const lat = Number(activeDest.latitude ?? activeDest.lat) || 20.0;
    const lng = Number(activeDest.longitude ?? activeDest.lng) || 78.0;

    navigate('/generate', {
      state: {
        origin: cleanOrigin,
        destination: {
          name: destName,
          country: destCountry,
          region: activeDest.region,
          latitude: lat,
          longitude: lng,
          type: activeDest.type || 'city',
          image: activeDest.image,
          shortDescription: activeDest.shortDescription || activeDest.description,
        },
        days: computedDays,
        startDate,
        endDate,
        travelers: Number(travelers),
        budget: Number(budget) || 40000,
        budgetTier,
        travelStyle,
        pace,
        userPrompt,
      },
    });
  };

  // If autoStart is requested from globe or direct link, automatically launch orchestration
  useEffect(() => {
    if (isAutoStart && resolvedDest && !isResolving) {
      const timer = setTimeout(() => {
        handleLaunchOrchestration();
      }, 300);
      return () => clearTimeout(timer);
    }
  }, [isAutoStart, resolvedDest, isResolving]);

  return (
    <div className="min-h-screen bg-space-950 font-sans py-12">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 space-y-10">
        {/* Planner Header */}
        <div className="text-center space-y-3">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-cyan-500/10 border border-cyan-400/30 text-cyan-300 text-xs font-bold tracking-[0.25em] uppercase font-mono">
            <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
            <span>AI PLANNER</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-black text-white uppercase tracking-tight font-sans">
            PLAN YOUR NEXT JOURNEY
          </h1>
          <p className="text-slate-300 text-sm sm:text-base max-w-xl mx-auto leading-relaxed">
            AITrip uses specialized AI agents to analyze weather forecasts, route transport connections, and curate boutique stays for your trip.
          </p>
        </div>

        {/* REVIEW 1 AGENTS SECTION */}
        <div className="space-y-4">
          <div className="text-xs font-mono font-bold uppercase tracking-widest text-cyan-400 flex items-center justify-center gap-2">
            <Compass className="w-4 h-4 text-cyan-400" />
            <span>REVIEW 1 AGENTS</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {review1Agents.map((agent) => {
              const IconComp = agent.icon;
              return (
                <div
                  key={agent.id}
                  className="p-5 rounded-3xl bg-space-900/80 border border-white/12 backdrop-blur-xl shadow-xl space-y-3 flex flex-col justify-between hover:border-white/30 transition-all"
                >
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <div className={`w-10 h-10 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center ${agent.color}`}>
                        <IconComp className="w-5 h-5" />
                      </div>
                      <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold uppercase border ${agent.badgeBg}`}>
                        AVAILABLE
                      </span>
                    </div>

                    <div>
                      <h3 className="text-sm font-black text-white uppercase tracking-wider font-sans">
                        {agent.name}
                      </h3>
                      <p className="text-xs text-slate-300 leading-relaxed font-sans mt-1">
                        {agent.description}
                      </p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* AI Planning Form Container */}
        <div className="space-y-4 pt-2">
          <div className="text-xs font-mono font-bold uppercase tracking-widest text-slate-400 text-center">
            PLAN YOUR TRIP
          </div>

          <form
            onSubmit={handleLaunchOrchestration}
            className="p-6 sm:p-10 rounded-3xl bg-space-900/80 border border-white/15 backdrop-blur-xl shadow-2xl space-y-8"
          >
            {/* Main Conversational Input */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-bold tracking-widest text-cyan-400 uppercase font-mono flex items-center gap-2">
                  <MessageSquare className="w-4 h-4" />
                  <span>DESCRIBE YOUR IDEAL TRIP VISION</span>
                </label>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleVoiceInput}
                    className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-[11px] font-mono font-bold transition-all cursor-pointer ${
                      isListeningVoice
                        ? 'bg-rose-500/20 border-rose-400 text-rose-300 animate-pulse'
                        : 'bg-white/5 border-white/15 text-slate-300 hover:text-white hover:border-white/30'
                    }`}
                    title="Speak your travel request using browser Web Speech API"
                  >
                    {isListeningVoice ? <MicOff className="w-3.5 h-3.5 text-rose-400" /> : <Mic className="w-3.5 h-3.5 text-cyan-400" />}
                    <span>{isListeningVoice ? 'Listening...' : 'Voice Input'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => parseNaturalLanguagePrompt(userPrompt)}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-cyan-500/15 border border-cyan-400/40 text-cyan-300 hover:bg-cyan-500/25 hover:border-cyan-300 text-[11px] font-mono font-bold transition-all cursor-pointer shadow-sm"
                    title="Extract destination, origin, duration, and traveler count from your prompt"
                  >
                    <Wand2 className="w-3.5 h-3.5 text-cyan-400" />
                    <span>Auto-Detect Parameters</span>
                  </button>
                </div>
              </div>
              {voiceError && (
                <div className="text-[11px] font-mono text-amber-300">{voiceError}</div>
              )}
              <textarea
                rows={3}
                value={userPrompt}
                onChange={(e) => setUserPrompt(e.target.value)}
                placeholder="e.g. Plan a 4-day Goa trip from Hyderabad for 3 people under ₹25,000..."
                className="w-full bg-space-950/80 border border-white/15 rounded-2xl p-4 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-400 font-sans shadow-inner leading-relaxed"
                required
              />
              {extractedNotice && (
                <div className="p-2.5 rounded-xl bg-cyan-950/60 border border-cyan-400/30 text-cyan-200 text-xs font-mono flex items-center gap-2 animate-fadeIn">
                  <CheckCircle2 className="w-4 h-4 text-cyan-400 shrink-0" />
                  <span>{extractedNotice}</span>
                </div>
              )}
            </div>

            {/* Grid of Key Parameters */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
              {/* Origin */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Compass className="w-3.5 h-3.5 text-cyan-400" />
                  <span>DEPARTURE ORIGIN</span>
                </label>
                <input
                  type="text"
                  value={origin}
                  onChange={(e) => setOrigin(e.target.value)}
                  placeholder="e.g. Hyderabad, Mumbai, Delhi, London..."
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400"
                  required
                />
              </div>

              {/* Destination */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5 text-cyan-400" />
                    <span>PRIMARY DESTINATION</span>
                  </span>
                  {isResolving && <span className="text-cyan-400 text-[10px] animate-pulse">Resolving GIS...</span>}
                </label>
                <input
                  type="text"
                  value={destinationInput}
                  onChange={(e) => setDestinationInput(e.target.value)}
                  onBlur={handleDestinationBlur}
                  placeholder="e.g. Bengaluru, Munnar, Paris, Goa..."
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400"
                  required
                />

                {/* Geographic Verification Badge */}
                {resolvedDest && (
                  <div className="pt-1 flex items-center gap-2 text-[10px] font-mono text-cyan-300">
                    <Navigation className="w-3 h-3 text-cyan-400" />
                    <span>
                      Verified: {resolvedDest.name}, {resolvedDest.country} (
                      {Number(resolvedDest.latitude || resolvedDest.lat || 0).toFixed(2)}°N,{' '}
                      {Number(resolvedDest.longitude || resolvedDest.lng || 0).toFixed(2)}°E)
                    </span>
                  </div>
                )}
              </div>

              {/* Duration Days */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Calendar className="w-3.5 h-3.5 text-cyan-400" />
                  <span>DURATION (DAYS)</span>
                </label>
                <select
                  value={days}
                  onChange={(e) => setDays(Number(e.target.value))}
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400 cursor-pointer"
                >
                  <option value={1}>1 Day (Express Layover)</option>
                  <option value={2}>2 Days (Quick Getaway)</option>
                  <option value={3}>3 Days (Weekend Escape)</option>
                  <option value={4}>4 Days (Standard Trip)</option>
                  <option value={5}>5 Days (Extended Tour)</option>
                  <option value={6}>6 Days (Deep Immersion)</option>
                  <option value={7}>7 Days (Full Week)</option>
                  <option value={10}>10 Days (Grand Odyssey)</option>
                  <option value={14}>14 Days (Two Weeks)</option>
                </select>
              </div>

              {/* Travelers */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Users className="w-3.5 h-3.5 text-cyan-400" />
                  <span>TRAVELERS</span>
                </label>
                <select
                  value={travelers}
                  onChange={(e) => setTravelers(Number(e.target.value))}
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400 cursor-pointer"
                >
                  <option value={1}>1 Solo Explorer</option>
                  <option value={2}>2 Couple / Travel Partners</option>
                  <option value={3}>3 Travelers (Small Group)</option>
                  <option value={4}>4 Family / Small Group</option>
                  <option value={5}>5 Travelers (Group)</option>
                  <option value={6}>6 Friends Expedition</option>
                  <option value={8}>8 Large Group</option>
                </select>
              </div>

              {/* Budget Tier & Total Budget */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <DollarSign className="w-3.5 h-3.5 text-cyan-400" />
                  <span>TOTAL TRIP BUDGET (₹ INR)</span>
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    min="2000"
                    step="1000"
                    value={budget}
                    onChange={(e) => setBudget(Number(e.target.value))}
                    className="w-full bg-space-950 border border-white/15 rounded-xl px-3 py-3 text-sm text-white font-mono focus:outline-none focus:border-cyan-400"
                    required
                  />
                  <select
                    value={budgetTier}
                    onChange={(e) => setBudgetTier(e.target.value)}
                    className="w-full bg-space-950 border border-white/15 rounded-xl px-3 py-3 text-xs text-white font-sans focus:outline-none focus:border-cyan-400 cursor-pointer"
                  >
                    <option value="Comfort (Curated Boutique)">Comfort Boutique</option>
                    <option value="Backpacker / Value">Value Explorer</option>
                    <option value="Ultra Luxury Heritage">Ultra Luxury</option>
                  </select>
                </div>
              </div>

              {/* Travel Pace */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Sliders className="w-3.5 h-3.5 text-cyan-400" />
                  <span>TRAVEL PACE</span>
                </label>
                <select
                  value={pace}
                  onChange={(e) => setPace(e.target.value)}
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400 cursor-pointer"
                >
                  <option value="Moderate (Balanced Exploration)">Moderate (Balanced)</option>
                  <option value="Slow & Relaxed">Slow Pace</option>
                  <option value="Intense / Action-Packed">Action-Packed</option>
                </select>
              </div>

              {/* Departure Date */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Calendar className="w-3.5 h-3.5 text-cyan-400" />
                  <span>DEPARTURE DATE</span>
                </label>
                <input
                  type="date"
                  min={minDate}
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400"
                  required
                />
              </div>

              {/* Return Date */}
              <div className="space-y-1.5">
                <label className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Calendar className="w-3.5 h-3.5 text-cyan-400" />
                  <span>RETURN DATE</span>
                </label>
                <input
                  type="date"
                  min={startDate || minDate}
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="w-full bg-space-950 border border-white/15 rounded-xl px-4 py-3 text-sm text-white font-sans focus:outline-none focus:border-cyan-400"
                  required
                />
              </div>
            </div>

            {/* Validation Error Alert Banner */}
            {validationError && (
              <div className="p-4 rounded-2xl bg-rose-500/15 border border-rose-500/40 text-rose-300 text-xs sm:text-sm font-medium flex items-center gap-3 animate-shake">
                <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
                <span>{validationError}</span>
              </div>
            )}

            {/* Submit Button */}
            <button
              type="submit"
              className="w-full py-4 rounded-full bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white text-xs sm:text-sm font-black tracking-widest uppercase transition-all shadow-glow-cyan hover:scale-[1.01] flex items-center justify-center gap-3 cursor-pointer"
            >
              <Sparkles className="w-4 h-4" />
              <span>PLAN MY TRIP</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

