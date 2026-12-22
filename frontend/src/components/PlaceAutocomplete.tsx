import React, { useState } from 'react';
import { searchPlaces } from '../lib/api';
import type { PlaceHit } from '../types/astro';

interface PlaceAutocompleteProps {
  id: string;
  label: string;
  value: string;
  placeholder?: string;
  onSelectPlace: (place: { place_name: string; lat: number; lon: number; timezone?: string }) => void;
}

export const PlaceAutocomplete: React.FC<PlaceAutocompleteProps> = ({
  id,
  label,
  value,
  placeholder = 'Type city, state, country…',
  onSelectPlace,
}) => {
  const [draftState, setDraftState] = useState<{ base: string; text: string } | null>(null);
  const [hits, setHits] = useState<PlaceHit[]>([]);
  const [open, setOpen] = useState(false);

  const displayedValue = draftState && draftState.base === value ? draftState.text : value;

  const handleChange = (nextVal: string) => {
    setDraftState({ base: value, text: nextVal });
    if (nextVal.trim().length < 2) {
      setHits([]);
      setOpen(false);
      return;
    }
    searchPlaces(nextVal.trim(), 7)
      .then((res) => {
        setHits(res);
        setOpen(res.length > 0);
      })
      .catch(() => setHits([]));
  };

  return (
    <div className="field-group autocomplete-wrap">
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type="text"
        className="text-input"
        value={displayedValue}
        placeholder={placeholder}
        autoComplete="off"
        onChange={(e) => handleChange(e.target.value)}
        onFocus={() => {
          if (hits.length > 0) setOpen(true);
        }}
      />
      {open && hits.length > 0 && (
        <div className="autocomplete-menu" role="listbox">
          {hits.map((h, i) => {
            const fullLabel =
              h.display_name || `${h.name}${h.state ? `, ${h.state}` : ''}, ${h.country_code}`;
            return (
              <button
                key={`${h.lat}-${h.lon}-${i}`}
                type="button"
                className="autocomplete-item"
                onClick={() => {
                  setDraftState(null);
                  setHits([]);
                  setOpen(false);
                  onSelectPlace({
                    place_name: fullLabel,
                    lat: h.lat,
                    lon: h.lon,
                    timezone: h.timezone,
                  });
                }}
              >
                <span>{fullLabel}</span>
                <span className="metric-label">{h.country_code}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
