/**
 * Utility functions for travel date calculations, ISO conversions, and strict future-date validation.
 */

export function formatDateISO(dateObj) {
  const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
  if (isNaN(d.getTime())) {
    const fallback = new Date();
    fallback.setDate(fallback.getDate() + 14);
    return fallback.toISOString().split('T')[0];
  }
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export function addDays(dateInput, daysToAdd) {
  const base = dateInput instanceof Date ? new Date(dateInput.getTime()) : new Date(dateInput);
  if (isNaN(base.getTime())) {
    return formatDateISO(new Date());
  }
  base.setDate(base.getDate() + Number(daysToAdd));
  return formatDateISO(base);
}

export function getDefaultTravelDates() {
  const now = new Date();
  const minDate = formatDateISO(now);

  const start = new Date(now.getTime());
  start.setDate(start.getDate() + 14);
  const startDate = formatDateISO(start);

  const end = new Date(start.getTime());
  end.setDate(end.getDate() + 4); // 5 days total trip (Day 1 to Day 5)
  const endDate = formatDateISO(end);

  return { minDate, startDate, endDate };
}

export function computeDayDate(startDateStr, dayIndex = 0) {
  if (!startDateStr) {
    const defaults = getDefaultTravelDates();
    startDateStr = defaults.startDate;
  }
  return addDays(startDateStr, Number(dayIndex));
}

export function formatDisplayDate(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return dateStr;
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function validateTravelDates(startDateStr, endDateStr) {
  const { minDate } = getDefaultTravelDates();
  if (!startDateStr) {
    return { valid: false, error: 'Please select a departure date.' };
  }
  if (!endDateStr) {
    return { valid: false, error: 'Please select a return date.' };
  }

  const s = new Date(startDateStr);
  const e = new Date(endDateStr);
  const min = new Date(minDate);

  // Strip hours for pure date comparison
  s.setHours(0, 0, 0, 0);
  e.setHours(0, 0, 0, 0);
  min.setHours(0, 0, 0, 0);

  if (s < min) {
    return { valid: false, error: 'Departure date must be today or in the future.' };
  }
  if (e < s) {
    return { valid: false, error: 'Return date must be on or after departure date.' };
  }

  const diffTime = Math.abs(e - s);
  const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24)) + 1;
  if (diffDays > 30) {
    return { valid: false, error: 'Maximum supported trip duration is 30 days.' };
  }

  return { valid: true, error: null, days: diffDays };
}
