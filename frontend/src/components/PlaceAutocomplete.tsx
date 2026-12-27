import React, { useRef, useState } from 'react';
import { searchPlaces } from '../lib/api';
import type { PlaceHit } from '../types/astro';

interface PlaceAutocompleteProps {
  id: string;
  label: string;
  value: string;
  placeholder?: string;
  required?: boolean;
  onSelectPlace: (place: { place_name: string; lat: number; lon: number; timezone?: string }) => void;
  onUnresolvedChange?: (unresolved: boolean) => void;
}

export const PlaceAutocomplete: React.FC<PlaceAutocompleteProps> = ({
  id,
  label,
  value,
  placeholder = 'Type city, state, country…',
  required = false,
  onSelectPlace,
  onUnresolvedChange,
}) => {
  const [draftState, setDraftState] = useState<{ base: string; text: string } | null>(null);
  const [hitsState, setHitsState] = useState<{ query: string; items: PlaceHit[] }>({ query: '', items: [] });
  const [open, setOpen] = useState(false);
  const [hint, setHint] = useState('');
  const searchSeqRef = useRef(0);
  const isFocusedRef = useRef(false);
  const wrapperRef = useRef<HTMLDivElement | null>(null);

  const displayedValue = draftState && draftState.base === value ? draftState.text : value;
  const trimmedDisplay = displayedValue.trim();
  const hits = hitsState.query === trimmedDisplay ? hitsState.items : [];
  const hasUncommittedDraft = Boolean(draftState && draftState.base === value && draftState.text.trim() !== value.trim());

  const formatHitLabel = (h: PlaceHit) =>
    h.display_name || `${h.name}${h.state ? `, ${h.state}` : ''}, ${h.country_code}`;

  const selectHit = (h: PlaceHit) => {
    searchSeqRef.current += 1;
    setDraftState(null);
    setHitsState({ query: '', items: [] });
    setOpen(false);
    setHint('');
    onUnresolvedChange?.(false);
    onSelectPlace({
      place_name: formatHitLabel(h),
      lat: h.lat,
      lon: h.lon,
      timezone: h.timezone,
    });
  };

  const handleChange = (nextVal: string) => {
    setDraftState({ base: value, text: nextVal });
    setHint('');
    const trimmed = nextVal.trim();
    onUnresolvedChange?.(trimmed !== value.trim());
    const seq = ++searchSeqRef.current;
    if (trimmed.length < 2) {
      setHitsState({ query: '', items: [] });
      setOpen(false);
      return;
    }
    searchPlaces(trimmed, 7)
      .then((res) => {
        if (searchSeqRef.current !== seq) return;
        setHitsState({ query: trimmed, items: res });
        if (isFocusedRef.current) {
          setOpen(res.length > 0);
        }
      })
      .catch(() => {
        if (searchSeqRef.current !== seq) return;
        setHitsState({ query: trimmed, items: [] });
        setOpen(false);
      });
  };

  const handleContainerBlur = (e: React.FocusEvent<HTMLDivElement>) => {
    const nextTarget = e.relatedTarget as Node | null;
    if (nextTarget && wrapperRef.current?.contains(nextTarget)) {
      return;
    }
    isFocusedRef.current = false;
    searchSeqRef.current += 1;
    setOpen(false);
    if (hasUncommittedDraft && trimmedDisplay.length >= 2) {
      if (hits.length > 0) {
        selectHit(hits[0]);
      } else {
        setHint('Select a matching city from the dropdown to update coordinates.');
        onUnresolvedChange?.(true);
      }
    } else if (hasUncommittedDraft) {
      setHint('Select a matching city from the dropdown to update coordinates.');
      onUnresolvedChange?.(true);
    } else {
      setHint('');
      onUnresolvedChange?.(false);
    }
  };

  return (
    <div
      ref={wrapperRef}
      className="field-group autocomplete-wrap"
      onBlur={handleContainerBlur}
    >
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type="text"
        required={required}
        className="text-input"
        value={displayedValue}
        placeholder={placeholder}
        autoComplete="off"
        onChange={(e) => handleChange(e.target.value)}
        onFocus={() => {
          isFocusedRef.current = true;
          if (hits.length > 0) {
            setOpen(true);
          } else if (hasUncommittedDraft && trimmedDisplay.length >= 2) {
            const seq = ++searchSeqRef.current;
            searchPlaces(trimmedDisplay, 7)
              .then((res) => {
                if (searchSeqRef.current !== seq) return;
                setHitsState({ query: trimmedDisplay, items: res });
                if (isFocusedRef.current) setOpen(res.length > 0);
              })
              .catch(() => {
                if (searchSeqRef.current !== seq) return;
                setHitsState({ query: trimmedDisplay, items: [] });
                setOpen(false);
              });
          }
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && open && hits.length > 0) {
            e.preventDefault();
            selectHit(hits[0]);
          }
        }}
      />
      {hint && (
        <span style={{ fontSize: 12, color: 'var(--warn-ink)' }} role="status">
          {hint}
        </span>
      )}
      {open && hits.length > 0 && (
        <div className="autocomplete-menu" role="listbox">
          {hits.map((h, i) => {
            const fullLabel = formatHitLabel(h);
            return (
              <button
                key={`${h.lat}-${h.lon}-${i}`}
                type="button"
                className="autocomplete-item"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => selectHit(h)}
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
