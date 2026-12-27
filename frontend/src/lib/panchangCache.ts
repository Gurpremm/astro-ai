import { fetchCityPanchang, fetchCityPanchangWeek } from './api';
import type { PanchangResponse } from '../types/astro';

const MAX_CLIENT_CACHE = 64;
const CLIENT_CACHE_TTL_MS = 5 * 60 * 1000;
const GUEST_CITY_KEY = 'vt_last_city_v1';

interface CachedEntry {
  data: PanchangResponse;
  cachedAt: number;
}

const panchangClientCache = new Map<string, CachedEntry>();
const inFlightPrefetches = new Set<string>();
const inFlightWeekPrefetches = new Set<string>();

export function cityTodayIso(tzName?: string): string {
  try {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: tzName || undefined,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

export function buildCityRequestKey(citySlug: string, dateStr: string): string {
  return `city:${citySlug}:${dateStr}`;
}

export function shiftDateIso(dateStr: string, deltaDays: number): string {
  const [y, m, d] = dateStr.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

/** Pure read for React render — never mutates the underlying Map. */
export function peekCachedPanchang(key: string, isTodayRequest: boolean): PanchangResponse | undefined {
  const entry = panchangClientCache.get(key);
  if (!entry) return undefined;
  const expired = Date.now() - entry.cachedAt > CLIENT_CACHE_TTL_MS;
  const rolledMidnight = isTodayRequest && entry.data.date !== cityTodayIso(entry.data.timezone);
  if (expired || rolledMidnight) return undefined;
  return entry.data;
}

/** Refresh LRU recency (call from effects/event handlers, not during render). */
export function touchCachedPanchang(key: string): void {
  const entry = panchangClientCache.get(key);
  if (!entry) return;
  panchangClientCache.delete(key);
  panchangClientCache.set(key, entry);
}

export function setCachedPanchang(key: string, value: PanchangResponse): void {
  if (panchangClientCache.has(key)) panchangClientCache.delete(key);
  panchangClientCache.set(key, { data: value, cachedAt: Date.now() });
  if (panchangClientCache.size > MAX_CLIENT_CACHE) {
    const oldest = panchangClientCache.keys().next().value;
    if (oldest) panchangClientCache.delete(oldest);
  }
}

/** Silently warm a flagship city/date into the client cache without duplicate fetches or stale overwrites. */
export function prefetchCityPanchang(citySlug: string, dateStr: string): void {
  const key = buildCityRequestKey(citySlug, dateStr);
  const isToday = !dateStr;
  if (peekCachedPanchang(key, isToday) || inFlightPrefetches.has(key)) return;
  inFlightPrefetches.add(key);
  const startedAt = Date.now();
  fetchCityPanchang(citySlug, dateStr || undefined)
    .then((res) => {
      if (isToday && res.date !== cityTodayIso(res.timezone)) return;
      const existing = panchangClientCache.get(key);
      if (existing && existing.cachedAt >= startedAt) return;
      setCachedPanchang(key, res);
    })
    .catch(() => undefined)
    .finally(() => {
      inFlightPrefetches.delete(key);
    });
}

/** Silently warm a full 7-day Panchang strip for a flagship city in one background request. */
export function prefetchCityWeek(citySlug: string, baseDateIso: string): void {
  const allFresh = Array.from({ length: 7 }, (_, i) => {
    const iso = shiftDateIso(baseDateIso, i);
    const keyDate = i === 0 ? '' : iso;
    return Boolean(peekCachedPanchang(buildCityRequestKey(citySlug, keyDate), i === 0));
  }).every(Boolean);
  if (allFresh) return;

  const weekKey = `${citySlug}:${baseDateIso}`;
  if (inFlightWeekPrefetches.has(weekKey)) return;
  inFlightWeekPrefetches.add(weekKey);
  const startedAt = Date.now();
  fetchCityPanchangWeek(citySlug, baseDateIso, 7)
    .then((res) => {
      for (const day of res.days || []) {
        if (!day?.date) continue;
        const isToday = day.date === baseDateIso;
        if (isToday && day.date !== cityTodayIso(day.timezone)) continue;
        const keyDate = isToday ? '' : day.date;
        const key = buildCityRequestKey(citySlug, keyDate);
        const existing = panchangClientCache.get(key);
        if (existing && existing.cachedAt >= startedAt) continue;
        setCachedPanchang(key, day);
      }
    })
    .catch(() => undefined)
    .finally(() => {
      inFlightWeekPrefetches.delete(weekKey);
    });
}

export function getSavedGuestCitySlug(validSlugs: string[]): string | null {
  try {
    const saved = window.localStorage.getItem(GUEST_CITY_KEY);
    if (saved && validSlugs.includes(saved)) return saved;
  } catch {
    // ignore storage access errors (private mode / quota)
  }
  return null;
}

export function saveGuestCitySlug(slug: string): void {
  try {
    window.localStorage.setItem(GUEST_CITY_KEY, slug);
  } catch {
    // ignore storage access errors
  }
}
