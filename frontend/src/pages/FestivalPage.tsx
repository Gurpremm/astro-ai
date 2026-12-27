import React, { useEffect, useState } from 'react';
import { Calendar, Globe, Share2, Users } from 'lucide-react';
import { CitySelector } from '../components/CitySelector';
import { ShareCardModal } from '../components/ShareCardModal';
import { trackEvent } from '../lib/analytics';
import { ApiError, fetchFestivalDetail } from '../lib/api';
import { navigateTo } from '../lib/router';
import type { FestivalDetailResponse, FlagshipCity } from '../types/astro';

interface FestivalPageProps {
  cities: FlagshipCity[];
  festivalSlug: string;
  year: number;
  citySlug: string;
}

export const FestivalPage: React.FC<FestivalPageProps> = ({
  cities,
  festivalSlug,
  year,
  citySlug,
}) => {
  const requestKey = `${year}:${citySlug}:${festivalSlug}`;
  const [state, setState] = useState<{
    key: string;
    data: FestivalDetailResponse | null;
    error: string;
  }>({ key: '', data: null, error: '' });
  const [shareOpen, setShareOpen] = useState(false);

  useEffect(() => {
    let active = true;
    fetchFestivalDetail(year, citySlug, festivalSlug)
      .then((res) => {
        if (!active) return;
        setState({ key: requestKey, data: res, error: '' });
        trackEvent('page_view', window.location.pathname, citySlug, {
          festival: festivalSlug,
          year,
        });
      })
      .catch((err) => {
        if (!active) return;
        setState({
          key: requestKey,
          data: null,
          error: err instanceof ApiError ? err.message : 'Unable to load festival dates.',
        });
      });

    return () => {
      active = false;
    };
  }, [requestKey, year, citySlug, festivalSlug]);

  const loading = state.key !== requestKey;
  const { data, error } = state;

  const fallbackCityName = cities.find((c) => c.slug === citySlug)?.name || citySlug.replace(/-/g, ' ');
  const fallbackFestName = festivalSlug.replace(/-/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase());
  const fest = data?.festival;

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
              {fest?.name || fallbackFestName} {year} in {data?.city.name || fallbackCityName}
            </h1>
            <p className="hero-subtitle">
              Exact local sunrise observance date compared automatically against New Delhi (IST) so your household never fasts or celebrates on the wrong calendar day.
            </p>
          </div>
          <div className="page-header-actions">
            <button
              id="btn-share-whatsapp"
              type="button"
              className="btn-whatsapp"
              disabled={loading || !fest}
              onClick={() => setShareOpen(true)}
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
          onSelectCitySlug={(nextSlug) => navigateTo(`/${festivalSlug}/${year}/${nextSlug}`)}
        />
      </div>

      {loading && <div className="editorial-card">Computing astronomical festival observance…</div>}
      {error && <div className="error-banner">{error}</div>}

      {data && fest && (
        <>
          <section className="window-grid" aria-label="Local vs India date comparison">
            <div className="window-card window-card--good">
              <div className="metric-label" style={{ color: 'var(--positive-ink)' }}>
                <Calendar size={14} style={{ display: 'inline', marginRight: 5 }} />
                Local Date — {data.city.name}
              </div>
              <div className="hero-h1" style={{ fontSize: 30, margin: '8px 0 4px', color: 'var(--positive-ink)' }}>
                {fest.date_display}
              </div>
              <p style={{ margin: 0, fontSize: 14, color: 'var(--ink-primary)' }}>
                Lunar Month: <strong>{fest.lunar_month}</strong> · Category: {fest.category}
              </p>
              {fest.extra.smartha_date && fest.extra.vaishnava_date && (
                <p style={{ margin: '8px 0 0', fontSize: 13.5, color: 'var(--ink-primary)' }}>
                  Smartha: <strong className="mono-num">{fest.extra.smartha_date}</strong> · Vaishnava:{' '}
                  <strong className="mono-num">{fest.extra.vaishnava_date}</strong>
                </p>
              )}
              {fest.extra.parana_window && (
                <p style={{ margin: '6px 0 0', fontSize: 13.5, color: 'var(--positive-ink)' }}>
                  Parana (Fast break): <span className="mono-num">{fest.extra.parana_window}</span>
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
                  ? `Because ${fest.name} transitions during daylight in ${data.city.short_name} (after sunset or sunrise in India), the local calendar date differs from India.`
                  : `${fest.name} falls on the same Gregorian calendar date in ${data.city.short_name} and New Delhi this year.`}
              </p>
              {fest.start_local && (
                <p style={{ margin: '8px 0 0', fontSize: 13, color: 'var(--ink-muted)' }}>
                  Astronomical onset (local): <span className="mono-num">{fest.start_local}</span>
                </p>
              )}
            </div>
          </section>

          {data.matches.length > 1 && (
            <section className="editorial-card" aria-label="Full year observance dates">
              <h2 className="section-title">All {year} Dates for {data.city.name}</h2>
              <div className="hora-table-wrap">
                <table className="hora-table">
                  <thead>
                    <tr>
                      <th>Festival / Ekadashi</th>
                      <th>Local Date ({data.city.short_name})</th>
                      <th>India (IST)</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.matches.map((m) => (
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
                onClick={() => setShareOpen(true)}
              >
                <Share2 size={16} />
                Share {data.city.short_name} Date Card
              </button>
              <a
                href="/daily?add=1"
                className="btn-primary"
                onClick={(e) => {
                  e.preventDefault();
                  navigateTo('/daily?add=1');
                }}
              >
                <Users size={16} />
                Check Your DOB (1 Free)
              </a>
            </div>
          </section>

          {(() => {
            const sharePageUrl = `${window.location.origin}/${festivalSlug}/${year}/${data.city.slug}`;
            const shortLocal = fest.date_display.replace(/,\s*\d{4}$/, '');
            const shortIndia = fest.india_date_display.replace(/,\s*\d{4}$/, '');
            const extraDetail = fest.extra.parana_window
              ? ` · Parana: ${fest.extra.parana_window}`
              : fest.extra.transition_instant
                ? ` · Ingress: ${fest.extra.transition_instant}`
                : '';
            const customShareText = fest.differs_from_india
              ? `${fest.name} ${year} — ${data.city.name}: ${shortLocal} vs India: ${shortIndia}${extraDetail} ${sharePageUrl}`
              : `${fest.name} ${year} in ${data.city.name}: ${shortLocal} (matches India)${extraDetail} ${sharePageUrl}`;
            return (
              <ShareCardModal
                open={shareOpen}
                citySlug={data.city.slug}
                cityLabel={data.city.name}
                dateStr={fest.date}
                dateDisplay={fest.date_display}
                tithiName={fest.name}
                rahuKaal=""
                modalTitle={`${fest.name} ${year} Card`}
                customCardUrl={`/api/festivals/${year}/${encodeURIComponent(data.city.slug)}/${encodeURIComponent(festivalSlug)}/card.png`}
                customSharePageUrl={sharePageUrl}
                customShareText={customShareText}
                customDownloadFilename={`${festivalSlug}-${year}-${data.city.slug}.png`}
                onClose={() => setShareOpen(false)}
              />
            );
          })()}
        </>
      )}
    </div>
  );
};
