import React, { useEffect, useRef, useState } from 'react';
import { Cake, Lock, Pencil, Plus, Sparkles, Trash2, Users } from 'lucide-react';
import { CheckoutModal } from '../components/CheckoutModal';
import { CitySelector } from '../components/CitySelector';
import { HouseholdOverlapStrip } from '../components/HouseholdOverlapStrip';
import { PlaceAutocomplete } from '../components/PlaceAutocomplete';
import { TrafficLightBadge } from '../components/TrafficLightBadge';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import { formatOrdinal, normalizeTimingScore } from '../lib/format';
import { getSavedGuestCitySlug, saveGuestCitySlug } from '../lib/panchangCache';
import {
  ApiError,
  computeFamilyTiming,
  deleteFamilyProfile,
  explainDailyTiming,
  fetchMyFamily,
  fetchSampleFamily,
  saveFamilyProfile,
  updateFamilyProfile,
} from '../lib/api';
import type {
  AuthUser,
  DailyMemberInput,
  FamilyTimingResponse,
  FlagshipCity,
} from '../types/astro';

interface DailyFamilyPageProps {
  cities: FlagshipCity[];
  user: AuthUser | null;
  authResolved?: boolean;
  onOpenAuth: () => void;
}

const GUEST_STORAGE_KEY = 'vt_guest_family_v1';

const DEFAULT_PLACE = {
  place_name: 'Sunnyvale, CA, US',
  lat: 37.3688,
  lon: -122.0363,
  timezone: 'America/Los_Angeles',
};

function readGuestStorage(): DailyMemberInput[] {
  try {
    const raw = window.localStorage.getItem(GUEST_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (m) =>
          m &&
          typeof m === 'object' &&
          typeof m.name === 'string' &&
          m.name.trim().length > 0 &&
          typeof m.birth_date === 'string' &&
          typeof m.birth_time === 'string' &&
          typeof m.lat === 'number' &&
          typeof m.lon === 'number' &&
          !String(m.id || '').startsWith('sample-')
      )
      .slice(0, 5);
  } catch {
    return [];
  }
}

function writeGuestStorage(items: DailyMemberInput[]): void {
  try {
    const clean = items
      .filter((m) => !String(m.id || '').startsWith('sample-'))
      .slice(0, 5)
      .map((m) => ({
        id: m.id,
        name: m.name,
        relationship_label: m.relationship_label || 'Family',
        birth_date: m.birth_date,
        birth_time: m.birth_time,
        place_name: m.place_name,
        lat: m.lat,
        lon: m.lon,
        timezone: m.timezone,
      }));
    if (clean.length === 0) {
      window.localStorage.removeItem(GUEST_STORAGE_KEY);
    } else {
      window.localStorage.setItem(GUEST_STORAGE_KEY, JSON.stringify(clean));
    }
  } catch {
    // ignore storage errors (e.g. Safari private mode)
  }
}

function dedupeKey(m: { name?: string; birth_date?: string; birth_time?: string }): string {
  const name = (m.name || '').trim().toLowerCase();
  const dob = (m.birth_date || '').trim();
  const tob = (m.birth_time || '').trim().slice(0, 5);
  return `${name}|${dob}|${tob}`;
}

export const DailyFamilyPage: React.FC<DailyFamilyPageProps> = ({
  cities,
  user,
  authResolved = true,
  onOpenAuth,
}) => {
  const cfg = useBrandConfig();
  const [citySlug, setCitySlug] = useState(
    () => user?.home_city_slug || getSavedGuestCitySlug(cities.map((c) => c.slug)) || 'bay-area'
  );
  const [citySyncedForUser, setCitySyncedForUser] = useState<string | null>(null);
  const effectiveCitySlug =
    user?.home_city_slug && citySyncedForUser !== user.id ? user.home_city_slug : citySlug;
  const [dateStr, setDateStr] = useState('');
  const [members, setMembers] = useState<DailyMemberInput[]>(() =>
    user ? [] : readGuestStorage()
  );
  const [timing, setTiming] = useState<FamilyTimingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [syncNotice, setSyncNotice] = useState('');

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [newName, setNewName] = useState('');
  const [newRel, setNewRel] = useState('Self');
  const [newBirthDate, setNewBirthDate] = useState('1991-04-18');
  const [newBirthTime, setNewBirthTime] = useState('07:45');
  const [birthTimeUnknown, setBirthTimeUnknown] = useState(false);
  const [placeUnresolved, setPlaceUnresolved] = useState(false);
  const [newPlace, setNewPlace] = useState<{
    place_name: string;
    lat: number;
    lon: number;
    timezone?: string;
  }>(DEFAULT_PLACE);

  const [explanations, setExplanations] = useState<Record<string, { text: string; loading: boolean }>>({});
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [userProfilesLoadedFor, setUserProfilesLoadedFor] = useState<string | null>(null);
  const [accountProfileCount, setAccountProfileCount] = useState(0);

  const prevUserIdRef = useRef<string | null>(null);
  const syncInFlightRef = useRef(false);
  const demoTriggeredRef = useRef(false);
  const addTriggeredRef = useRef(false);
  const mountedRef = useRef(true);

  const isFounding = Boolean(user?.founding_member_active);
  const waitlistMode = cfg.configLoaded && !cfg.stripeConfigured;
  const maxMembers = isFounding ? 5 : 1;
  const realMembers = members.filter((m) => !String(m.id || '').startsWith('sample-'));
  const isSampleView = members.length > 0 && members.every((m) => String(m.id || '').startsWith('sample-'));
  const hasSavedPersonalProfile = isSampleView && (user ? accountProfileCount > 0 : readGuestStorage().length > 0);
  const canPickAnyDate = isFounding || isSampleView;
  const atFreeCap = !isFounding && realMembers.length >= 1;
  const userProfilesReady = !user || userProfilesLoadedFor === user.id;

  const openPaywall = (trigger: string) => {
    trackEvent('paywall_open', '/daily', effectiveCitySlug, {
      product_code: 'founding_annual',
      trigger,
    });
    setCheckoutOpen(true);
  };

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    trackEvent('page_view', '/daily', effectiveCitySlug);
    // Fire page_view once per mount; city switches emit city_switch explicitly.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const refreshGuestTiming = async (nextMembers: DailyMemberInput[], slug: string, dt?: string) => {
    if (nextMembers.length === 0) {
      setTiming(null);
      return;
    }
    const allSample = nextMembers.every((m) => String(m.id || '').startsWith('sample-'));
    setError('');
    setLoading(true);
    setExplanations({});
    try {
      if (allSample) {
        const res = await fetchSampleFamily(slug, dt || undefined);
        setMembers(res.sample_profiles);
        setTiming(res.timing);
        if (!dt) setDateStr(res.timing.date);
        return;
      }
      const res = await computeFamilyTiming({
        city_slug: slug,
        date: undefined,
        members: nextMembers.slice(0, 1),
      });
      setTiming(res);
      setDateStr(res.date);
    } catch (err) {
      if (err instanceof ApiError && err.code === 'FOUNDING_REQUIRED') {
        openPaywall('daily_api_gate');
      } else {
        setError(err instanceof ApiError ? err.message : 'Unable to recalculate timing.');
      }
    } finally {
      setLoading(false);
    }
  };

  // Hydrate guest timing on mount if signed out, and clear private data asynchronously on logout
  useEffect(() => {
    const prevId = prevUserIdRef.current;
    const currId = user?.id || null;
    prevUserIdRef.current = currId;
    if (currId) return;

    const stored = readGuestStorage().slice(0, 1);
    const timer = window.setTimeout(() => {
      if (prevId && !currId) {
        setMembers(stored);
        setAccountProfileCount(0);
        setTiming(null);
        setExplanations({});
        setSyncNotice('');
        setEditingId(null);
        setShowForm(false);
        setCitySyncedForUser(null);
      }
      if (stored.length > 0) {
        void refreshGuestTiming(stored, effectiveCitySlug);
      }
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);

  // One-time guarded guest-to-account auto-sync keyed strictly on user?.id
  useEffect(() => {
    if (!user?.id || syncInFlightRef.current) return;
    const localGuests = readGuestStorage();
    if (localGuests.length === 0) return;

    syncInFlightRef.current = true;
    let active = true;
    const syncDate = user.founding_member_active ? dateStr || undefined : undefined;

    (async () => {
      try {
        const existingRes = await fetchMyFamily(user.home_city_slug || effectiveCitySlug, syncDate);
        const existingKeys = new Set(existingRes.profiles.map((p) => dedupeKey(p)));
        let slotsLeft = Math.max(0, (user.founding_member_active ? 5 : 1) - existingRes.profiles.length);
        const remaining: DailyMemberInput[] = [];
        let syncedCount = 0;

        for (const guest of localGuests) {
          const key = dedupeKey(guest);
          if (existingKeys.has(key)) {
            continue;
          }
          if (slotsLeft <= 0 || !guest.birth_date || !guest.birth_time || guest.lat == null || guest.lon == null) {
            remaining.push(guest);
            continue;
          }
          try {
            await saveFamilyProfile({
              name: guest.name.trim(),
              relationship_label: guest.relationship_label || 'Family',
              birth_date: guest.birth_date,
              birth_time: guest.birth_time.slice(0, 5),
              place_name: guest.place_name || 'Unknown',
              lat: guest.lat,
              lon: guest.lon,
              timezone: guest.timezone,
            });
            existingKeys.add(key);
            slotsLeft -= 1;
            syncedCount += 1;
          } catch {
            remaining.push(guest);
          }
        }

        writeGuestStorage(remaining);
        if (!active) return;

        if (syncedCount > 0) {
          const refreshed = await fetchMyFamily(user.home_city_slug || effectiveCitySlug, syncDate);
          if (!active) return;
          setMembers(refreshed.profiles);
          setAccountProfileCount(refreshed.profiles.length);
          setTiming(refreshed.timing);
          setSyncNotice(
            `Synced ${syncedCount} ${syncedCount === 1 ? 'profile' : 'profiles'} from this browser to your account.`
          );
        }
      } finally {
        syncInFlightRef.current = false;
      }
    })();

    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);

  // Fetch saved profiles for authenticated users when city/date/user changes
  useEffect(() => {
    if (!user) return;
    if (user.founding_member_active && dateStr) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return;
      const yr = Number(dateStr.slice(0, 4));
      if (yr < 1900 || yr > 2100) return;
    }
    let active = true;
    const reqDate = user.founding_member_active ? dateStr || undefined : undefined;
    fetchMyFamily(effectiveCitySlug, reqDate)
      .then((res) => {
        if (!active) return;
        setError('');
        setMembers(res.profiles);
        setAccountProfileCount(res.profiles.length);
        setTiming(res.timing);
        if (res.timing && (!dateStr || !user.founding_member_active)) setDateStr(res.timing.date);
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setUserProfilesLoadedFor(user.id);
      });
    return () => {
      active = false;
    };
  }, [user, effectiveCitySlug, dateStr]);

  // Auto-load 4-person sample demo once when arriving via /daily?demo=1 as a guest with no saved members.
  // Sets ref and strips query INSIDE the timer callback so React StrictMode's simulated unmount retries cleanly.
  useEffect(() => {
    if (!authResolved || demoTriggeredRef.current || user) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get('demo') !== '1') return;
    if (readGuestStorage().length > 0) return;
    const timer = window.setTimeout(() => {
      if (!mountedRef.current || demoTriggeredRef.current) return;
      demoTriggeredRef.current = true;
      setError('');
      setSyncNotice('');
      setEditingId(null);
      setShowForm(false);
      setLoading(true);
      setExplanations({});
      trackEvent('sample_family_load', '/daily', effectiveCitySlug);
      fetchSampleFamily(effectiveCitySlug, dateStr || undefined)
        .then((res) => {
          if (!mountedRef.current) return;
          window.history.replaceState({}, '', '/daily');
          setMembers(res.sample_profiles);
          setTiming(res.timing);
          if (!dateStr) setDateStr(res.timing.date);
        })
        .catch((err) => {
          if (!mountedRef.current) return;
          setError(err instanceof ApiError ? err.message : 'Unable to compute sample family timing.');
        })
        .finally(() => {
          if (mountedRef.current) setLoading(false);
        });
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authResolved, user]);

  // Auto-open DOB form (or Founding Pass gate if at free cap) when arriving via /daily?add=1.
  // Waits for userProfilesReady and sets ref inside the callback so StrictMode never cancels it.
  useEffect(() => {
    if (!authResolved || !userProfilesReady || addTriggeredRef.current) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get('add') !== '1') return;
    const timer = window.setTimeout(() => {
      if (!mountedRef.current || addTriggeredRef.current) return;
      addTriggeredRef.current = true;
      window.history.replaceState({}, '', '/daily');
      if (atFreeCap) {
        trackEvent('paywall_open', '/daily', effectiveCitySlug, {
          product_code: 'founding_annual',
          trigger: 'daily_free_cap_redirect',
        });
        setCheckoutOpen(true);
      } else {
        setEditingId(null);
        setShowForm(true);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [authResolved, userProfilesReady, atFreeCap, effectiveCitySlug]);

  const resetForm = () => {
    setEditingId(null);
    setNewName('');
    setNewRel('Self');
    setNewBirthDate('1991-04-18');
    setNewBirthTime('07:45');
    setBirthTimeUnknown(false);
    setPlaceUnresolved(false);
    setNewPlace(DEFAULT_PLACE);
    setShowForm(false);
  };

  const handleLoadSample = async () => {
    setError('');
    setSyncNotice('');
    setEditingId(null);
    setShowForm(false);
    setLoading(true);
    setExplanations({});
    trackEvent('sample_family_load', '/daily', effectiveCitySlug);
    try {
      const res = await fetchSampleFamily(effectiveCitySlug, dateStr || undefined);
      setMembers(res.sample_profiles);
      setTiming(res.timing);
      if (!dateStr) setDateStr(res.timing.date);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to compute sample family timing.');
    } finally {
      setLoading(false);
    }
  };

  const handleEditMember = (memberId: string) => {
    const source = members.find((m) => m.id === memberId);
    if (!source || memberId.startsWith('sample-')) return;
    setError('');
    setEditingId(memberId);
    setNewName(source.name || '');
    setNewRel(source.relationship_label || 'Family');
    setNewBirthDate(source.birth_date || '1991-04-18');
    setNewBirthTime((source.birth_time || '07:45').slice(0, 5));
    setBirthTimeUnknown(false);
    setPlaceUnresolved(false);
    setNewPlace({
      place_name: source.place_name || DEFAULT_PLACE.place_name,
      lat: typeof source.lat === 'number' ? source.lat : DEFAULT_PLACE.lat,
      lon: typeof source.lon === 'number' ? source.lon : DEFAULT_PLACE.lon,
      timezone: source.timezone || DEFAULT_PLACE.timezone,
    });
    setShowForm(true);
  };

  const handleSubmitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = newName.trim();
    if (!trimmedName) {
      setError('Please enter a name or nickname.');
      return;
    }
    if (placeUnresolved) {
      setError('Please select a matching birth city from the dropdown suggestions.');
      return;
    }
    const isEditing = Boolean(editingId);
    if (!isEditing && realMembers.length >= maxMembers) {
      if (!isFounding) {
        openPaywall('daily_member_gate');
        return;
      }
      setError('Up to 5 family profiles are supported per household view.');
      return;
    }
    setError('');

    const payload = {
      name: trimmedName,
      relationship_label: newRel,
      birth_date: newBirthDate,
      birth_time: newBirthTime.slice(0, 5),
      place_name: newPlace.place_name.trim() || DEFAULT_PLACE.place_name,
      lat: newPlace.lat,
      lon: newPlace.lon,
      timezone: newPlace.timezone,
    };

    if (user) {
      try {
        if (isEditing && editingId && !editingId.startsWith('sample-') && !editingId.startsWith('guest-')) {
          await updateFamilyProfile(editingId, payload);
        } else {
          await saveFamilyProfile(payload);
        }
        const refreshed = await fetchMyFamily(effectiveCitySlug, isFounding ? dateStr || undefined : undefined);
        setMembers(refreshed.profiles);
        setAccountProfileCount(refreshed.profiles.length);
        setTiming(refreshed.timing);
        trackEvent('daily_dob_submit', '/daily', effectiveCitySlug, {
          action: isEditing ? 'edit' : 'create',
          signed_in: true,
        });
        resetForm();
      } catch (err) {
        if (err instanceof ApiError && err.code === 'FOUNDING_REQUIRED') {
          openPaywall('daily_api_gate');
        } else {
          setError(err instanceof ApiError ? err.message : 'Could not save family profile.');
        }
      }
      return;
    }

    if (isEditing && editingId) {
      // Strip precomputed natal fields so backend recomputes Moon/Nakshatra/Tithi.
      // Preserve any extra legacy profiles stored in localStorage instead of silently truncating them.
      const updatedList = members.map((m) =>
        m.id === editingId
          ? {
              id: editingId,
              name: payload.name,
              relationship_label: payload.relationship_label,
              birth_date: payload.birth_date,
              birth_time: payload.birth_time,
              place_name: payload.place_name,
              lat: payload.lat,
              lon: payload.lon,
              timezone: payload.timezone,
            }
          : m
      );
      setMembers(updatedList);
      writeGuestStorage(updatedList);
      trackEvent('daily_dob_submit', '/daily', effectiveCitySlug, { action: 'edit', signed_in: false });
      resetForm();
      await refreshGuestTiming(updatedList, effectiveCitySlug);
      return;
    }

    const guestMember: DailyMemberInput = {
      id: `guest-${Date.now()}`,
      ...payload,
    };
    const nextList = [guestMember];
    setMembers(nextList);
    writeGuestStorage(nextList);
    trackEvent('daily_dob_submit', '/daily', effectiveCitySlug, { action: 'create', signed_in: false });
    resetForm();
    await refreshGuestTiming(nextList, effectiveCitySlug);
  };

  const handleRemoveMember = async (memberId: string) => {
    if (editingId === memberId) resetForm();
    if (user && !memberId.startsWith('sample-') && !memberId.startsWith('guest-')) {
      try {
        await deleteFamilyProfile(memberId);
        const refreshed = await fetchMyFamily(effectiveCitySlug, isFounding ? dateStr || undefined : undefined);
        setMembers(refreshed.profiles);
        setAccountProfileCount(refreshed.profiles.length);
        setTiming(refreshed.timing);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Unable to remove profile.');
      }
      return;
    }
    const nextList = members.filter((m, idx) => (m.id || `member-${idx}`) !== memberId);
    setMembers(nextList);
    if (!user) writeGuestStorage(nextList);
    await refreshGuestTiming(nextList, effectiveCitySlug, isSampleView ? dateStr || undefined : undefined);
  };

  const handleExplainMember = async (
    memberId: string,
    facts: Record<string, string | number | boolean>,
    defaultText: string,
    status: string
  ) => {
    setExplanations((prev) => ({ ...prev, [memberId]: { text: prev[memberId]?.text || '', loading: true } }));
    trackEvent('daily_explain_click', '/daily', effectiveCitySlug, { status });
    try {
      const res = await explainDailyTiming({
        facts,
        default_explanation: defaultText,
        language: 'english',
      });
      setExplanations((prev) => ({ ...prev, [memberId]: { text: res.explanation, loading: false } }));
    } catch {
      setExplanations((prev) => ({ ...prev, [memberId]: { text: defaultText, loading: false } }));
    }
  };

  const activeCityName = timing?.city_label || cities.find((c) => c.slug === effectiveCitySlug)?.name || 'Bay Area, CA';

  useEffect(() => {
    document.title = `Family Daily Timing — ${activeCityName} | ${cfg.brandName}`;
  }, [activeCityName, cfg.brandName]);

  const handleBackToMyChart = async () => {
    setError('');
    if (user) {
      if (dateStr !== '') {
        // Clearing dateStr triggers the [user, effectiveCitySlug, dateStr] effect once (avoiding double fetch).
        setDateStr('');
        return;
      }
      setLoading(true);
      try {
        const refreshed = await fetchMyFamily(effectiveCitySlug, undefined);
        setMembers(refreshed.profiles);
        setAccountProfileCount(refreshed.profiles.length);
        setTiming(refreshed.timing);
        if (refreshed.timing) setDateStr(refreshed.timing.date);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Unable to reload your saved profile.');
      } finally {
        setLoading(false);
      }
      return;
    }
    setDateStr('');
    const stored = readGuestStorage().slice(0, 1);
    setMembers(stored);
    await refreshGuestTiming(stored, effectiveCitySlug);
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="page-header-row">
          <div className="page-header-main">
            <div className="eyebrow-row">
              <span>Family Pack</span>
              <span>·</span>
              <span>Up to 5 Family Charts</span>
              <span>·</span>
              <span>Tarabala + Chandrabala</span>
            </div>
            <h1 className="hero-h1">Family Daily Timing — {activeCityName}</h1>
            <p className="hero-subtitle">
              Compare Green, Amber, and Red timing across your whole household at a glance — with personal Golden Hours that never collide with Rahu Kaal.
            </p>
          </div>
          <div className="page-header-actions">
            {user?.founding_member_active ? (
              <span className="spotlight-chip spotlight-chip--green" style={{ padding: '8px 12px', fontSize: 12.5 }}>
                Founding Member Active
              </span>
            ) : (
              <button
                id="btn-header-founding-pass"
                type="button"
                className="btn-primary"
                onClick={() => openPaywall('daily_header')}
              >
                {waitlistMode
                  ? `Family Pack Early Access — $${cfg.dailyFoundingPriceUsd}/yr`
                  : `Founding Family Pack — $${cfg.dailyFoundingPriceUsd}/yr`}
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="controls-bar">
        <CitySelector
          cities={cities}
          activeSlug={effectiveCitySlug}
          showSearch={false}
          onSelectCitySlug={(slug) => {
            trackEvent('city_switch', '/daily', slug);
            setCitySlug(slug);
            if (user?.id) {
              setCitySyncedForUser(user.id);
            } else {
              saveGuestCitySlug(slug);
            }
            if (!user && members.length > 0) {
              void refreshGuestTiming(members, slug, isSampleView ? dateStr || undefined : undefined);
            }
          }}
        />
        <div className="daily-date-gate">
          <input
            id="input-daily-date"
            type="date"
            className="text-input daily-date-input"
            aria-label="Target local date"
            disabled={!canPickAnyDate}
            aria-describedby={!canPickAnyDate ? 'date-gate-hint' : undefined}
            title={
              canPickAnyDate
                ? 'Choose any date'
                : 'Today only on free plan — unlock future dates with Founding Family Pack'
            }
            value={dateStr || timing?.date || ''}
            onChange={(e) => {
              if (!canPickAnyDate) return;
              const val = e.target.value;
              setDateStr(val);
              if (!/^\d{4}-\d{2}-\d{2}$/.test(val)) return;
              const yr = Number(val.slice(0, 4));
              if (yr < 1900 || yr > 2100) return;
              if ((!user || isSampleView) && members.length > 0) {
                void refreshGuestTiming(members, effectiveCitySlug, val);
              }
            }}
          />
          {!canPickAnyDate && (
            <button
              id="btn-unlock-dates"
              type="button"
              className="btn-secondary daily-gate-btn"
              onClick={() => openPaywall('daily_date_gate')}
            >
              <Lock size={14} aria-hidden="true" />
              <span id="date-gate-hint">
                {waitlistMode
                  ? `Future Dates · Early Access ($${cfg.dailyFoundingPriceUsd}/yr)`
                  : `Future Dates — $${cfg.dailyFoundingPriceUsd}/yr`}
              </span>
            </button>
          )}
        </div>
      </div>

      {syncNotice && <div id="guest-sync-banner" className="info-banner">{syncNotice}</div>}

      <section className="editorial-card editorial-card--subtle" aria-label="Quick start actions">
        <div className="btn-row" style={{ justifyContent: 'space-between' }}>
          <div className="btn-row">
            <button
              id="btn-try-sample-family"
              type="button"
              className="btn-primary"
              onClick={() => void handleLoadSample()}
            >
              <Users size={16} />
              Try Sample 4-Person Family
            </button>
            {!editingId && atFreeCap ? (
              <button
                id="btn-toggle-add-member"
                type="button"
                className="btn-secondary"
                onClick={() => openPaywall('daily_member_gate')}
              >
                <Lock size={15} aria-hidden="true" />
                {waitlistMode
                  ? `Reserve Family #2–#5 — $${cfg.dailyFoundingPriceUsd}/yr`
                  : `Add Family #2–#5 — $${cfg.dailyFoundingPriceUsd}/yr`}
              </button>
            ) : (
              <button
                id="btn-toggle-add-member"
                type="button"
                className="btn-secondary"
                disabled={!editingId && realMembers.length >= maxMembers}
                onClick={() => {
                  if (showForm && !editingId) {
                    resetForm();
                  } else {
                    setEditingId(null);
                    setNewName('');
                    setNewRel('Self');
                    setNewBirthDate('1991-04-18');
                    setNewBirthTime('07:45');
                    setBirthTimeUnknown(false);
                    setPlaceUnresolved(false);
                    setNewPlace(DEFAULT_PLACE);
                    setShowForm(true);
                  }
                }}
              >
                <Plus size={16} />
                {!isFounding && realMembers.length === 0
                  ? 'Check Your DOB (1 Free)'
                  : `Add Family Member (${realMembers.length}/${maxMembers})`}
              </button>
            )}
          </div>

          {!user && (
            <button id="btn-daily-signin" type="button" className="btn-ghost" onClick={onOpenAuth}>
              Sign in to sync profiles across devices
            </button>
          )}
        </div>

        {showForm && (
          <form onSubmit={handleSubmitForm} style={{ marginTop: 18 }}>
            <div className="metric-label" style={{ marginBottom: 10 }}>
              {editingId ? 'Edit family member' : 'Add family member'}
            </div>
            <div className="form-grid">
              <div className="field-group">
                <label className="field-label" htmlFor="input-member-name">
                  Name or nickname
                </label>
                <input
                  id="input-member-name"
                  type="text"
                  required
                  className="text-input"
                  placeholder="e.g., Priya"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                />
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="select-member-rel">
                  Relationship
                </label>
                <select
                  id="select-member-rel"
                  className="text-input"
                  value={newRel}
                  onChange={(e) => setNewRel(e.target.value)}
                >
                  <option value="Self">Self</option>
                  <option value="Partner">Partner</option>
                  <option value="Parent">Parent</option>
                  <option value="Child">Child</option>
                  <option value="Family">Other Family</option>
                </select>
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="input-member-dob">
                  Birth date
                </label>
                <input
                  id="input-member-dob"
                  type="date"
                  required
                  className="text-input"
                  value={newBirthDate}
                  onChange={(e) => setNewBirthDate(e.target.value)}
                />
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="input-member-time">
                  Birth time (local)
                </label>
                <input
                  id="input-member-time"
                  type="time"
                  required
                  disabled={birthTimeUnknown}
                  className="text-input"
                  value={newBirthTime}
                  onChange={(e) => setNewBirthTime(e.target.value)}
                />
                <label
                  htmlFor="checkbox-member-time-unknown"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 4, cursor: 'pointer' }}
                >
                  <input
                    id="checkbox-member-time-unknown"
                    type="checkbox"
                    checked={birthTimeUnknown}
                    onChange={(e) => {
                      const checked = e.target.checked;
                      setBirthTimeUnknown(checked);
                      if (checked) setNewBirthTime('12:00');
                    }}
                  />
                  Birth time unknown (use 12:00 noon estimate)
                </label>
                {birthTimeUnknown && (
                  <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                    Tarabala &amp; Chandrabala depend on Moon sign/Nakshatra (usually accurate unless born near a transition).
                  </span>
                )}
              </div>

              <div style={{ gridColumn: '1 / -1' }}>
                <PlaceAutocomplete
                  key={editingId || 'new-member'}
                  id="input-member-place"
                  label="Birth city (autocomplete)"
                  value={newPlace.place_name}
                  onSelectPlace={setNewPlace}
                  onUnresolvedChange={setPlaceUnresolved}
                />
              </div>
            </div>

            <p className="form-privacy-note">
              Example date/time pre-filled — replace with your own. Saved only in this browser unless you sign in.
            </p>

            <div className="btn-row" style={{ marginTop: 14 }}>
              <button id="btn-submit-add-member" type="submit" className="btn-primary">
                {editingId ? 'Update & Recalculate' : 'Save & Compute Timing'}
              </button>
              <button type="button" className="btn-ghost" onClick={resetForm}>
                Cancel
              </button>
            </div>
          </form>
        )}
      </section>

      {error && <div className="error-banner">{error}</div>}
      {loading && <p style={{ color: 'var(--ink-secondary)' }}>Updating household timing grid…</p>}

      {timing && (
        <>
          {hasSavedPersonalProfile && (
            <div className="info-banner" style={{ justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap' }}>
              <span>Viewing 4-person sample demo — your personal chart is kept safe.</span>
              <button
                id="btn-back-to-my-chart"
                type="button"
                className="btn-secondary"
                style={{ minHeight: 36, padding: '5px 12px', fontSize: 13 }}
                onClick={() => void handleBackToMyChart()}
              >
                Back to My Chart
              </button>
            </div>
          )}

          <HouseholdOverlapStrip timing={timing} />

          <section className="family-grid" aria-label="Family member daily cards">
            {timing.members.map((m, idx) => {
              const exp = explanations[m.member_id];
              const isSample = String(m.member_id || '').startsWith('sample-');
              return (
                <article key={m.member_id || idx} className={`member-card member-card--${m.status}`}>
                  <div className="member-card-head">
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        <h2 className="section-title" style={{ marginBottom: 2, fontSize: 22 }}>
                          {m.name}
                        </h2>
                        {isSample && <span className="member-sample-pill">SAMPLE</span>}
                      </div>
                      <div style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>
                        Moon: {m.natal_moon_sign} · {m.natal_nakshatra}
                      </div>
                    </div>
                    <TrafficLightBadge status={m.status} />
                  </div>

                  <div className="member-micro-ledger">
                    <span>Tarabala #{m.tarabala.number} ({m.tarabala.name})</span>
                    <span>·</span>
                    <span>Moon {formatOrdinal(m.chandrabala.house_from_moon)}</span>
                    <span>·</span>
                    <span>Score {normalizeTimingScore(m.score)}/10</span>
                  </div>

                  {m.lunar_birthday_today && (
                    <div className="info-banner" style={{ margin: 0, padding: '8px 10px' }}>
                      <Cake size={14} style={{ display: 'inline', marginRight: 6 }} />
                      <strong>Lunar Tithi Birthday Today:</strong> {m.birth_tithi_label}
                    </div>
                  )}

                  <p style={{ margin: 0, fontSize: 14, fontWeight: 500 }}>{m.headline}</p>

                  <div style={{ fontSize: 13.5, display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <div>
                      <strong style={{ color: 'var(--positive-ink)' }}>Best Windows: </strong>
                      <span className="mono-num">
                        {m.golden_windows.map((g) => `${g.label} (${g.display})`).join(' · ')}
                      </span>
                    </div>
                    <div>
                      <strong style={{ color: 'var(--danger-ink)' }}>Avoid: </strong>
                      <span className="mono-num">
                        {m.avoid_windows.slice(0, 2).map((a) => `${a.label} (${a.display})`).join(' · ')}
                      </span>
                    </div>
                  </div>

                  <div className="btn-row" style={{ marginTop: 'auto', justifyContent: 'space-between' }}>
                    <button
                      id={`btn-explain-${idx}`}
                      type="button"
                      className="btn-secondary"
                      style={{ minHeight: 40, padding: '6px 12px', fontSize: 13 }}
                      disabled={exp?.loading}
                      onClick={() =>
                        void handleExplainMember(
                          m.member_id,
                          m.facts_for_explainer,
                          m.default_explanation,
                          m.status
                        )
                      }
                    >
                      <Sparkles size={14} />
                      {exp?.loading
                        ? 'Explaining…'
                        : `Why is today ${m.status === 'GREEN' ? 'Green' : m.status === 'RED' ? 'Red' : 'Amber'}?`}
                    </button>

                    {!isSample && (
                      <div style={{ display: 'flex', gap: 4 }}>
                        <button
                          id={`btn-edit-member-${idx}`}
                          type="button"
                          className="btn-ghost"
                          style={{ minHeight: 38, padding: '6px 8px' }}
                          aria-label={`Edit ${m.name}`}
                          onClick={() => handleEditMember(m.member_id)}
                        >
                          <Pencil size={14} />
                        </button>
                        <button
                          type="button"
                          className="btn-ghost"
                          style={{ minHeight: 38, padding: '6px 8px' }}
                          aria-label={`Remove ${m.name}`}
                          onClick={() => void handleRemoveMember(m.member_id)}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    )}
                  </div>

                  {exp?.text && (
                    <div id={`explain-text-${idx}`} className="explain-box">
                      {exp.text}
                    </div>
                  )}
                </article>
              );
            })}
          </section>

          {!isFounding && realMembers.length >= 1 && (
            <div className="daily-upsell-strip" role="region" aria-label="Unlock 5 family charts">
              <span className="daily-upsell-copy">
                Showing your <strong>1 free personal chart</strong> for today.
                {realMembers.length > 1
                  ? ` Your ${realMembers.length - 1} additional saved ${realMembers.length - 1 === 1 ? 'profile is' : 'profiles are'} kept safe and unlock with the Founding Family Pack.`
                  : ' Add Partner, Parents & Kids (up to 5), Household Overlap, and future dates with the Founding Family Pack.'}
              </span>
              <button
                id="btn-upsell-unlock-family"
                type="button"
                className="btn-primary daily-upsell-btn"
                onClick={() => openPaywall('daily_upsell_strip')}
              >
                <Lock size={14} aria-hidden="true" />
                {waitlistMode
                  ? `Reserve 5 Charts — $${cfg.dailyFoundingPriceUsd}/yr`
                  : `Unlock 5 Family Charts — $${cfg.dailyFoundingPriceUsd}/yr`}
              </button>
            </div>
          )}
        </>
      )}

      <section className="editorial-card" aria-label="Founding Member Daily Pass">
        <div className="controls-bar" style={{ marginBottom: 0 }}>
          <div style={{ maxWidth: 640 }}>
            <div className="eyebrow-row">
              {waitlistMode
                ? 'Family Pack · Early Access (No Card Today)'
                : 'Family Pack · Founding Member Offer · 30-Day Refund Guarantee'}
            </div>
            <h2 className="section-title">
              Wake up to your whole family&apos;s brief at 6 AM — ${cfg.dailyFoundingPriceUsd}/yr
            </h2>
            <p style={{ margin: '0 0 8px', color: 'var(--ink-secondary)', fontSize: 14.5 }}>
              Sync up to 5 family birth charts across devices, receive one calm morning brief in local time, and get automatic Lunar Birthday reminders. Year 1 Founding rate (${cfg.dailyFoundingPriceUsd}/yr, renews at ${cfg.dailyRenewalPriceUsd}/yr) with a{' '}
              {waitlistMode
                ? '30-day refund guarantee once billing opens.'
                : 'full 30-day no-questions refund guarantee.'}{' '}
              Available in US, Canada, and Australia.
            </p>
          </div>
          {user?.founding_member_active ? (
            <span className="spotlight-chip spotlight-chip--green" style={{ padding: '8px 12px', fontSize: 12.5 }}>
              Founding Member Active
            </span>
          ) : (
            <button
              id="btn-upgrade-founding"
              type="button"
              className="btn-primary"
              onClick={() => openPaywall('daily_footer')}
            >
              {waitlistMode
                ? `Join Early Access — $${cfg.dailyFoundingPriceUsd}/yr`
                : `Join Founding Pass — $${cfg.dailyFoundingPriceUsd}/yr`}
            </button>
          )}
        </div>
      </section>

      <CheckoutModal
        open={checkoutOpen}
        productCode="founding_annual"
        defaultEmail={user?.email || ''}
        onClose={() => setCheckoutOpen(false)}
      />
    </div>
  );
};
