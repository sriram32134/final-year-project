import { DESTINATIONS_DATA } from '../data/destinations.js';
import { INITIAL_NOTIFICATIONS } from '../data/notifications.js';
import { TRAVELER_MEMORY } from '../data/memory.js';
import { submitTripReplan } from './locationResolverService.js';

// Load initial trips from localStorage or fallback to defaults
// Load saved user trips from localStorage or start empty
function loadSavedTrips() {
  try {
    const raw = localStorage.getItem('aitrip_user_trips');
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        return parsed;
      }
    }
  } catch (e) {
    console.warn('Unable to load trips from localStorage:', e);
  }
  return [];
}

function persistTrips(updated) {
  try {
    localStorage.setItem('aitrip_user_trips', JSON.stringify(updated));
  } catch (e) {
    console.warn('Unable to persist trips to localStorage:', e);
  }
}

let trips = loadSavedTrips();
let notifications = [...INITIAL_NOTIFICATIONS];
let travelerMemory = { ...TRAVELER_MEMORY };

// ==========================================
// Destination Service
// ==========================================
export const destinationService = {
  async getAllDestinations() {
    return Promise.resolve([...DESTINATIONS_DATA]);
  },

  async getDestinationById(id) {
    const dest = DESTINATIONS_DATA.find((d) => d.id === id);
    return Promise.resolve(dest || null);
  },

  async searchDestinations(query, category = 'all') {
    const q = (query || '').toLowerCase().trim();
    return DESTINATIONS_DATA.filter((dest) => {
      const matchesQuery =
        !q ||
        dest?.name?.toLowerCase().includes(q) ||
        dest?.country?.toLowerCase().includes(q) ||
        (Array.isArray(dest?.tags) && dest.tags.some((t) => t?.toLowerCase().includes(q))) ||
        dest?.shortDescription?.toLowerCase().includes(q);

      const matchesCat =
        category === 'all' ||
        (dest?.category && dest.category.toLowerCase() === category.toLowerCase()) ||
        (dest?.travelStyle && dest.travelStyle.toLowerCase().includes(category.toLowerCase()));

      return matchesQuery && matchesCat;
    });
  },
};

// ==========================================
// Trip Service
// ==========================================
const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000';

function _mapRemoteTripToClient(target, fallbackId = null) {
  const destName = target.destination?.name || 'Destination';
  const destCountry = target.destination?.country || 'Global';
  const tr = target.transportRecommendation || {};
  const hr = target.hotelRecommendation || {};
  return {
    id: target.tripId || fallbackId,
    title: `${destName} Multi-Agent Expedition`,
    origin: target.origin?.name || tr.origin || 'Hyderabad',
    destinationName: `${destName}, ${destCountry}`,
    coverImage:
      target.destination?.image ||
      'https://images.unsplash.com/photo-1512343879784-a960bf40e7f2?auto=format&fit=crop&w=1600&q=80',
    startDate: target.startDate || tr.departureDate,
    endDate: target.endDate || tr.returnDate,
    durationDays: target.durationDays || 4,
    travelers: target.travelers || 2,
    tripStyle: 'Bespoke Curated Travel',
    status: target.status || 'completed',
    summary: target.summary || `Autonomous itinerary exploring ${destName}.`,
    budget: {
      total: target.estimatedBudget?.userBudget || target.estimatedBudget?.totalEstimated || 30000,
      totalEstimated: target.estimatedBudget?.totalEstimated || 0,
      confirmedCostTotal: target.estimatedBudget?.confirmed_cost_total ?? 0,
      estimatedCostTotal: target.estimatedBudget?.estimated_cost_total ?? 0,
      unknownCostCategories: target.estimatedBudget?.unknown_cost_categories || [],
      remainingBudget: target.estimatedBudget?.remaining_budget ?? 0,
      budgetConfidence: target.estimatedBudget?.budget_confidence || 'PARTIAL',
      alternatives: target.estimatedBudget?.alternatives || [],
      breakdown: target.estimatedBudget || {},
    },
    weather: target.weatherOverview || {},
    transport: {
      mode: tr.primaryMode || 'Flight / Air Corridor',
      transitTime: tr.transitTime || tr.duration || 'Unavailable',
      alternativeTransport: target.alternativeTransport || [],
      flight: {
        airline: tr.airline || tr.provider || 'External Flight Search',
        flightNumber: tr.flightNumber || 'UNAVAILABLE',
        origin: target.origin?.name || tr.origin || 'Hyderabad',
        destination: destName,
        departureDate: target.startDate || tr.departureDate,
        departureAirport: tr.departureAirport || `${target.origin?.name || 'Hyderabad'} Gateway`,
        arrivalAirport: tr.arrivalAirport || `${destName} Terminal`,
        departureTime: tr.departureTime || 'Unavailable',
        arrivalTime: tr.arrivalTime || 'Unavailable',
        duration: tr.duration || tr.transitTime || 'Unavailable',
        aircraft: tr.aircraft,
        stops: tr.stops ?? 0,
        layovers: tr.layovers || [],
        segments: tr.segments || [],
        emissionsKg: tr.emissionsKg || null,
        selectionReason: tr.selectionReason || null,
        retrievedAt: tr.retrievedAt || null,
        status: tr.bookingStatus || 'EXTERNAL_CHECKOUT',
        bookingReference: tr.bookingReference || null,
        bookingMode: tr.bookingMode || 'external_checkout',
        pnr: tr.bookingReference || null,
        isLiveApi: Boolean(tr.isLiveApi),
        dataQuality: tr.dataQuality || 'UNAVAILABLE_EXTERNAL_SEARCH',
        unavailableReason: tr.unavailableReason,
        pricePerPerson: tr.estimatedCostPerPerson ?? 0,
        estimatedCostPerPerson: tr.estimatedCostPerPerson ?? 0,
        totalFlightPriceINR: tr.totalFlightPriceINR ?? 0,
        portalUrl: tr.portalUrl,
        bookingRedirects: tr.bookingRedirects || [],
        flightOffers: target.flightOffers || [],
      },
    },
    hotel: {
      ...hr,
      hotelOffers: target.hotelOffers || hr.hotelOffers || [],
    },
    days: target.itinerary || [],
    packingList: target.packingChecklist || [],
    emergencyContacts: Array.isArray(target.safetyAdvisories?.emergencyContacts)
      ? target.safetyAdvisories.emergencyContacts
      : [
          { role: 'Police Emergency', number: target.safetyAdvisories?.emergencyContacts?.police || '112 / 100' },
          { role: 'Medical & Ambulance', number: target.safetyAdvisories?.emergencyContacts?.ambulance || '108 / 102' },
          { role: 'National Tourist Helpline', number: target.safetyAdvisories?.emergencyContacts?.touristHelpline || '1363' },
        ],
    agentEvents: target.agentEvents || [],
    conflictsDetected: target.conflictsDetected || [],
    optimizationsApplied: target.optimizationsApplied || [],
    routeMetrics: target.routeMetrics || null,
    monitoringStatus: target.monitoringStatus || null,
    groupBalance: target.groupBalance || null,
    providerAvailability: target.providerAvailability || null,
    replanHistory: target.replanHistory || [],
  };
}

export const tripService = {
  async getAllTrips() {
    try {
      const res = await fetch(`${BACKEND_URL}/api/trips`);
      if (res.ok) {
        const remoteList = await res.json();
        if (Array.isArray(remoteList) && remoteList.length > 0) {
          const mappedRemote = remoteList.map((target) => _mapRemoteTripToClient(target));
          const localIds = new Set(trips.map((t) => t.id));
          const combined = [...trips, ...mappedRemote.filter((t) => !localIds.has(t.id))];
          const seenIds = new Set();
          return combined.filter((t) => {
            if (!t || !t.id || seenIds.has(t.id)) return false;
            seenIds.add(t.id);
            return true;
          });
        }
      }
    } catch (e) {
      console.warn('Unable to sync remote trips:', e);
    }
    return Promise.resolve([...trips]);
  },

  async getTripById(id) {
    if (!id) return null;
    let trip = trips.find((t) => t.id === id);
    if (!trip) {
      try {
        const res = await fetch(`${BACKEND_URL}/api/trips/${id}`);
        if (res.ok) {
          const remote = await res.json();
          const target = remote.trip || (remote.tripId ? remote : null);
          if (target) {
            trip = _mapRemoteTripToClient(target, id);
            trips.unshift(trip);
            persistTrips(trips);
          }
        }
      } catch (e) {
        console.warn('Backend trip fetch fallback:', e);
      }
    }
    return trip || null;
  },

  async createTrip(tripData) {
    const newTrip = {
      ...tripData,
      id: tripData.id || `trip-${Date.now()}`,
      status: tripData.status || 'Confirmed',
    };
    trips = [newTrip, ...trips.filter((t) => t.id !== newTrip.id)];
    persistTrips(trips);
    return Promise.resolve(newTrip);
  },

  async updateTrip(id, updates) {
    trips = trips.map((t) => (t.id === id ? { ...t, ...updates } : t));
    persistTrips(trips);
    return Promise.resolve(trips.find((t) => t.id === id));
  },

  /**
   * Universal Dynamic Replanning:
   * Dispatches condition change (flight delay, weather storm, attraction closure, budget cut)
   * to the LangGraph AI multi-agent replanner and applies adaptations.
   */
  async applyReplan(tripId, conditionChange = 'Flight delayed by 3 hours', disruptionType = 'flight_delay') {
    const targetTrip = trips.find((t) => t.id === tripId) || trips[0];
    if (!targetTrip) return null;

    try {
      const replanResult = await submitTripReplan({
        tripId,
        conditionChange,
        disruptionType,
        severity: 'medium',
        currentTrip: targetTrip,
      });

      if (replanResult && replanResult.updatedItinerary) {
        trips = trips.map((t) => {
          if (t.id === tripId) {
            return {
              ...t,
              days: replanResult.updatedItinerary,
              replanHistory: [
                ...(t.replanHistory || []),
                {
                  timestamp: new Date().toISOString(),
                  condition: conditionChange,
                  summary: replanResult.replanSummary,
                  adaptations: replanResult.adaptationsApplied,
                },
              ],
            };
          }
          return t;
        });
        persistTrips(trips);
        return trips.find((t) => t.id === tripId);
      }
    } catch (err) {
      console.warn('Replan invocation failed, falling back to local shift:', err);
    }

    // Local resilient replan shift
    trips = trips.map((t) => {
      if (t.id === tripId) {
        const updatedDays = [...(t.days || [])];
        if (updatedDays[0]) {
          const day1 = { ...updatedDays[0] };
          day1.activities = (day1.activities || []).map((a, i) => {
            if (i === 0) {
              return {
                ...a,
                time: '14:30',
                title: `Adjusted Schedule: ${a.title}`,
                description: `${a.description} (Rescheduled due to: ${conditionChange})`,
              };
            }
            return a;
          });
          updatedDays[0] = day1;
        }
        return {
          ...t,
          days: updatedDays,
          replanHistory: [
            ...(t.replanHistory || []),
            {
              timestamp: new Date().toISOString(),
              condition: conditionChange,
              summary: `Schedule adapted for: ${conditionChange}`,
            },
          ],
        };
      }
      return t;
    });

    persistTrips(trips);
    return trips.find((t) => t.id === tripId);
  },
};

// ==========================================
// Notification Service
// ==========================================
export const notificationService = {
  async getNotifications() {
    return Promise.resolve([...notifications]);
  },

  async markAsRead(id) {
    notifications = notifications.map((n) => (n.id === id ? { ...n, read: true } : n));
    return Promise.resolve([...notifications]);
  },

  async markAllAsRead() {
    notifications = notifications.map((n) => ({ ...n, read: true }));
    return Promise.resolve([...notifications]);
  },
};

// ==========================================
// Memory Service (Synced with SQLAlchemy DB via /api/preferences)
// ==========================================
export const memoryService = {
  async getMemory() {
    try {
      const res = await fetch(`${BACKEND_URL}/api/preferences`);
      if (res.ok) {
        const dbPrefs = await res.json();
        travelerMemory = {
          ...travelerMemory,
          preferences: {
            ...travelerMemory.preferences,
            dietaryRestrictions: dbPrefs.dietary || travelerMemory.preferences.dietaryRestrictions,
            transitStyle: dbPrefs.transitPreference || travelerMemory.preferences.transitStyle,
            preferredBudget: dbPrefs.budgetRange || 35000,
            favoriteStyles: dbPrefs.favoriteStyles || [],
            hotelTier: dbPrefs.hotelTier || 'Comfort (Curated Boutique)',
            travelPace: dbPrefs.pace || travelerMemory.preferences.travelPace,
            persistedInDb: dbPrefs.persistedInDb !== false,
          },
        };
      }
    } catch (e) {
      console.warn('Backend preferences unavailable, using local profile:', e);
    }
    return { ...travelerMemory };
  },

  async updatePreferences(updates) {
    const mergedPrefs = {
      ...travelerMemory.preferences,
      ...updates,
    };
    try {
      await fetch(`${BACKEND_URL}/api/preferences`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dietary: mergedPrefs.dietaryRestrictions || ['Vegetarian / Plant-Forward'],
          transitPreference: mergedPrefs.transitStyle || 'Express Rail & Commercial Flight',
          budgetRange: Number(mergedPrefs.preferredBudget || 35000),
          favoriteStyles: mergedPrefs.favoriteStyles || ['Nature & Scenic', 'Heritage'],
          hotelTier: mergedPrefs.hotelTier || 'Comfort (Curated Boutique)',
          pace: mergedPrefs.travelPace || 'Moderate (Balanced Exploration)',
        }),
      });
    } catch (e) {
      console.warn('Unable to sync preferences to backend DB:', e);
    }
    travelerMemory = {
      ...travelerMemory,
      preferences: mergedPrefs,
    };
    return { ...travelerMemory };
  },

  async deletePreferences() {
    try {
      await fetch(`${BACKEND_URL}/api/preferences`, { method: 'DELETE' });
    } catch (e) {
      console.warn('Unable to delete preferences on backend DB:', e);
    }
    travelerMemory = { ...TRAVELER_MEMORY };
    return { ...travelerMemory };
  },
};

// ==========================================
// Execution Service (ICS Calendar & Print Export)
// ==========================================
export const executionService = {
  downloadICS(trip) {
    const calendarEvents = [];
    const now = new Date().toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z';

    const days = trip.days || trip.itinerary || [];
    days.forEach((day) => {
      const activities = day.activities || [];
      activities.forEach((act) => {
        const today = new Date();
        today.setDate(today.getDate() + 14);
        const fallbackIso = today.toISOString().split('T')[0];
        const dateStr = (day.date || fallbackIso).replace(/[-:]/g, '');
        const [hh, mm] = (act.time || '09:00').split(':');
        const startDT = `${dateStr}T${hh || '09'}${mm || '00'}00`;
        const endHour = (parseInt(hh || '9', 10) + 2).toString().padStart(2, '0');
        const endDT = `${dateStr}T${endHour}${mm || '00'}00`;

        calendarEvents.push(`BEGIN:VEVENT
UID:${act.id}-${Date.now()}@aitrip.ai
DTSTAMP:${now}
DTSTART:${startDT}
DTEND:${endDT}
SUMMARY:${act.title}
DESCRIPTION:${(act.description || '').replace(/\n/g, ' ')}
LOCATION:${act.location || trip.destinationName || 'Destination'}
STATUS:CONFIRMED
END:VEVENT`);
      });
    });

    const icsContent = `BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//AITrip//Agentic AI Travel Planner//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
X-WR-CALNAME:${trip.title}
${calendarEvents.join('\n')}
END:VCALENDAR`;

    const blob = new Blob([icsContent], { type: 'text/calendar;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.setAttribute('download', `${trip.id}-itinerary.ics`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  },

  printItinerary() {
    window.print();
  },
};

export { pdfService } from './pdfService.js';

