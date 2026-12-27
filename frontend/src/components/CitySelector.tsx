import React, { useEffect, useState } from 'react';
import { MapPin } from 'lucide-react';
import { searchPlaces } from '../lib/api';
import type { FlagshipCity, PlaceHit } from '../types/astro';

interface CitySelectorProps {
  cities: FlagshipCity[];
  activeSlug: string;
  onSelectCitySlug: (slug: string) => void;
  onSelectCustomPlace?: (place: { name: string; lat: number; lon: number; timezone?: string }) => void;
  showSearch?: boolean;
  getCityHref?: (slug: string) => string;
}

export const CitySelector: React.FC<CitySelectorProps> = ({
  cities,
  activeSlug,
  onSelectCitySlug,
  onSelectCustomPlace,
  showSearch = true,
  getCityHref,
}) => {
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<PlaceHit[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const trimmed = query.trim();
    if (!showSearch || !onSelectCustomPlace || trimmed.length < 2) {
      return;
    }
    const timer = window.setTimeout(() => {
      searchPlaces(trimmed, 7)
        .then((res) => {
          setHits(res);
          setOpen(res.length > 0);
        })
        .catch(() => setHits([]));
    }, 240);
    return () => window.clearTimeout(timer);
  }, [query, showSearch, onSelectCustomPlace]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, width: '100%' }}>
      <div className="city-chips" role="group" aria-label="Flagship diaspora cities">
        <div className="city-chips-row">
          {cities.map((c) => {
            const cls = `city-chip ${activeSlug === c.slug ? 'city-chip--active' : ''}`;
            if (getCityHref) {
              return (
                <a
                  key={c.slug}
                  id={`city-chip-${c.slug}`}
                  href={getCityHref(c.slug)}
                  className={cls}
                  aria-current={activeSlug === c.slug ? 'page' : undefined}
                  onClick={(e) => {
                    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
                    e.preventDefault();
                    setQuery('');
                    setOpen(false);
                    onSelectCitySlug(c.slug);
                  }}
                >
                  {c.short_name}
                </a>
              );
            }
            return (
              <button
                key={c.slug}
                id={`city-chip-${c.slug}`}
                type="button"
                className={cls}
                onClick={() => {
                  setQuery('');
                  setOpen(false);
                  onSelectCitySlug(c.slug);
                }}
              >
                {c.short_name}
              </button>
            );
          })}
        </div>

        {showSearch && onSelectCustomPlace && (
          <div className="autocomplete-wrap city-search-wrap">
            <input
              id="input-city-search"
              type="search"
              className="text-input city-search-input"
              placeholder="Other US / global city…"
              value={query}
              aria-label="Search custom city for sunrise Panchang"
              onChange={(e) => {
                const val = e.target.value;
                setQuery(val);
                if (val.trim().length < 2) {
                  setHits([]);
                  setOpen(false);
                }
              }}
              onFocus={() => {
                if (hits.length > 0) setOpen(true);
              }}
            />
            {open && hits.length > 0 && (
              <div className="autocomplete-menu" role="listbox">
                {hits.map((h, i) => (
                  <button
                    key={`${h.lat}-${h.lon}-${i}`}
                    type="button"
                    className="autocomplete-item"
                    onClick={() => {
                      const label = h.display_name || `${h.name}${h.state ? `, ${h.state}` : ''}, ${h.country_code}`;
                      setQuery(h.name);
                      setOpen(false);
                      onSelectCustomPlace({
                        name: label,
                        lat: h.lat,
                        lon: h.lon,
                        timezone: h.timezone,
                      });
                    }}
                  >
                    <span>
                      <MapPin size={13} style={{ display: 'inline', marginRight: 5 }} />
                      {h.display_name || `${h.name}${h.state ? `, ${h.state}` : ''}`}
                    </span>
                    <span className="metric-label">{h.country_code}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
