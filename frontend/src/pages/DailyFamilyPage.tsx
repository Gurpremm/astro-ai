import React, { useEffect, useState } from 'react';
import { Cake, Plus, Sparkles, Trash2, Users } from 'lucide-react';
import { CheckoutModal } from '../components/CheckoutModal';
import { CitySelector } from '../components/CitySelector';
import { PlaceAutocomplete } from '../components/PlaceAutocomplete';
import { TrafficLightBadge } from '../components/TrafficLightBadge';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import {
  ApiError,
  computeFamilyTiming,
  deleteFamilyProfile,
  explainDailyTiming,
  fetchMyFamily,
  fetchSampleFamily,
  saveFamilyProfile,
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
  onOpenAuth: () => void;
}

export const DailyFamilyPage: React.FC<DailyFamilyPageProps> = ({ cities, user, onOpenAuth }) => {
  const cfg = useBrandConfig();
  const [citySlug, setCitySlug] = useState(user?.home_city_slug || 'bay-area');
  const [dateStr, setDateStr] = useState('');
  const [members, setMembers] = useState<DailyMemberInput[]>([]);
  const [timing, setTiming] = useState<FamilyTimingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [showAddForm, setShowAddForm] = useState(false);
  const [newName, setNewName] = useState('');
  const [newRel, setNewRel] = useState('Self');
  const [newBirthDate, setNewBirthDate] = useState('1991-04-18');
  const [newBirthTime, setNewBirthTime] = useState('07:45');
  const [newPlace, setNewPlace] = useState<{
    place_name: string;
    lat: number;
    lon: number;
    timezone?: string;
  }>({
    place_name: 'Sunnyvale, CA, US',
    lat: 37.3688,
    lon: -122.0363,
    timezone: 'America/Los_Angeles',
  });

  const [explanations, setExplanations] = useState<Record<string, { text: string; loading: boolean }>>({});
  const [checkoutOpen, setCheckoutOpen] = useState(false);

  useEffect(() => {
    trackEvent('page_view', '/daily', citySlug);
  }, [citySlug]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    fetchMyFamily(citySlug, dateStr || undefined)
      .then((res) => {
        if (!active) return;
        setMembers(res.profiles);
        setTiming(res.timing);
        if (res.timing && !dateStr) setDateStr(res.timing.date);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [user, citySlug, dateStr]);

  const handleLoadSample = async () => {
    setError('');
    setLoading(true);
    setExplanations({});
    trackEvent('sample_family_load', '/daily', citySlug);
    try {
      const res = await fetchSampleFamily(citySlug, dateStr || undefined);
      setMembers(res.sample_profiles);
      setTiming(res.timing);
      if (!dateStr) setDateStr(res.timing.date);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to compute sample family timing.');
    } finally {
      setLoading(false);
    }
  };

  const refreshGuestTiming = async (nextMembers: DailyMemberInput[], slug: string, dt?: string) => {
    if (nextMembers.length === 0) {
      setTiming(null);
      return;
    }
    setLoading(true);
    setExplanations({});
    try {
      const res = await computeFamilyTiming({
        city_slug: slug,
        date: dt || undefined,
        members: nextMembers,
      });
      setTiming(res);
      if (!dt) setDateStr(res.date);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to recalculate timing.');
    } finally {
      setLoading(false);
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (members.length >= 5) {
      setError('Up to 5 family profiles are supported per household view.');
      return;
    }
    setError('');
    if (user) {
      try {
        await saveFamilyProfile({
          name: newName.trim(),
          relationship_label: newRel,
          birth_date: newBirthDate,
          birth_time: newBirthTime,
          place_name: newPlace.place_name,
          lat: newPlace.lat,
          lon: newPlace.lon,
          timezone: newPlace.timezone,
        });
        const refreshed = await fetchMyFamily(citySlug, dateStr || undefined);
        setMembers(refreshed.profiles);
        setTiming(refreshed.timing);
        setNewName('');
        setShowAddForm(false);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Could not save family profile.');
      }
      return;
    }

    const guestMember: DailyMemberInput = {
      id: `guest-${Date.now()}`,
      name: newName.trim(),
      relationship_label: newRel,
      birth_date: newBirthDate,
      birth_time: newBirthTime,
      place_name: newPlace.place_name,
      lat: newPlace.lat,
      lon: newPlace.lon,
      timezone: newPlace.timezone,
    };
    const nextList = [...members, guestMember];
    setMembers(nextList);
    setNewName('');
    setShowAddForm(false);
    await refreshGuestTiming(nextList, citySlug, dateStr || undefined);
  };

  const handleRemoveMember = async (memberId: string) => {
    if (user && !memberId.startsWith('sample-') && !memberId.startsWith('guest-')) {
      await deleteFamilyProfile(memberId).catch(() => undefined);
      const refreshed = await fetchMyFamily(citySlug, dateStr || undefined);
      setMembers(refreshed.profiles);
      setTiming(refreshed.timing);
      return;
    }
    const nextList = members.filter((m, idx) => (m.id || `member-${idx}`) !== memberId);
    setMembers(nextList);
    await refreshGuestTiming(nextList, citySlug, dateStr || undefined);
  };

  const handleExplainMember = async (memberId: string, facts: Record<string, string | number | boolean>, defaultText: string, status: string) => {
    setExplanations((prev) => ({ ...prev, [memberId]: { text: prev[memberId]?.text || '', loading: true } }));
    trackEvent('daily_explain_click', '/daily', citySlug, { status });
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

  const activeCityName = timing?.city_label || cities.find((c) => c.slug === citySlug)?.name || 'Bay Area, CA';

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="eyebrow-row">
          <span>Tarabala + Chandrabala + Rahu Kaal Filter</span>
          <span>·</span>
          <span>Up to 5 Family Charts</span>
        </div>
        <h1 className="hero-h1">Family Daily Timing — {activeCityName}</h1>
        <p className="hero-subtitle">
          Compare Green, Amber, and Red timing across your whole household at a glance — with personal Golden Hours that never collide with Rahu Kaal.
        </p>
      </div>

      <div className="controls-bar">
        <CitySelector
          cities={cities}
          activeSlug={citySlug}
          showSearch={false}
          onSelectCitySlug={(slug) => {
            setCitySlug(slug);
            if (!user && members.length > 0) {
              void refreshGuestTiming(members, slug, dateStr || undefined);
            }
          }}
        />
        <input
          id="input-daily-date"
          type="date"
          className="text-input"
          style={{ width: 'auto', minHeight: 40, padding: '6px 12px' }}
          aria-label="Target local date"
          value={dateStr || timing?.date || ''}
          onChange={(e) => {
            const val = e.target.value;
            setDateStr(val);
            if (!user && members.length > 0 && val) {
              void refreshGuestTiming(members, citySlug, val);
            }
          }}
        />
      </div>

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
            <button
              id="btn-toggle-add-member"
              type="button"
              className="btn-secondary"
              disabled={members.length >= 5}
              onClick={() => setShowAddForm((prev) => !prev)}
            >
              <Plus size={16} />
              Add Family Member ({members.length}/5)
            </button>
          </div>

          {!user && (
            <button id="btn-daily-signin" type="button" className="btn-ghost" onClick={onOpenAuth}>
              Sign in to sync profiles across devices
            </button>
          )}
        </div>

        {showAddForm && (
          <form onSubmit={handleAddMember} style={{ marginTop: 18 }}>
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
                  className="text-input"
                  value={newBirthTime}
                  onChange={(e) => setNewBirthTime(e.target.value)}
                />
              </div>

              <div style={{ gridColumn: '1 / -1' }}>
                <PlaceAutocomplete
                  id="input-member-place"
                  label="Birth city (autocomplete)"
                  value={newPlace.place_name}
                  onSelectPlace={setNewPlace}
                />
              </div>
            </div>

            <div className="btn-row" style={{ marginTop: 14 }}>
              <button id="btn-submit-add-member" type="submit" className="btn-primary">
                Save &amp; Compute Timing
              </button>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => setShowAddForm(false)}
              >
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
          <div style={{ marginBottom: 14, display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <strong>{timing.date_display}</strong>
            <span className="metric-sub">· Tithi: {timing.day_panchang_summary.tithi}</span>
            <span className="metric-sub">· Nakshatra: {timing.day_panchang_summary.nakshatra}</span>
            <span className="metric-sub mono-num">· Rahu Kaal: {timing.day_panchang_summary.rahu_kaal}</span>
          </div>

          <section className="family-grid" aria-label="Family member daily cards">
            {timing.members.map((m, idx) => {
              const exp = explanations[m.member_id];
              return (
                <article key={m.member_id || idx} className="member-card">
                  <div className="member-card-head">
                    <div>
                      <h2 className="section-title" style={{ marginBottom: 2, fontSize: 22 }}>
                        {m.name}
                      </h2>
                      <div style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>
                        Moon: {m.natal_moon_sign} · {m.natal_nakshatra}
                      </div>
                    </div>
                    <TrafficLightBadge status={m.status} />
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

                  {exp?.text && (
                    <div id={`explain-text-${idx}`} className="explain-box">
                      {exp.text}
                    </div>
                  )}
                </article>
              );
            })}
          </section>
        </>
      )}

      <section className="editorial-card" aria-label="Founding Member Daily Pass">
        <div className="controls-bar" style={{ marginBottom: 0 }}>
          <div style={{ maxWidth: 640 }}>
            <div className="eyebrow-row">Founding Member Offer · 30-Day Refund Guarantee</div>
            <h2 className="section-title">
              Wake up to your whole family&apos;s brief at 6 AM — ${cfg.dailyFoundingPriceUsd}/yr
            </h2>
            <p style={{ margin: '0 0 8px', color: 'var(--ink-secondary)', fontSize: 14.5 }}>
              Sync up to 5 family birth charts across devices, receive one calm morning brief in local time, and get automatic Lunar Birthday reminders. Year 1 Founding rate (${cfg.dailyFoundingPriceUsd}/yr, renews at ${cfg.dailyRenewalPriceUsd}/yr) with a full 30-day no-questions refund guarantee. Available in US, Canada, and Australia.
            </p>
          </div>
          <button
            id="btn-upgrade-founding"
            type="button"
            className="btn-primary"
            onClick={() => setCheckoutOpen(true)}
          >
            Join Founding Pass — ${cfg.dailyFoundingPriceUsd}/yr
          </button>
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
