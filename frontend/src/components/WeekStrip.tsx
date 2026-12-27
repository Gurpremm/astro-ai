import React from 'react';
import { shiftDateIso } from '../lib/panchangCache';
import type { FestivalItem } from '../types/astro';

interface WeekStripProps {
  baseDateIso: string;
  selectedDateIso: string;
  festivals?: FestivalItem[];
  onSelectDate: (dateIso: string) => void;
  onPrefetchDate?: (dateIso: string) => void;
}

const WEEKDAY_FMT = new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone: 'UTC' });

export const WeekStrip: React.FC<WeekStripProps> = ({
  baseDateIso,
  selectedDateIso,
  festivals = [],
  onSelectDate,
  onPrefetchDate,
}) => {
  const festByDate = new Map<string, string[]>();
  for (const f of festivals) {
    const list = festByDate.get(f.date) ?? [];
    list.push(f.name);
    festByDate.set(f.date, list);
  }

  const days = Array.from({ length: 7 }, (_, i) => {
    const iso = shiftDateIso(baseDateIso, i);
    const [y, m, d] = iso.split('-').map(Number);
    const utcDate = new Date(Date.UTC(y, m - 1, d));
    const names = festByDate.get(iso) ?? [];
    return {
      iso,
      weekday: i === 0 ? 'Today' : WEEKDAY_FMT.format(utcDate),
      dayNum: String(d),
      festNames: names,
    };
  });

  return (
    <div className="week-strip" role="group" aria-label="Next 7 days quick picker">
      {days.map((day) => {
        const isActive = day.iso === selectedDateIso;
        const hasFest = day.festNames.length > 0;
        const festSummary = hasFest ? ` — ${day.festNames.join(', ')}` : '';
        return (
          <button
            key={day.iso}
            id={`btn-week-${day.iso}`}
            type="button"
            className={`week-day-btn${isActive ? ' week-day-btn--active' : ''}`}
            aria-pressed={isActive}
            aria-label={`${day.weekday} ${day.dayNum}${festSummary}`}
            title={hasFest ? day.festNames.join(' · ') : day.iso}
            onClick={() => onSelectDate(day.iso)}
            onMouseEnter={() => onPrefetchDate?.(day.iso)}
            onFocus={() => onPrefetchDate?.(day.iso)}
          >
            <span className="week-day-label">{day.weekday}</span>
            <span className="week-day-num mono-num">{day.dayNum}</span>
            <span className={`week-day-dot${hasFest ? ' week-day-dot--active' : ''}`} aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
};
