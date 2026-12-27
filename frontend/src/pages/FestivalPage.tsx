import React, { useEffect, useState } from 'react';
import { Calendar, Globe, Share2, Users } from 'lucide-react';
import { CitySelector } from '../components/CitySelector';
import { FestivalAlertBar } from '../components/FestivalAlertBar';
import { ShareCardModal } from '../components/ShareCardModal';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import { ApiError, fetchFestivalDetail } from '../lib/api';
import { navigateTo } from '../lib/router';
import type { FestivalDetailResponse, FlagshipCity } from '../types/astro';
import { NotFoundPage } from './NotFoundPage';

const SHORT_WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function formatShortIsoDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
  if (!m) return iso;
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  const dt = new Date(Date.UTC(year, month - 1, day));
  if (Number.isNaN(dt.getTime())) return iso;
  return `${SHORT_WEEKDAYS[dt.getUTCDay()]}, ${SHORT_MONTHS[dt.getUTCMonth()]} ${String(day).padStart(2, '0')}`;
}

function parseParanaDurationMinutes(win?: string): number | null {
  if (!win) return null;
  const m = /(\d{1,2}):(\d{2})\s*(AM|PM)\s*[–-]\s*(\d{1,2}):(\d{2})\s*(AM|PM)/i.exec(win);
  if (!m) return null;
  const toMins = (hhStr: string, mmStr: string, mer: string) => {
    let hh = Number(hhStr);
    const mm = Number(mmStr);
    const up = mer.toUpperCase();
    if (up === 'AM' && hh === 12) hh = 0;
    if (up === 'PM' && hh < 12) hh += 12;
    return hh * 60 + mm;
  };
  const s = toMins(m[1], m[2], m[3]);
  const e = toMins(m[4], m[5], m[6]);
  return e >= s ? e - s : null;
}

interface FestivalPageProps {
  cities: FlagshipCity[];
  festivalSlug: string;
  year: number;
  citySlug: string;
  userEmail?: string;
}

export const FestivalPage: React.FC<FestivalPageProps> = ({
  cities,
  festivalSlug,
  year,
  citySlug,
  userEmail,
}) => {
  const cfg = useBrandConfig();
  const requestKey = `${year}:${citySlug}:${festivalSlug}`;
  const [state, setState] = useState<{
    key: string;
    data: FestivalDetailResponse | null;
    error: string;
    notFound: boolean;
  }>({ key: '', data: null, error: '', notFound: false });
  const [shareOpen, setShareOpen] = useState(false);

  useEffect(() => {
    let active = true;
    fetchFestivalDetail(year, citySlug, festivalSlug)
      .then((res) => {
        if (!active) return;
        setState({ key: requestKey, data: res, error: '', notFound: false });
        trackEvent('page_view', window.location.pathname, citySlug, {
          festival: festivalSlug,
          year,
        });
      })
      .catch((err) => {
        if (!active) return;
        const isNotFound = err instanceof ApiError && (err.status === 404 || err.status === 422);
        setState({
          key: requestKey,
          data: null,
          error: err instanceof ApiError ? err.message : 'Unable to load festival dates.',
          notFound: isNotFound,
        });
      });

    return () => {
      active = false;
    };
  }, [requestKey, year, citySlug, festivalSlug]);

  const loading = state.key !== requestKey;
  const { data, error } = state;
  const activeData = !loading ? data : null;
  const activeError = !loading ? error : '';
  const isNotFound = !loading && state.notFound;

  const fallbackCityName = cities.find((c) => c.slug === citySlug)?.name || citySlug.replace(/-/g, ' ');
  const fallbackFestName = festivalSlug.replace(/-/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase());
  const fest = activeData?.festival;
  const hasTraditionSplit = Boolean(
    fest?.has_tradition_split && fest.extra.smartha_date && fest.extra.vaishnava_date
  );
  const isSolarFestival = fest?.category === 'Solar Festival' || festivalSlug === 'makar-sankranti' || festivalSlug === 'pongal';

  useEffect(() => {
    if (isNotFound) return;
    const titleCity = activeData?.city.name || fallbackCityName;
    const titleFest = fest?.name || fallbackFestName;
    document.title = `${titleFest} ${year} in ${titleCity} | ${cfg.brandName}`;
  }, [cfg.brandName, isNotFound, activeData?.city.name, fallbackCityName, fallbackFestName, fest?.name, year]);

  if (isNotFound) {
    return <NotFoundPage />;
  }

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="page-header-row">
          <div className="page-header-main">
            <div className="eyebrow-row">
              <span>US / Canada / Australia vs India Date Check</span>
              <span>·</span>
              <span>{year} Calendar</span>
            </div>
            <h1 className="hero-h1">
              {fest?.name || fallbackFestName} {year} in {activeData?.city.name || fallbackCityName}
            </h1>
            <p className="hero-subtitle">
              {isSolarFestival
                ? 'Exact local solar ingress, Punya Kala, and New Delhi (IST) comparison so your household observes on the right calendar day.'
                : 'Exact local sunrise observance date compared automatically against New Delhi (IST) so your household never fasts or celebrates on the wrong calendar day.'}
            </p>
          </div>
          <div className="page-header-actions">
            <button
              id="btn-share-whatsapp"
              type="button"
              className="btn-whatsapp"
              disabled={loading || !fest}
              onClick={() => {
                trackEvent('share_modal_open', window.location.pathname, citySlug, {
                  surface: 'festival_header',
                  festival: festivalSlug,
                  year,
                });
                setShareOpen(true);
              }}
            >
              <Share2 size={16} />
              Share on WhatsApp
            </button>
          </div>
        </div>
      </div>

      <div className="controls-bar">
        <CitySelector
          cities={cities}
          activeSlug={citySlug}
          showSearch={false}
          getCityHref={(slug) => `/${festivalSlug}/${year}/${slug}`}
          onSelectCitySlug={(nextSlug) => {
            setShareOpen(false);
            navigateTo(`/${festivalSlug}/${year}/${nextSlug}`);
          }}
        />
      </div>

      {loading && <div className="editorial-card">Computing astronomical festival observance…</div>}
      {activeError && <div className="error-banner">{activeError}</div>}

      {activeData && fest && (
        <>
          <section className="window-grid" aria-label="Local vs India date comparison">
            <div className="window-card window-card--good">
              <div className="metric-label" style={{ color: 'var(--positive-ink)' }}>
                <Calendar size={14} style={{ display: 'inline', marginRight: 5 }} />
                {hasTraditionSplit
                  ? `Local Dates (Tradition Split) — ${activeData.city.name}`
                  : `Local Date — ${activeData.city.name}`}
              </div>
              {hasTraditionSplit && fest.extra.smartha_date && fest.extra.vaishnava_date ? (
                <div style={{ margin: '8px 0 6px', display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <div className="hero-h1" style={{ fontSize: 24, margin: 0, color: 'var(--positive-ink)', lineHeight: 1.2 }}>
                    Smartha: {formatShortIsoDate(fest.extra.smartha_date)}
                  </div>
                  <div className="hero-h1" style={{ fontSize: 24, margin: 0, color: 'var(--positive-ink)', lineHeight: 1.2 }}>
                    Vaishnava: {formatShortIsoDate(fest.extra.vaishnava_date)}
                  </div>
                </div>
              ) : (
                <div className="hero-h1" style={{ fontSize: 30, margin: '8px 0 4px', color: 'var(--positive-ink)' }}>
                  {fest.date_display}
                </div>
              )}
              <p style={{ margin: 0, fontSize: 14, color: 'var(--ink-primary)' }}>
                Lunar Month: <strong>{fest.lunar_month}</strong> · Category: {fest.category}
              </p>
              {!hasTraditionSplit && fest.extra.smartha_date && fest.extra.vaishnava_date && (
                <p style={{ margin: '8px 0 0', fontSize: 13.5, color: 'var(--ink-primary)' }}>
                  Smartha: <strong className="mono-num">{formatShortIsoDate(fest.extra.smartha_date)}</strong> · Vaishnava:{' '}
                  <strong className="mono-num">{formatShortIsoDate(fest.extra.vaishnava_date)}</strong>
                </p>
              )}
              {fest.extra.parana_window && (() => {
                const durMins = parseParanaDurationMinutes(fest.extra.parana_window);
                const isNarrow = durMins !== null && durMins >= 0 && durMins <= 15;
                return (
                  <>
                    <p style={{ margin: '6px 0 0', fontSize: 13.5, color: 'var(--positive-ink)' }}>
                      {fest.extra.smartha_parana_window ? 'Vaishnava Parana: ' : 'Parana (Fast break): '}
                      <span className="mono-num">{fest.extra.parana_window}</span>
                    </p>
                    {isNarrow && (
                      <p style={{ margin: '3px 0 0', fontSize: 12.5, color: 'var(--warn-ink)' }} role="note">
                        Note: narrow Parana window ({durMins === 0 ? '<1' : durMins} min) — confirm with your local temple.
                      </p>
                    )}
                  </>
                );
              })()}
              {fest.extra.smartha_parana_window && (() => {
                const smDur = parseParanaDurationMinutes(fest.extra.smartha_parana_window);
                const isSmNarrow = smDur !== null && smDur >= 0 && smDur <= 15;
                return (
                  <>
                    <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--positive-ink)' }}>
                      Smartha Parana: <span className="mono-num">{fest.extra.smartha_parana_window}</span>
                    </p>
                    {isSmNarrow && (
                      <p style={{ margin: '3px 0 0', fontSize: 12.5, color: 'var(--warn-ink)' }} role="note">
                        Note: narrow Smartha Parana window ({smDur === 0 ? '<1' : smDur} min) — confirm with your local temple.
                      </p>
                    )}
                  </>
                );
              })()}
              {fest.extra.punya_kala && (
                <p style={{ margin: '6px 0 0', fontSize: 13.5, color: 'var(--positive-ink)' }}>
                  Punya Kala: <span className="mono-num">{fest.extra.punya_kala}</span>
                </p>
              )}
              {fest.extra.maha_punya_kala && (
                <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--positive-ink)' }}>
                  Maha Punya Kala: <span className="mono-num">{fest.extra.maha_punya_kala}</span>
                </p>
              )}
              {fest.extra.puja_window && (
                <p style={{ margin: '6px 0 0', fontSize: 13.5, color: 'var(--positive-ink)' }}>
                  Key Muhurta Window: <span className="mono-num">{fest.extra.puja_window}</span>
                </p>
              )}
            </div>

            <div className="editorial-card" style={{ marginBottom: 0 }}>
              <div className="metric-label">
                <Globe size={14} style={{ display: 'inline', marginRight: 5 }} />
                India Reference (New Delhi · IST)
              </div>
              <div className="hero-h1" style={{ fontSize: 30, margin: '8px 0 4px' }}>
                {fest.india_date_display}
              </div>
              <p style={{ margin: 0, fontSize: 14, color: 'var(--ink-secondary)' }}>
                {fest.differs_from_india
                  ? isSolarFestival
                    ? (() => {
                        const localWhen =
                          fest.extra.before_sunset === false
                            ? 'after sunset'
                            : 'before sunset';
                        const indiaWhen =
                          fest.india_before_sunset === false
                            ? 'after sunset'
                            : fest.india_before_sunset === true
                              ? 'before sunset'
                              : 'at a different local solar time';
                        const locTime = fest.start_local ? ` (${fest.start_local})` : '';
                        const inTime = fest.india_start_local ? ` (${fest.india_start_local})` : '';
                        return `Solar ingress occurs ${localWhen} in ${activeData.city.short_name}${locTime} and ${indiaWhen} in New Delhi${inTime}. Because observance follows the sunrise/sunset rule in each city, the calendar dates differ.`;
                      })()
                    : hasTraditionSplit && fest.extra.smartha_date === fest.india_date && fest.extra.vaishnava_date
                      ? `Smartha ${fest.name} matches New Delhi (${formatShortIsoDate(fest.india_date)}); Vaishnava observes ${formatShortIsoDate(fest.extra.vaishnava_date)} locally in ${activeData.city.short_name}.`
                      : `Observance follows which tithi is active at local sunrise${fest.extra.parana_window ? ' (and pre-dawn Arunodaya for Vaishnava Ekadashi)' : ''} in ${activeData.city.short_name}, rather than New Delhi (IST) sunrise.`
                  : hasTraditionSplit && fest.extra.smartha_date && fest.extra.vaishnava_date
                    ? `Vaishnava ${fest.name} falls on ${formatShortIsoDate(fest.extra.vaishnava_date)} in both ${activeData.city.short_name} and New Delhi this year (Smartha observes ${formatShortIsoDate(fest.extra.smartha_date)} locally).`
                    : `${fest.name} falls on the same Gregorian calendar date in ${activeData.city.short_name} and New Delhi this year.`}
              </p>
              {fest.start_local && (
                <p style={{ margin: '8px 0 0', fontSize: 13, color: 'var(--ink-muted)' }}>
                  {isSolarFestival ? 'Solar ingress (local): ' : 'Astronomical onset (local): '}
                  <span className="mono-num">{fest.start_local}</span>
                </p>
              )}
              {fest.end_local && (
                <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--ink-muted)' }}>
                  Tithi ends (local): <span className="mono-num">{fest.end_local}</span>
                </p>
              )}
              {fest.india_start_local && (
                <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--ink-muted)' }}>
                  India timing (IST):{' '}
                  <span className="mono-num">
                    {fest.india_start_local}
                    {fest.india_end_local ? ` – ${fest.india_end_local}` : ''}
                  </span>
                </p>
              )}
            </div>
          </section>

          <div className="info-banner" role="note">
            <span>
              <strong>Note:</strong> Computed using NASA JPL DE440s ephemeris (Lahiri ayanamsha). Individual temples, Smartha, Vaishnava, and ISKCON calendars may follow minor regional variations.
            </span>
          </div>

          <FestivalAlertBar
            citySlug={activeData.city.slug}
            cityShortName={activeData.city.short_name}
            country={activeData.city.country}
            userEmail={userEmail}
            sourceRoute={`/${festivalSlug}/${year}/${activeData.city.slug}`}
          />

          {activeData.matches.length > 1 && (
            <section className="editorial-card" aria-label="Full year observance dates">
              <h2 className="section-title">All {year} Dates for {activeData.city.name}</h2>
              <p style={{ margin: '0 0 10px', fontSize: 13, color: 'var(--ink-muted)' }}>
                Where Smartha and Vaishnava dates differ, the local column shows the Vaishnava date and Notes lists both.
              </p>
              <div className="hora-table-wrap">
                <table className="hora-table">
                  <thead>
                    <tr>
                      <th>Festival / Ekadashi</th>
                      <th>Local Date ({activeData.city.short_name})</th>
                      <th>India (IST)</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeData.matches.map((m) => (
                      <tr key={m.cycle_uid}>
                        <td><strong>{m.name}</strong></td>
                        <td className="mono-num">{m.date_display}</td>
                        <td className="mono-num">{m.india_date_display}</td>
                        <td>{m.split_note || m.extra.parana_window || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="editorial-card editorial-card--subtle">
            <div className="btn-row">
              <button
                id="btn-share-whatsapp-bottom"
                type="button"
                className="btn-secondary"
                onClick={() => {
                  trackEvent('share_modal_open', window.location.pathname, citySlug, {
                    surface: 'festival_bottom',
                    festival: festivalSlug,
                    year,
                  });
                  setShareOpen(true);
                }}
              >
                <Share2 size={16} />
                Share {activeData.city.short_name} Date Card
              </button>
              <a
                href="/daily?add=1"
                className="btn-primary"
                onClick={(e) => {
                  e.preventDefault();
                  trackEvent('cta_click', window.location.pathname, citySlug, {
                    target: 'festival_check_dob_free',
                    festival: festivalSlug,
                  });
                  navigateTo('/daily?add=1');
                }}
              >
                <Users size={16} />
                Check Your DOB (1 Free)
              </a>
            </div>
          </section>

          {(() => {
            const sharePageUrl = `${window.location.origin}/${festivalSlug}/${year}/${activeData.city.slug}`;
            const shortLocal = fest.date_display.replace(/,\s*\d{4}$/, '');
            const shortIndia = fest.india_date_display.replace(/,\s*\d{4}$/, '');
            const extraDetail = fest.extra.parana_window
              ? ` · Parana: ${fest.extra.parana_window}`
              : fest.extra.punya_kala
                ? ` · Punya Kala: ${fest.extra.punya_kala}`
                : fest.extra.transition_instant
                  ? ` · Ingress: ${fest.extra.transition_instant}`
                  : '';
            const customShareText = hasTraditionSplit && fest.extra.smartha_date && fest.extra.vaishnava_date
              ? `${fest.name} ${year} in ${activeData.city.name}: Smartha ${formatShortIsoDate(fest.extra.smartha_date)} · Vaishnava ${formatShortIsoDate(fest.extra.vaishnava_date)} (India: ${shortIndia})${extraDetail} ${sharePageUrl}`
              : fest.differs_from_india
                ? `${fest.name} ${year} — ${activeData.city.name}: ${shortLocal} vs India: ${shortIndia}${extraDetail} ${sharePageUrl}`
                : `${fest.name} ${year} in ${activeData.city.name}: ${shortLocal} (matches India)${extraDetail} ${sharePageUrl}`;
            return (
              <ShareCardModal
                open={shareOpen}
                citySlug={activeData.city.slug}
                cityLabel={activeData.city.name}
                dateStr={fest.date}
                dateDisplay={fest.date_display}
                tithiName={fest.name}
                rahuKaal=""
                modalTitle={`${fest.name} ${year} Card`}
                customCardUrl={`/api/festivals/${year}/${encodeURIComponent(activeData.city.slug)}/${encodeURIComponent(festivalSlug)}/card.png`}
                customSharePageUrl={sharePageUrl}
                customShareText={customShareText}
                customDownloadFilename={`${festivalSlug}-${year}-${activeData.city.slug}.png`}
                onClose={() => setShareOpen(false)}
              />
            );
          })()}
        </>
      )}
    </div>
  );
};
