import React, { useEffect, useRef, useState } from 'react';
import { Calendar, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Share2, Sparkles } from 'lucide-react';
import { CitySelector } from '../components/CitySelector';
import { FamilyPackSpotlight } from '../components/FamilyPackSpotlight';
import { FestivalAlertBar } from '../components/FestivalAlertBar';
import { ShareCardModal } from '../components/ShareCardModal';
import { SolarTimeline } from '../components/SolarTimeline';
import { WeekStrip } from '../components/WeekStrip';
import { useBrandConfig } from '../config/brand';
import { trackEvent } from '../lib/analytics';
import { ApiError, fetchCityPanchang, fetchCoordsPanchang } from '../lib/api';
import { NotFoundPage } from './NotFoundPage';
import {
  buildCityRequestKey,
  cityTodayIso,
  peekCachedPanchang,
  prefetchCityPanchang,
  prefetchCityWeek,
  saveGuestCitySlug,
  setCachedPanchang,
  shiftDateIso,
  touchCachedPanchang,
} from '../lib/panchangCache';
import { navigateTo } from '../lib/router';
import type { FlagshipCity, PanchangResponse } from '../types/astro';

interface PanchangPageProps {
  cities: FlagshipCity[];
  initialCitySlug: string;
  userEmail?: string;
  isFoundingMember?: boolean;
}

export const PanchangPage: React.FC<PanchangPageProps> = ({
  cities,
  initialCitySlug,
  userEmail,
  isFoundingMember = false,
}) => {
  const cfg = useBrandConfig();
  const normalizedRouteCity = initialCitySlug || 'bay-area';
  const [customState, setCustomState] = useState<{
    routeCity: string;
    place: {
      name: string;
      lat: number;
      lon: number;
      timezone?: string;
    };
  } | null>(null);
  const [dateState, setDateState] = useState<{ routeKey: string; value: string }>({
    routeKey: '',
    value: '',
  });
  const citySlug = normalizedRouteCity;
  const customPlace = customState && customState.routeCity === normalizedRouteCity ? customState.place : null;
  const activeRouteKey = customPlace
    ? `coords:${customPlace.lat}:${customPlace.lon}:${customPlace.timezone || ''}`
    : `city:${citySlug}`;
  const dateStr = dateState.routeKey === activeRouteKey ? dateState.value : '';
  const isTodayRequest = !dateStr;
  const requestKey = `${activeRouteKey}:${dateStr}`;

  const [fetchState, setFetchState] = useState<{
    key: string;
    data: PanchangResponse | null;
    error: string;
    notFound: boolean;
  }>({ key: '', data: null, error: '', notFound: false });
  const [showHoras, setShowHoras] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const lastTrackedRouteRef = useRef<string>('');

  const customLat = customPlace?.lat;
  const customLon = customPlace?.lon;
  const customTz = customPlace?.timezone;
  const customName = customPlace?.name;

  useEffect(() => {
    if (lastTrackedRouteRef.current === activeRouteKey) return;
    lastTrackedRouteRef.current = activeRouteKey;
    trackEvent(
      'page_view',
      window.location.pathname,
      customLat !== undefined ? 'custom_coords' : citySlug
    );
  }, [activeRouteKey, citySlug, customLat]);

  useEffect(() => {
    let active = true;
    const cached = peekCachedPanchang(requestKey, isTodayRequest);
    if (cached) {
      touchCachedPanchang(requestKey);
      return;
    }

    const req =
      customLat !== undefined && customLon !== undefined && customName !== undefined
        ? fetchCoordsPanchang({
            lat: customLat,
            lon: customLon,
            timezone: customTz,
            city_label: customName,
            date: dateStr || undefined,
          })
        : fetchCityPanchang(citySlug, dateStr || undefined);

    req
      .then((res) => {
        if (!active) return;
        setCachedPanchang(requestKey, res);
        setFetchState({ key: requestKey, data: res, error: '', notFound: false });
      })
      .catch((err) => {
        if (!active) return;
        const isNotFound = customLat === undefined && err instanceof ApiError && err.status === 404;
        setFetchState((prev) => ({
          key: requestKey,
          data: isNotFound ? null : prev.data,
          error: err instanceof Error ? err.message : 'Unable to load Panchang.',
          notFound: isNotFound,
        }));
      });

    return () => {
      active = false;
    };
  }, [requestKey, citySlug, customLat, customLon, customTz, customName, dateStr, isTodayRequest]);

  const cachedNow = peekCachedPanchang(requestKey, isTodayRequest);
  const data = cachedNow ?? fetchState.data;
  const loading = !cachedNow && fetchState.key !== requestKey;
  const error = cachedNow ? '' : fetchState.key === requestKey ? fetchState.error : '';
  const isNotFound = !cachedNow && !customPlace && fetchState.key === requestKey && fetchState.notFound;

  const currentDataDate = data?.date;
  const activeCityObj = cities.find((c) => c.slug === citySlug);
  const activeDisplayCity = customPlace
    ? customPlace.name
    : activeCityObj?.name || data?.city_label || 'Bay Area, CA';
  const activeCityShort = activeCityObj?.short_name || activeDisplayCity.split(',')[0];
  const activeCityCountry = activeCityObj?.country || 'US';

  useEffect(() => {
    if (isNotFound) return;
    document.title = `${activeDisplayCity} Panchang — Tithi, Nakshatra & Rahu Kaal | ${cfg.brandName}`;
  }, [activeDisplayCity, cfg.brandName, isNotFound]);

  const isCustomPlace = customPlace !== null;
  const weekBaseDate = cityTodayIso(
    isCustomPlace
      ? customPlace.timezone || (fetchState.key === requestKey ? data?.timezone : undefined)
      : activeCityObj?.timezone || data?.timezone
  );

  // Silently prefetch full 7-day strip in 1 background call (+ adjacent day when outside strip)
  useEffect(() => {
    if (isCustomPlace || !currentDataDate || loading) return;
    const timer = window.setTimeout(() => {
      prefetchCityWeek(citySlug, weekBaseDate);
      const nextIso = shiftDateIso(currentDataDate, 1);
      const stripEndIso = shiftDateIso(weekBaseDate, 6);
      if (currentDataDate < weekBaseDate || currentDataDate >= stripEndIso) {
        prefetchCityPanchang(citySlug, nextIso === weekBaseDate ? '' : nextIso);
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [isCustomPlace, citySlug, currentDataDate, loading, weekBaseDate]);

  const cachedTodayData = !isCustomPlace
    ? peekCachedPanchang(buildCityRequestKey(citySlug, ''), true)
    : undefined;
  const weekFestivals = loading
    ? []
    : cachedTodayData?.upcoming_festivals ?? data?.upcoming_festivals;

  const t0 = data?.tithis?.[0];
  const n0 = data?.nakshatras?.[0];
  const y0 = data?.yogas?.[0];
  const k0 = data?.karanas?.[0];
  const m0 = data?.moon_rashis?.[0];

  const featuredFestival =
    data?.upcoming_festivals?.find((f) => f.differs_from_india || f.has_tradition_split) ||
    data?.upcoming_festivals?.[0];

  const effectiveSlugForLinks = customPlace ? 'bay-area' : citySlug;

  if (isNotFound) {
    return <NotFoundPage />;
  }

  const quickFestivals2027 = [
    { slug: 'saphala-ekadashi', label: 'Saphala Ekadashi' },
    { slug: 'makar-sankranti', label: 'Makar Sankranti' },
    { slug: 'vasant-panchami', label: 'Vasant Panchami' },
    { slug: 'maha-shivaratri', label: 'Maha Shivaratri' },
    { slug: 'holi', label: 'Holi' },
    { slug: 'diwali', label: 'Diwali' },
  ];

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="page-header-row">
          <div className="page-header-main">
            <div className="eyebrow-row">
              <span>Local Sunrise Calculation</span>
              <span>·</span>
              <span>Zero Ads</span>
              {data?.tz_abbr && (
                <>
                  <span>·</span>
                  <span className="mono-num">{data.tz_abbr}</span>
                </>
              )}
              <span className="updating-indicator" role="status" aria-live="polite">
                {loading && data ? '· Updating…' : ''}
              </span>
            </div>
            <h1 className="hero-h1">
              {activeDisplayCity} Panchang — {data?.date_display || dateStr || 'Today'}
            </h1>
            <p className="hero-subtitle">
              Daily Tithi, Nakshatra, and Rahu Kaal in local time.
            </p>
          </div>
          <div className="page-header-actions panchang-page-header-actions">
            <button
              id="btn-share-whatsapp"
              type="button"
              className="btn-whatsapp"
              disabled={!data || loading}
              onClick={() => {
                trackEvent('share_modal_open', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                  surface: 'panchang_header',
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
          activeSlug={customPlace ? '' : citySlug}
          getCityHref={(slug) => `/panchang/${slug}`}
          onSelectCitySlug={(slug) => {
            setCustomState(null);
            setDateState({ routeKey: `city:${slug}`, value: '' });
            saveGuestCitySlug(slug);
            trackEvent('city_switch', `/panchang/${slug}`, slug);
            navigateTo(`/panchang/${slug}`);
          }}
          onSelectCustomPlace={(place) => {
            setCustomState({ routeCity: normalizedRouteCity, place });
            setDateState({
              routeKey: `coords:${place.lat}:${place.lon}:${place.timezone || ''}`,
              value: '',
            });
            trackEvent('city_switch', window.location.pathname, 'custom_coords');
          }}
        />

        <div className="date-stepper" aria-label="Choose Panchang date">
          <button
            id="btn-prev-day"
            type="button"
            className="step-btn"
            aria-label="Previous day"
            disabled={!data}
            onClick={() => {
              const base = dateStr || data?.date;
              if (base) {
                trackEvent('date_change', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                  source: 'prev',
                });
                setDateState({ routeKey: activeRouteKey, value: shiftDateIso(base, -1) });
              }
            }}
          >
            <ChevronLeft size={16} />
          </button>
          <button
            id="btn-today"
            type="button"
            className="step-btn"
            onClick={() => {
              trackEvent('date_change', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                source: 'today',
              });
              setDateState({ routeKey: activeRouteKey, value: '' });
            }}
          >
            Today
          </button>
          <input
            id="input-panchang-date"
            type="date"
            className="date-input"
            aria-label="Pick Gregorian date"
            value={dateStr || data?.date || ''}
            onChange={(e) => {
              if (e.target.value) {
                trackEvent('date_change', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                  source: 'picker',
                });
                setDateState({ routeKey: activeRouteKey, value: e.target.value });
              }
            }}
          />
          <button
            id="btn-next-day"
            type="button"
            className="step-btn"
            aria-label="Next day"
            disabled={!data}
            onClick={() => {
              const base = dateStr || data?.date;
              if (base) {
                trackEvent('date_change', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                  source: 'next',
                });
                setDateState({ routeKey: activeRouteKey, value: shiftDateIso(base, 1) });
              }
            }}
          >
            <ChevronRight size={16} />
          </button>
        </div>
      </div>

      {data && (
        <WeekStrip
          baseDateIso={weekBaseDate}
          selectedDateIso={dateStr || data.date}
          festivals={weekFestivals}
          onSelectDate={(iso) => {
            const baseMs = Date.parse(`${weekBaseDate}T00:00:00Z`);
            const pickMs = Date.parse(`${iso}T00:00:00Z`);
            const offsetDays = Number.isFinite(pickMs - baseMs) ? Math.round((pickMs - baseMs) / 86_400_000) : 0;
            trackEvent('date_change', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
              source: 'week_strip',
              offset_days: offsetDays,
            });
            setDateState({ routeKey: activeRouteKey, value: iso === weekBaseDate ? '' : iso });
          }}
          onPrefetchDate={
            customPlace
              ? undefined
              : (iso) => prefetchCityPanchang(citySlug, iso === weekBaseDate ? '' : iso)
          }
        />
      )}

      {error && <div className="error-banner">{error}</div>}

      {loading && !data ? (
        <div className="editorial-card">
          <p style={{ margin: 0, color: 'var(--ink-secondary)' }}>Computing local sunrise Panchang…</p>
        </div>
      ) : null}

      {data && (
        <div
          className={loading ? 'panchang-content is-updating' : 'panchang-content'}
          aria-busy={loading}
          inert={loading || undefined}
        >
          <section className="editorial-card" aria-label="Today's Solar Timeline and 5 Vedic Limbs">
            <SolarTimeline data={data} />

            <div className="inline-dob-hook">
              <span>
                Is <strong>{n0?.name || 'today'}</strong> Green, Amber, or Red for your birth star?
              </span>
              <a
                id="link-inline-dob-hook"
                href="/daily?add=1"
                className="inline-dob-hook-link"
                onClick={(e) => {
                  e.preventDefault();
                  trackEvent('cta_click', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                    target: 'inline_timeline_dob_hook',
                  });
                  navigateTo('/daily?add=1');
                }}
              >
                Check 1 DOB free →
              </a>
            </div>

            <div className="sun-strip">
              <div className="metric-cell">
                <span className="metric-label">Sunrise</span>
                <span className="metric-val mono-num">{data.sunrise}</span>
                <span className="metric-sub">Day length {data.day_length}</span>
              </div>
              <div className="metric-cell">
                <span className="metric-label">Sunset</span>
                <span className="metric-val mono-num">{data.sunset}</span>
                <span className="metric-sub">Next sunrise {data.next_sunrise}</span>
              </div>
              <div className="metric-cell">
                <span className="metric-label">Lunar Month</span>
                <span className="metric-val">{data.lunar_month.amanta}</span>
                <span className="metric-sub">Purnimanta: {data.lunar_month.purnimanta}</span>
              </div>
              <div className="metric-cell">
                <span className="metric-label">Vara &amp; Color</span>
                <span className="metric-val">{data.vara.english}</span>
                <span className="metric-sub">{data.vara.color_bonus}</span>
              </div>
            </div>

            <div className="limb-grid">
              <div className="limb-row">
                <div className="limb-row-head">
                  <span className="metric-label">Tithi (Lunar Day)</span>
                  <span className="mono-num metric-sub">
                    Until {t0?.end_time}
                  </span>
                </div>
                <div className="limb-title">{t0?.full_name}</div>
                <div className="metric-sub">
                  {t0?.paksha === 'Shukla' ? 'Waxing fortnight' : 'Waning fortnight'} (Day {t0?.number} of 15)
                </div>
              </div>

              <div className="limb-row">
                <div className="limb-row-head">
                  <span className="metric-label">Nakshatra (Lunar Star)</span>
                  <span className="mono-num metric-sub">
                    Until {n0?.end_time}
                  </span>
                </div>
                <div className="limb-title">{n0?.name}</div>
                <div className="metric-sub">
                  Lord: {n0?.lord} · Gana: {n0?.gana}
                </div>
              </div>

              <div className="limb-row">
                <div className="limb-row-head">
                  <span className="metric-label">Nitya Yoga &amp; Karana</span>
                  <span className="mono-num metric-sub">Karana until {k0?.end_time}</span>
                </div>
                <div className="limb-title">
                  {y0?.name} / {k0?.name}
                </div>
                <div className="metric-sub">Sun in {data.sun_sign.display}</div>
              </div>

              <div className="limb-row">
                <div className="limb-row-head">
                  <span className="metric-label">Moon Rashi (Sign)</span>
                  <span className="mono-num metric-sub">
                    Until {m0?.end_time}
                  </span>
                </div>
                <div className="limb-title">{m0?.display}</div>
                <div className="metric-sub">Sign Lord: {m0?.lord}</div>
              </div>
            </div>

            <div className="almanac-mobile-share">
              <button
                id="btn-share-whatsapp-mobile"
                type="button"
                className="btn-whatsapp"
                disabled={!data || loading}
                onClick={() => {
                  trackEvent('share_modal_open', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                    surface: 'panchang_almanac_mobile',
                  });
                  setShareOpen(true);
                }}
              >
                <Share2 size={16} />
                Share on WhatsApp
              </button>
            </div>
          </section>

          {featuredFestival ? (
            <section className="split-alert-card" aria-label="Upcoming festival and free alerts">
              <div className="split-alert-head">
                <div>
                  <p className="alert-banner-title">
                    <Calendar size={15} style={{ display: 'inline', marginRight: 6 }} />
                    Upcoming: {featuredFestival.name} — {featuredFestival.date_display}
                  </p>
                  <p className="alert-banner-copy">
                    {featuredFestival.split_note ||
                      `Observed on ${featuredFestival.date_display} in ${data.city_label} (India IST: ${featuredFestival.india_date_display}).`}
                  </p>
                </div>
                <a
                  id="link-featured-festival"
                  className="btn-secondary"
                  href={`/${featuredFestival.slug}/${featuredFestival.date.slice(0, 4)}/${effectiveSlugForLinks}`}
                  onClick={(e) => {
                    e.preventDefault();
                    trackEvent('cta_click', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                      target: 'featured_festival_banner',
                      festival: featuredFestival.slug,
                    });
                    navigateTo(
                      `/${featuredFestival.slug}/${featuredFestival.date.slice(0, 4)}/${effectiveSlugForLinks}`
                    );
                  }}
                >
                  US vs India Breakdown
                </a>
              </div>
              {!customPlace && (
                <FestivalAlertBar
                  embedded
                  citySlug={citySlug}
                  cityShortName={activeCityShort}
                  country={activeCityCountry}
                  userEmail={userEmail}
                />
              )}
            </section>
          ) : (
            !customPlace && (
              <FestivalAlertBar
                citySlug={citySlug}
                cityShortName={activeCityShort}
                country={activeCityCountry}
                userEmail={userEmail}
              />
            )
          )}

          <section className="window-grid" aria-label="Auspicious and caution timing windows">
            <div className="window-card window-card--good">
              <h2 className="section-title" style={{ color: 'var(--positive-ink)' }}>
                Supportive Windows
              </h2>
              <div className="window-row">
                <div>
                  <strong>Abhijit Muhurta</strong>
                  {data.windows.abhijit_muhurta.wednesday_caution && (
                    <div style={{ fontSize: 12.5, color: 'var(--warn-ink)' }}>
                      Wednesday note: many traditions skip mid-day Abhijit on Budhavara.
                    </div>
                  )}
                </div>
                <span className="mono-num" style={{ fontWeight: 700, color: 'var(--positive-ink)' }}>
                  {data.windows.abhijit_muhurta.display}
                </span>
              </div>
              <div className="window-row">
                <div>
                  <strong>Brahma Muhurta</strong>
                  <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>Pre-dawn reflection &amp; study</div>
                </div>
                <span className="mono-num" style={{ fontWeight: 700, color: 'var(--positive-ink)' }}>
                  {data.windows.brahma_muhurta.display}
                </span>
              </div>
            </div>

            <div className="window-card window-card--avoid">
              <h2 className="section-title" style={{ color: 'var(--danger-ink)' }}>
                Windows to Avoid for New Starts
              </h2>
              <div className="window-row">
                <strong>Rahu Kaal / Rahu Kalam</strong>
                <span className="mono-num" style={{ fontWeight: 700, color: 'var(--danger-ink)' }}>
                  {data.windows.rahu_kaal.display}
                </span>
              </div>
              <div className="window-row">
                <strong>Yamaganda</strong>
                <span className="mono-num" style={{ fontWeight: 700, color: 'var(--danger-ink)' }}>
                  {data.windows.yamaganda.display}
                </span>
              </div>
              <div className="window-row">
                <strong>Gulika Kaal</strong>
                <span className="mono-num" style={{ fontWeight: 700, color: 'var(--danger-ink)' }}>
                  {data.windows.gulika_kaal.display}
                </span>
              </div>
            </div>
          </section>

          <FamilyPackSpotlight
            citySlug={customPlace ? 'custom_coords' : citySlug}
            cityShortName={activeCityShort}
            userEmail={userEmail}
            isFoundingMember={isFoundingMember}
          />

          <section className="editorial-card editorial-card--subtle" aria-label="24 planetary horas">
            <div className="btn-row" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: 13.5, color: 'var(--ink-secondary)' }}>
                Day &amp; night planetary hours (Chaldean sequence from local sunrise).
              </span>
              <button
                id="btn-toggle-horas"
                type="button"
                className="btn-ghost"
                onClick={() => {
                  const nextExpanded = !showHoras;
                  trackEvent('cta_click', window.location.pathname, customPlace ? 'custom_coords' : citySlug, {
                    target: 'toggle_horas',
                    expanded: nextExpanded,
                  });
                  setShowHoras(nextExpanded);
                }}
              >
                <Sparkles size={15} />
                {showHoras ? 'Hide 24 Planetary Horas' : 'View 24 Planetary Horas'}
                {showHoras ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
              </button>
            </div>

            {showHoras && (
              <div className="hora-table-wrap">
                <table className="hora-table">
                  <thead>
                    <tr>
                      <th>Hora</th>
                      <th>Period</th>
                      <th>Planet</th>
                      <th>Local Window</th>
                      <th>Quality</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.horas.map((h) => (
                      <tr key={h.index}>
                        <td className="mono-num">#{h.index}</td>
                        <td>{h.period}</td>
                        <td>{h.lord}</td>
                        <td className="mono-num">{h.display}</td>
                        <td>{h.quality}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <ShareCardModal
            open={shareOpen}
            citySlug={effectiveSlugForLinks}
            cityLabel={data.city_label}
            dateStr={data.date}
            dateDisplay={data.date_display}
            tithiName={t0?.full_name || ''}
            rahuKaal={data.windows.rahu_kaal.display}
            onClose={() => setShareOpen(false)}
          />
        </div>
      )}

      <nav className="festival-quick-links festival-quick-links--standalone" aria-label={`2027 festival dates for ${activeCityShort}`}>
        <span className="festival-quick-links-label">2027 dates ({activeCityShort}):</span>
        {quickFestivals2027.map((f) => {
          const href = `/${f.slug}/2027/${effectiveSlugForLinks}`;
          return (
            <a
              key={f.slug}
              href={href}
              className="festival-quick-link"
              onClick={(e) => {
                if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
                e.preventDefault();
                navigateTo(href);
              }}
            >
              {f.label}
            </a>
          );
        })}
      </nav>
    </div>
  );
};
