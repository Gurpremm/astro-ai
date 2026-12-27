import React, { useEffect, useState } from 'react';
import { CheckCircle2, FileText, ShieldCheck, Users } from 'lucide-react';
import { CheckoutModal } from '../components/CheckoutModal';
import { PlaceAutocomplete } from '../components/PlaceAutocomplete';
import { VedicChartSVG } from '../components/VedicChartSVG';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import { ApiError, checkManglik, matchManglik } from '../lib/api';
import type {
  AuthUser,
  ManglikCheckResponse,
  ManglikMatchResponse,
  ManglikPersonInput,
} from '../types/astro';

interface ManglikPageProps {
  user: AuthUser | null;
}

const DEFAULT_PRIMARY: ManglikPersonInput = {
  name: 'Jaswinder Kaur',
  gender: 'Female',
  birth_date: '1969-01-02',
  birth_time: '19:30',
  place_name: 'Jalandhar, Punjab, India',
  lat: 31.32556,
  lon: 75.57917,
  timezone: 'Asia/Kolkata',
};

const EMPTY_PERSON: ManglikPersonInput = {
  name: '',
  gender: 'Not specified',
  birth_date: '',
  birth_time: '',
  place_name: '',
  lat: Number.NaN,
  lon: Number.NaN,
  timezone: '',
};

const getGrahaDms = (res: ManglikCheckResponse | ManglikMatchResponse['primary'] | null | undefined, graha: string): string => {
  const hit = res?.d1_tables?.grahas?.find((g) => g.graha === graha);
  return hit?.dms ? hit.dms : '';
};

export const ManglikPage: React.FC<ManglikPageProps> = ({ user }) => {
  const cfg = useBrandConfig();
  const [primary, setPrimary] = useState<ManglikPersonInput>(EMPTY_PERSON);
  const [partnerEnabled, setPartnerEnabled] = useState(false);
  const [partner, setPartner] = useState<ManglikPersonInput>(EMPTY_PERSON);
  const [chartStyle, setChartStyle] = useState<'north' | 'south'>('north');

  const [singleResult, setSingleResult] = useState<ManglikCheckResponse | null>(null);
  const [matchResult, setMatchResult] = useState<ManglikMatchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [isSampleResult, setIsSampleResult] = useState(false);
  const [inputsDirty, setInputsDirty] = useState(false);
  const [primaryTimeUnknown, setPrimaryTimeUnknown] = useState(false);
  const [partnerTimeUnknown, setPartnerTimeUnknown] = useState(false);
  const [primaryPlaceUnresolved, setPrimaryPlaceUnresolved] = useState(false);
  const [partnerPlaceUnresolved, setPartnerPlaceUnresolved] = useState(false);
  const [sampleResetSeq, setSampleResetSeq] = useState(0);
  const [lastSubmitted, setLastSubmitted] = useState<{
    primary: ManglikPersonInput;
    partner: ManglikPersonInput | null;
    primaryTimeUnknown: boolean;
    partnerTimeUnknown: boolean;
  } | null>(null);
  const waitlistMode = cfg.configLoaded && !cfg.stripeConfigured;

  useEffect(() => {
    trackEvent('page_view', '/manglik');
  }, []);

  useEffect(() => {
    document.title = `Manglik Dosha & Cancellation Check | ${cfg.brandName}`;
  }, [cfg.brandName]);

  const runCheck = async (p: ManglikPersonInput, withPartner: boolean, q: ManglikPersonInput, sample = false) => {
    setError('');
    setLoading(true);
    try {
      const payloadPrimary = { ...p, name: p.name.trim() || 'Primary Chart' };
      if (withPartner) {
        trackEvent('manglik_match', '/manglik');
        const res = await matchManglik({
          primary: payloadPrimary,
          partner: { ...q, name: q.name.trim() || 'Partner Chart' },
        });
        setMatchResult(res);
        setSingleResult(null);
        setIsSampleResult(false);
        setInputsDirty(false);
        setLastSubmitted({
          primary: payloadPrimary,
          partner: { ...q, name: q.name.trim() || 'Partner Chart' },
          primaryTimeUnknown: sample ? false : primaryTimeUnknown,
          partnerTimeUnknown: sample ? false : partnerTimeUnknown,
        });
      } else {
        trackEvent('manglik_check', '/manglik', '', { is_sample: sample });
        const res = await checkManglik(payloadPrimary);
        setSingleResult(res);
        setMatchResult(null);
        setIsSampleResult(sample);
        setInputsDirty(false);
        setLastSubmitted({
          primary: payloadPrimary,
          partner: null,
          primaryTimeUnknown: sample ? false : primaryTimeUnknown,
          partnerTimeUnknown: false,
        });
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to evaluate birth chart right now.');
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const pMissingCoords = !Number.isFinite(primary.lat) || !Number.isFinite(primary.lon);
    const qMissingCoords = partnerEnabled && (!Number.isFinite(partner.lat) || !Number.isFinite(partner.lon));
    if (primaryPlaceUnresolved || pMissingCoords || (partnerEnabled && (partnerPlaceUnresolved || qMissingCoords))) {
      setError('Please select a matching birth city from the dropdown suggestions before checking.');
      return;
    }
    void runCheck(primary, partnerEnabled, partner, false);
  };

  const handleLoadSample = () => {
    setPrimary(DEFAULT_PRIMARY);
    setPartnerEnabled(false);
    setPrimaryTimeUnknown(false);
    setPartnerTimeUnknown(false);
    setPrimaryPlaceUnresolved(false);
    setPartnerPlaceUnresolved(false);
    setSampleResetSeq((s) => s + 1);
    void runCheck(DEFAULT_PRIMARY, false, partner, true);
  };

  const updatePrimary = (next: ManglikPersonInput) => {
    setPrimary(next);
    if (singleResult || matchResult) setInputsDirty(true);
  };

  const updatePartner = (next: ManglikPersonInput) => {
    setPartner(next);
    if (singleResult || matchResult) setInputsDirty(true);
  };

  const activePrimary = matchResult?.primary || singleResult;
  const activeManglik = activePrimary?.manglik;
  const partnerResult = matchResult?.partner;
  const partnerManglik = partnerResult?.manglik;
  const primaryDisplayName = String(activePrimary?.meta?.name || 'Primary Chart');
  const primaryPlace = String(activePrimary?.meta?.place_name || '');
  const primaryTz = String(activePrimary?.meta?.timezone || '');
  const primaryTriggeredCount = activeManglik
    ? activeManglik.cancellation_rules.filter((r) => r.triggered).length
    : 0;
  const hasValidCoord = (v: unknown) => v !== null && v !== undefined && v !== '' && Number.isFinite(Number(v));
  const isSamePersonWarning = Boolean(
    matchResult &&
      partnerResult &&
      activePrimary?.meta?.birth_date &&
      activePrimary?.meta?.birth_date === partnerResult.meta?.birth_date &&
      String(activePrimary?.meta?.birth_time || '').slice(0, 5) ===
        String(partnerResult.meta?.birth_time || '').slice(0, 5) &&
      hasValidCoord(activePrimary?.meta?.lat) &&
      hasValidCoord(activePrimary?.meta?.lon) &&
      hasValidCoord(partnerResult?.meta?.lat) &&
      hasValidCoord(partnerResult?.meta?.lon) &&
      Math.abs(Number(activePrimary?.meta?.lat) - Number(partnerResult?.meta?.lat)) < 0.05 &&
      Math.abs(Number(activePrimary?.meta?.lon) - Number(partnerResult?.meta?.lon)) < 0.05
  );
  const isMildOrClear = (sev: string) =>
    sev === 'None' || sev.startsWith('Cancelled') || sev.startsWith('Mild');
  const retroMap: Record<string, boolean> = {};
  for (const g of activePrimary?.d1_tables?.grahas || []) {
    if (g.retrograde) retroMap[g.graha] = true;
  }

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="eyebrow-row">
          <span>Classical BPHS &amp; Phaladeepika Rules</span>
          <span>·</span>
          <span>Zero Remedies or Fear-Mongering</span>
        </div>
        <h1 className="hero-h1">Free Manglik Dosha &amp; Cancellation Second Opinion</h1>
        <p className="hero-subtitle">
          Many people told they are &ldquo;Manglik&rdquo; have classic cancellation rules active in their chart. Check Mars across Lagna, Moon, and Venus using classical Jyotish principles (BPHS, Phaladeepika &amp; Muhurta Chintamani) on your Whole-Sign D1 chart.
        </p>
      </div>

      <section className="editorial-card" aria-label="Birth chart details">
        <form onSubmit={handleSubmit}>
          <div className="form-grid">
            <div className="field-group">
              <label className="field-label" htmlFor="input-manglik-name">
                Name (optional)
              </label>
              <input
                id="input-manglik-name"
                type="text"
                className="text-input"
                placeholder="e.g., Ananya"
                value={primary.name}
                onChange={(e) => updatePrimary({ ...primary, name: e.target.value })}
              />
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="input-manglik-dob">
                Birth date
              </label>
              <input
                id="input-manglik-dob"
                type="date"
                required
                className="text-input"
                value={primary.birth_date}
                onChange={(e) => updatePrimary({ ...primary, birth_date: e.target.value })}
              />
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="input-manglik-time">
                Birth time (exact)
              </label>
              <input
                id="input-manglik-time"
                type="time"
                required
                disabled={primaryTimeUnknown}
                className="text-input"
                value={primary.birth_time}
                onChange={(e) => updatePrimary({ ...primary, birth_time: e.target.value })}
              />
              <label
                htmlFor="checkbox-manglik-time-unknown"
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 4, cursor: 'pointer' }}
              >
                <input
                  id="checkbox-manglik-time-unknown"
                  type="checkbox"
                  checked={primaryTimeUnknown}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setPrimaryTimeUnknown(checked);
                    if (checked) {
                      updatePrimary({ ...primary, birth_time: '12:00' });
                    } else if (singleResult || matchResult) {
                      setInputsDirty(true);
                    }
                  }}
                />
                Birth time unknown (estimate using 12:00 noon — Chandra/Moon check only)
              </label>
            </div>

            <PlaceAutocomplete
              key={`p1-${sampleResetSeq}`}
              id="input-manglik-place"
              label="Birth place"
              required
              placeholder="e.g., Sunnyvale, CA or Jalandhar, India"
              value={primary.place_name}
              onUnresolvedChange={(u) => {
                setPrimaryPlaceUnresolved(u);
                if (u && (singleResult || matchResult)) setInputsDirty(true);
                if (!u) setError('');
              }}
              onSelectPlace={(p) => {
                setError('');
                updatePrimary({
                  ...primary,
                  place_name: p.place_name,
                  lat: p.lat,
                  lon: p.lon,
                  timezone: p.timezone,
                });
              }}
            />
          </div>

          {partnerEnabled && (
            <div style={{ marginTop: 18, paddingTop: 16, borderTop: '1px solid var(--border-hairline)' }}>
              <h2 className="section-title" style={{ fontSize: 19, marginBottom: 10 }}>
                Partner Birth Details (Mutual Balance Check)
              </h2>
              <div className="form-grid">
                <div className="field-group">
                  <label className="field-label" htmlFor="input-partner-name">
                    Partner name
                  </label>
                  <input
                    id="input-partner-name"
                    type="text"
                    className="text-input"
                    value={partner.name}
                    onChange={(e) => updatePartner({ ...partner, name: e.target.value })}
                  />
                </div>
                <div className="field-group">
                  <label className="field-label" htmlFor="input-partner-dob">
                    Partner birth date
                  </label>
                  <input
                    id="input-partner-dob"
                    type="date"
                    required
                    className="text-input"
                    value={partner.birth_date}
                    onChange={(e) => updatePartner({ ...partner, birth_date: e.target.value })}
                  />
                </div>
                <div className="field-group">
                  <label className="field-label" htmlFor="input-partner-time">
                    Partner birth time
                  </label>
                  <input
                    id="input-partner-time"
                    type="time"
                    required
                    disabled={partnerTimeUnknown}
                    className="text-input"
                    value={partner.birth_time}
                    onChange={(e) => updatePartner({ ...partner, birth_time: e.target.value })}
                  />
                  <label
                    htmlFor="checkbox-partner-time-unknown"
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 4, cursor: 'pointer' }}
                  >
                    <input
                      id="checkbox-partner-time-unknown"
                      type="checkbox"
                      checked={partnerTimeUnknown}
                      onChange={(e) => {
                        const checked = e.target.checked;
                        setPartnerTimeUnknown(checked);
                        if (checked) {
                          updatePartner({ ...partner, birth_time: '12:00' });
                        } else if (singleResult || matchResult) {
                          setInputsDirty(true);
                        }
                      }}
                    />
                    Birth time unknown (estimate using 12:00 noon — Chandra/Moon check only)
                  </label>
                </div>
                <PlaceAutocomplete
                  id="input-partner-place"
                  label="Partner birth place"
                  required
                  placeholder="e.g., Sunnyvale, CA or Jalandhar, India"
                  value={partner.place_name}
                  onUnresolvedChange={(u) => {
                    setPartnerPlaceUnresolved(u);
                    if (u && (singleResult || matchResult)) setInputsDirty(true);
                    if (!u) setError('');
                  }}
                  onSelectPlace={(p) => {
                    setError('');
                    updatePartner({
                      ...partner,
                      place_name: p.place_name,
                      lat: p.lat,
                      lon: p.lon,
                      timezone: p.timezone,
                    });
                  }}
                />
              </div>
            </div>
          )}

          <p className="form-privacy-note">
            Enter birth details above, or click Try Sample Cancelled Chart to preview. Details are computed in memory and never saved unless you sign in.
          </p>

          <div className="btn-row" style={{ marginTop: 14 }}>
            <button id="btn-check-manglik" type="submit" className="btn-primary" disabled={loading}>
              <ShieldCheck size={16} />
              {loading ? 'Checking chart…' : partnerEnabled ? 'Check Pair Compatibility' : 'Check Manglik Status'}
            </button>

            <button
              id="btn-toggle-partner"
              type="button"
              className="btn-secondary"
              onClick={() => {
                if (partnerEnabled) setPartnerPlaceUnresolved(false);
                setPartnerEnabled((v) => !v);
              }}
            >
              <Users size={16} />
              {partnerEnabled ? 'Hide Partner Form' : 'Compare Partner Chart'}
            </button>

            <button
              id="btn-manglik-sample"
              type="button"
              className="btn-ghost"
              onClick={handleLoadSample}
            >
              Try Sample Cancelled Chart
            </button>
          </div>
        </form>

        {error && <div className="error-banner">{error}</div>}
      </section>

      {activePrimary && activeManglik && (
        <>
          {inputsDirty && (
            <div id="manglik-stale-notice" className="info-banner" role="status">
              Inputs changed — click {partnerEnabled ? 'Check Pair Compatibility' : 'Check Manglik Status'} above to recalculate.
            </div>
          )}
          <section
            className="manglik-grid"
            style={inputsDirty ? { opacity: 0.55 } : undefined}
            aria-label="Manglik verification verdict"
          >
            <div className="editorial-card">
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginBottom: 6 }}>
                <span
                  id="manglik-severity-badge"
                  className={`traffic-badge ${
                    isMildOrClear(activeManglik.severity)
                      ? 'traffic-badge--green'
                      : activeManglik.severity === 'Moderate'
                        ? 'traffic-badge--amber'
                        : 'traffic-badge--red'
                  }`}
                >
                  {activeManglik.severity}
                </span>
                {isSampleResult && (
                  <span className="member-sample-pill">SAMPLE</span>
                )}
                <span className="metric-sub">
                  Ascendant (Lagna):{' '}
                  <strong>
                    {activeManglik.placements.lagna_sign || activePrimary.vargas.D1.lagna_rashi}
                  </strong>
                  {getGrahaDms(activePrimary, 'Lagna') && (
                    <span className="mono-num"> ({getGrahaDms(activePrimary, 'Lagna')})</span>
                  )}
                  {lastSubmitted?.primaryTimeUnknown ? ' [approx]' : ''}
                  {' · '}
                  Mars: <strong>{activeManglik.placements.mars_sign}</strong>
                  {getGrahaDms(activePrimary, 'Mars') && (
                    <span className="mono-num"> ({getGrahaDms(activePrimary, 'Mars')})</span>
                  )}
                </span>
              </div>
              {(primaryPlace || primaryTz) && (
                <div className="metric-sub" style={{ marginBottom: 10, fontSize: 12.5, color: 'var(--ink-muted)' }}>
                  Resolved: <strong>{primaryPlace || '—'}</strong>
                  {primaryTz ? ` (${primaryTz})` : ''}
                </div>
              )}

              <h2 className="section-title" style={{ marginBottom: 6 }}>
                {activeManglik.verdict_headline}
              </h2>
              <p style={{ marginTop: 0, color: 'var(--ink-secondary)' }}>{activeManglik.details}</p>

              <div className="mars-audit-strip" aria-label="Three-frame Mars placement audit">
                <div className="mars-audit-cell">
                  <span className="metric-label">From Lagna (D1)</span>
                  <div className="mono-num" style={{ fontWeight: 700, fontSize: 14, marginTop: 2 }}>
                    {lastSubmitted?.primaryTimeUnknown
                      ? `Approx (noon) · H${activeManglik.placements.mars_house_from_lagna}`
                      : `House ${activeManglik.placements.mars_house_from_lagna}`}
                  </div>
                  <div
                    style={{
                      fontSize: 12,
                      color: lastSubmitted?.primaryTimeUnknown
                        ? 'var(--warn-ink)'
                        : activeManglik.placements.from_lagna_dosha
                          ? 'var(--warn-ink)'
                          : 'var(--positive-ink)',
                    }}
                  >
                    {lastSubmitted?.primaryTimeUnknown
                      ? 'Unverified time'
                      : activeManglik.placements.from_lagna_dosha
                        ? 'Dosha House'
                        : 'Clear'}
                  </div>
                </div>
                <div className="mars-audit-cell">
                  <span className="metric-label">From Moon</span>
                  <div className="mono-num" style={{ fontWeight: 700, fontSize: 14, marginTop: 2 }}>
                    House {activeManglik.placements.mars_house_from_moon}
                  </div>
                  <div style={{ fontSize: 12, color: activeManglik.placements.from_moon_dosha ? 'var(--warn-ink)' : 'var(--positive-ink)' }}>
                    {activeManglik.placements.from_moon_dosha ? 'Dosha House' : 'Clear'}
                  </div>
                </div>
                <div className="mars-audit-cell">
                  <span className="metric-label">From Venus</span>
                  <div className="mono-num" style={{ fontWeight: 700, fontSize: 14, marginTop: 2 }}>
                    House {activeManglik.placements.mars_house_from_venus}
                  </div>
                  <div style={{ fontSize: 12, color: activeManglik.placements.from_venus_dosha ? 'var(--warn-ink)' : 'var(--positive-ink)' }}>
                    {activeManglik.placements.from_venus_dosha ? 'Dosha House' : 'Clear'}
                  </div>
                </div>
              </div>

              {(lastSubmitted?.primaryTimeUnknown || (matchResult && lastSubmitted?.partnerTimeUnknown)) && (() => {
                const p1Unk = Boolean(lastSubmitted?.primaryTimeUnknown);
                const p2Unk = Boolean(matchResult && lastSubmitted?.partnerTimeUnknown);
                const whichLabel =
                  p1Unk && p2Unk
                    ? 'Both charts'
                    : p1Unk
                      ? matchResult
                        ? `Primary Chart (${primaryDisplayName})`
                        : 'This chart'
                      : `Partner 2 (${String(partnerResult?.meta?.name || 'Partner Chart')})`;
                return (
                  <div id="manglik-unknown-time-notice" className="alert-banner" role="note" style={{ marginBottom: 14 }}>
                    <div>
                      <strong>{whichLabel}: approximate birth time (12:00 noon estimate).</strong>
                      <p style={{ margin: '2px 0 0', fontSize: 13 }}>
                        Ascendant (Lagna) shifts every ~2 hours, so Lagna-based Mars houses are approximate. Rely primarily on Mars from Moon (Chandra Lagna) until exact birth time is verified.
                      </p>
                    </div>
                  </div>
                );
              })()}

              {activeManglik.regional_note && (
                <div className="info-banner" style={{ marginBottom: 14 }}>
                  {activeManglik.regional_note}
                </div>
              )}

              {isSamePersonWarning && (
                <div id="manglik-same-person-warning" className="alert-banner" role="alert" style={{ marginBottom: 12 }}>
                  <div>
                    <strong>Same birth details entered for both charts.</strong>
                    <p style={{ margin: '2px 0 0', fontSize: 13 }}>
                      Replace Partner 2&apos;s date, time, or place to evaluate a real pair compatibility balance.
                    </p>
                  </div>
                </div>
              )}

              {!isSamePersonWarning && matchResult?.comparison && (
                <div
                  className={matchResult.comparison.balanced ? 'info-banner' : 'alert-banner'}
                  style={{ marginBottom: 14 }}
                >
                  <div>
                    <strong>Pair Verdict: {matchResult.comparison.status}</strong>
                    <p style={{ margin: '4px 0 0', fontSize: 13.5 }}>{matchResult.comparison.summary}</p>
                  </div>
                </div>
              )}

              {partnerResult && partnerManglik && (() => {
                const p2Triggered = partnerManglik.cancellation_rules.filter((r) => r.triggered);
                const p2Name = String(partnerResult.meta?.name || 'Partner Chart');
                const p2Place = String(partnerResult.meta?.place_name || '');
                const p2Tz = String(partnerResult.meta?.timezone || '');
                return (
                  <div
                    id="manglik-partner-summary"
                    style={{
                      border: '1px solid var(--border-hairline)',
                      borderRadius: 'var(--radius-sm)',
                      background: 'var(--bg-subtle)',
                      padding: '14px 16px',
                      marginBottom: 16,
                    }}
                  >
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', marginBottom: 6 }}>
                      <span className="metric-label">Partner 2 · {p2Name}</span>
                      <span
                        className={`traffic-badge ${
                          isMildOrClear(partnerManglik.severity)
                            ? 'traffic-badge--green'
                            : partnerManglik.severity === 'Moderate'
                              ? 'traffic-badge--amber'
                              : 'traffic-badge--red'
                        }`}
                      >
                        {partnerManglik.severity}
                      </span>
                    </div>
                    <div className="metric-sub" style={{ marginBottom: 4 }}>
                      Ascendant (Lagna):{' '}
                      <strong>{partnerManglik.placements.lagna_sign || partnerResult.vargas.D1.lagna_rashi}</strong>
                      {getGrahaDms(partnerResult, 'Lagna') && (
                        <span className="mono-num"> ({getGrahaDms(partnerResult, 'Lagna')})</span>
                      )}
                      {lastSubmitted?.partnerTimeUnknown ? ' [approx]' : ''}
                      {' · '}
                      Mars: <strong>{partnerManglik.placements.mars_sign}</strong>
                      {getGrahaDms(partnerResult, 'Mars') && (
                        <span className="mono-num"> ({getGrahaDms(partnerResult, 'Mars')})</span>
                      )}
                    </div>
                    {(p2Place || p2Tz) && (
                      <div className="metric-sub" style={{ marginBottom: 6, fontSize: 12, color: 'var(--ink-muted)' }}>
                        Resolved: <strong>{p2Place || '—'}</strong>
                        {p2Tz ? ` (${p2Tz})` : ''}
                      </div>
                    )}
                    <div style={{ fontSize: 13.5, fontWeight: 600, marginBottom: 6 }}>
                      {partnerManglik.verdict_headline}
                    </div>
                    <div style={{ fontSize: 13, color: 'var(--ink-secondary)', marginBottom: 6 }}>
                      From Lagna:{' '}
                      <strong>
                        {lastSubmitted?.partnerTimeUnknown
                          ? `Approx (noon) · H${partnerManglik.placements.mars_house_from_lagna}`
                          : `H${partnerManglik.placements.mars_house_from_lagna}`}
                      </strong>{' '}
                      (
                      {lastSubmitted?.partnerTimeUnknown
                        ? 'Unverified time'
                        : partnerManglik.placements.from_lagna_dosha
                          ? 'Dosha'
                          : 'Clear'}
                      ) · From Moon:{' '}
                      <strong>H{partnerManglik.placements.mars_house_from_moon}</strong> (
                      {partnerManglik.placements.from_moon_dosha ? 'Dosha' : 'Clear'}) · From Venus:{' '}
                      <strong>H{partnerManglik.placements.mars_house_from_venus}</strong> (
                      {partnerManglik.placements.from_venus_dosha ? 'Dosha' : 'Clear'})
                    </div>
                    <div style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>
                      {p2Triggered.length > 0
                        ? `Active exemptions (${p2Triggered.length} of 9): ${p2Triggered.map((r) => r.title).join('; ')}`
                        : partnerManglik.severity === 'Mild (Moon-2nd Only)'
                          ? '0 of 9 cancellation rules triggered — none needed (clear from Lagna, mild 2nd-from-Moon only).'
                          : !partnerManglik.present
                            ? '0 of 9 cancellation rules triggered — none needed (chart is clear).'
                            : 'Active exemptions: None triggered (0 of 9 classical rules).'}
                    </div>
                    {partnerManglik.regional_note && (
                      <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 6 }}>
                        {partnerManglik.regional_note}
                      </div>
                    )}
                    <details style={{ marginTop: 10 }}>
                      <summary style={{ fontSize: 13, fontWeight: 600, color: 'var(--ink-primary)', cursor: 'pointer' }}>
                        View Partner 2&apos;s 9 classical cancellation rules
                      </summary>
                      <ul className="rule-list" style={{ marginTop: 8 }}>
                        {partnerManglik.cancellation_rules.map((r) => (
                          <li
                            key={r.rule_id}
                            className={`rule-item ${r.triggered ? 'rule-item--triggered' : ''}`}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                              <strong style={{ fontSize: 13.5 }}>
                                {r.triggered && <CheckCircle2 size={13} style={{ display: 'inline', marginRight: 5 }} />}
                                {r.title}
                              </strong>
                              <span className="metric-label" style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>
                                {r.triggered ? 'ACTIVE EXEMPTION' : 'Not triggered'}
                              </span>
                            </div>
                            <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>{r.citation}</div>
                            {r.triggered && (
                              <div style={{ fontSize: 13, color: 'var(--ink-primary)', marginTop: 4 }}>
                                {r.explanation}
                              </div>
                            )}
                          </li>
                        ))}
                      </ul>
                    </details>
                  </div>
                );
              })()}

              <h3 style={{ fontSize: 18, marginBottom: 4 }}>
                {matchResult
                  ? primaryDisplayName && primaryDisplayName !== 'Primary Chart'
                    ? `Primary Chart (${primaryDisplayName}) — 9 Classical Cancellation Rules Evaluated`
                    : 'Primary Chart — 9 Classical Cancellation Rules Evaluated'
                  : '9 Classical Cancellation Rules Evaluated'}
              </h3>
              <p style={{ margin: '0 0 8px', fontSize: 13, color: 'var(--ink-muted)' }}>
                {primaryTriggeredCount > 0
                  ? `${primaryTriggeredCount} of 9 cancellation rules triggered.`
                  : activeManglik.severity === 'Mild (Moon-2nd Only)'
                    ? '0 of 9 cancellation rules triggered — none needed because Mars is already clear from Lagna (mild 2nd-from-Moon placement only).'
                    : !activeManglik.present
                      ? '0 of 9 cancellation rules triggered — none needed because this chart is clear from both Lagna and Moon.'
                      : '0 of 9 cancellation rules triggered.'}
              </p>
              <ul className="rule-list">
                {activeManglik.cancellation_rules.map((r) => (
                  <li
                    key={r.rule_id}
                    className={`rule-item ${r.triggered ? 'rule-item--triggered' : ''}`}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <strong style={{ fontSize: 14 }}>
                        {r.triggered && <CheckCircle2 size={14} style={{ display: 'inline', marginRight: 5 }} />}
                        {r.title}
                      </strong>
                      <span className="metric-label" style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>
                        {r.triggered ? 'ACTIVE EXEMPTION' : 'Not triggered'}
                      </span>
                    </div>
                    <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginTop: 2 }}>{r.citation}</div>
                    {r.triggered && (
                      <div style={{ fontSize: 13.5, color: 'var(--ink-primary)', marginTop: 4 }}>
                        {r.explanation}
                      </div>
                    )}
                  </li>
                ))}
              </ul>

              <p style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginTop: 14, marginBottom: 0 }}>
                {activeManglik.ethics_note}
              </p>
            </div>

            <div className="editorial-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <h2 className="section-title" style={{ margin: 0 }}>
                  D1 Rashi Chart
                </h2>
                <div className="btn-row" style={{ gap: 6 }}>
                  <button
                    type="button"
                    className={`city-chip ${chartStyle === 'north' ? 'city-chip--active' : ''}`}
                    style={{ minHeight: 34, padding: '4px 10px' }}
                    onClick={() => setChartStyle('north')}
                  >
                    North
                  </button>
                  <button
                    type="button"
                    className={`city-chip ${chartStyle === 'south' ? 'city-chip--active' : ''}`}
                    style={{ minHeight: 34, padding: '4px 10px' }}
                    onClick={() => setChartStyle('south')}
                  >
                    South
                  </button>
                </div>
              </div>

              <VedicChartSVG
                chart={activePrimary.vargas.D1}
                style={chartStyle}
                labelMode="vedic"
                retrogradeMap={retroMap}
              />

              <div style={{ marginTop: 16, paddingTop: 14, borderTop: '1px solid var(--border-hairline)', fontSize: 13.5 }}>
                <div>
                  <strong>D9 Navamsha Mars:</strong> {activeManglik.d9_context.mars_sign}
                  {activeManglik.d9_context.mars_dignity && activeManglik.d9_context.mars_dignity !== '-'
                    ? ` (${activeManglik.d9_context.mars_dignity}${activeManglik.d9_context.mars_vargottama ? ', Vargottama' : ''})`
                    : activeManglik.d9_context.mars_vargottama
                      ? ' (Vargottama)'
                      : ''}
                </div>
                <div>
                  <strong>Active Dasha:</strong> {activeManglik.dasha_context.summary}
                </div>
              </div>
            </div>
          </section>

          <section className="editorial-card editorial-card--subtle" aria-label="Download Second Opinion PDF">
            <div className="controls-bar" style={{ marginBottom: 0 }}>
              <div style={{ maxWidth: 640 }}>
                <div className="eyebrow-row">Shareable Family Report · ${cfg.manglikPriceUsd} One-Time</div>
                <h2 className="section-title">Download the ~6-Page Manglik Second Opinion PDF</h2>
                <p style={{ margin: 0, color: 'var(--ink-secondary)', fontSize: 14.5 }}>
                  Includes Lagna/Moon/Venus chart diagrams, all 9 classical cancellation rules, Navamsha D9 Mars/Venus dignity, active Dasha context, and calm family talking points —{' '}
                  {waitlistMode
                    ? 'early access (no card today) with a 30-day refund guarantee once billing opens.'
                    : 'backed by our 30-day full refund guarantee.'}
                </p>
              </div>

              <button
                id="btn-buy-manglik-pdf"
                type="button"
                className="btn-primary"
                disabled={inputsDirty}
                onClick={() => {
                  trackEvent('paywall_open', '/manglik', '', {
                    product_code: 'manglik_pdf',
                    trigger: 'manglik_pdf_card',
                  });
                  setCheckoutOpen(true);
                }}
              >
                <FileText size={16} />
                {inputsDirty
                  ? 'Recalculate above to update PDF'
                  : waitlistMode
                    ? `Reserve Second Opinion PDF — $${cfg.manglikPriceUsd}`
                    : `Get Second Opinion PDF — $${cfg.manglikPriceUsd}`}
              </button>
            </div>
          </section>

          <CheckoutModal
            open={checkoutOpen}
            productCode="manglik_pdf"
            defaultEmail={user?.email || ''}
            manglikPayload={{
              primary: lastSubmitted?.primary || { ...primary, name: primary.name.trim() || 'Primary Chart' },
              partner: lastSubmitted ? lastSubmitted.partner : null,
              chart_style: chartStyle,
              language: 'english',
            }}
            onClose={() => setCheckoutOpen(false)}
          />
        </>
      )}
    </div>
  );
};
