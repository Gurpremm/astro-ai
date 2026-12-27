import React, { useMemo } from 'react';
import { normalizeTimingScore } from '../lib/format';
import type { FamilyTimingResponse } from '../types/astro';

interface HouseholdOverlapStripProps {
  timing: FamilyTimingResponse;
}

const DAY_START = 360; // 06:00
const DAY_END = 1200; // 20:00
const DAY_SPAN = DAY_END - DAY_START;

function parseClockMinutes(clockStr: string): number | null {
  const m = clockStr.trim().match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (!m) return null;
  let hh = Number(m[1]);
  const mm = Number(m[2]);
  const meridiem = m[3].toUpperCase();
  if (meridiem === 'AM' && hh === 12) hh = 0;
  if (meridiem === 'PM' && hh < 12) hh += 12;
  return hh * 60 + mm;
}

function parseRangeMinutes(displayStr: string): { start: number; end: number } | null {
  const parts = displayStr.split(/[–-]/);
  if (parts.length !== 2) return null;
  const s = parseClockMinutes(parts[0]);
  const e = parseClockMinutes(parts[1]);
  if (s === null || e === null || e <= s) return null;
  return { start: s, end: e };
}

function pct(minutes: number): number {
  const c = Math.max(DAY_START, Math.min(DAY_END, minutes));
  return ((c - DAY_START) / DAY_SPAN) * 100;
}

export const HouseholdOverlapStrip: React.FC<HouseholdOverlapStripProps> = ({ timing }) => {
  const sharedSummary = useMemo(() => {
    const clearMembers = timing.members.filter((m) => m.status === 'GREEN').length;
    const total = timing.members.length;
    if (total === 0) return '';
    if (clearMembers === total) {
      return `All ${total} members supportive · Shared window: Abhijit (${timing.day_panchang_summary.abhijit_muhurta})`;
    }
    if (clearMembers > 0) {
      return `${clearMembers}/${total} GREEN today · Best shared window: Abhijit (${timing.day_panchang_summary.abhijit_muhurta}), avoid Rahu Kaal (${timing.day_panchang_summary.rahu_kaal})`;
    }
    return `Mixed household day · Keep new starts inside Abhijit (${timing.day_panchang_summary.abhijit_muhurta}) & outside Rahu Kaal (${timing.day_panchang_summary.rahu_kaal})`;
  }, [timing]);

  return (
    <section className="overlap-sheet" aria-label="Household Daily Timing Overlap Strip">
      <div className="overlap-head">
        <div>
          <span className="metric-label">Household Overlap · {timing.date_display}</span>
          <div style={{ fontSize: 13.5, color: 'var(--ink-secondary)', marginTop: 2 }}>
            {timing.day_panchang_summary.tithi} · {timing.day_panchang_summary.nakshatra} · Rahu Kaal{' '}
            <span className="mono-num">{timing.day_panchang_summary.rahu_kaal}</span>
          </div>
        </div>

        <div className="overlap-counts">
          <span style={{ color: 'var(--positive-ink)' }}>● {timing.summary_counts.GREEN} GREEN</span>
          <span style={{ color: 'var(--warn-ink)' }}>▲ {timing.summary_counts.AMBER} AMBER</span>
          <span style={{ color: 'var(--danger-ink)' }}>■ {timing.summary_counts.RED} RED</span>
        </div>
      </div>

      <div className="overlap-rows">
        {timing.members.map((m, idx) => {
          const goodSpans = m.golden_windows
            .map((w) => ({ label: w.label, display: w.display, range: parseRangeMinutes(w.display) }))
            .filter((x): x is { label: string; display: string; range: { start: number; end: number } } => x.range !== null);
          const avoidSpans = m.avoid_windows
            .map((w) => ({ label: w.label, display: w.display, range: parseRangeMinutes(w.display) }))
            .filter((x): x is { label: string; display: string; range: { start: number; end: number } } => x.range !== null);

          return (
            <div key={m.member_id || idx} className="overlap-row">
              <div className="overlap-member">
                <span className={`status-dot status-dot--${m.status}`} aria-hidden="true" />
                <span className="overlap-member-name">{m.name}</span>
              </div>

              <div className="overlap-track" aria-label={`${m.name} daily timing bar`}>
                {goodSpans.map((g, i) => {
                  const left = pct(g.range.start);
                  const width = Math.max(2, pct(g.range.end) - left);
                  return (
                    <div
                      key={`g-${i}`}
                      className="overlap-bar--good"
                      style={{ left: `${left}%`, width: `${width}%` }}
                      title={`Best: ${g.label} (${g.display})`}
                    />
                  );
                })}
                {avoidSpans.map((a, i) => {
                  const left = pct(a.range.start);
                  const width = Math.max(2, pct(a.range.end) - left);
                  return (
                    <div
                      key={`a-${i}`}
                      className="overlap-bar--avoid"
                      style={{ left: `${left}%`, width: `${width}%` }}
                      title={`Avoid: ${a.label} (${a.display})`}
                    />
                  );
                })}
              </div>

              <div
                className="overlap-score"
                title={m.chandrashtama.active_today ? 'Chandrashtama (8th Moon caution)' : undefined}
              >
                {m.chandrashtama.active_today
                  ? `8th · ${normalizeTimingScore(m.score)}/10`
                  : `${normalizeTimingScore(m.score)}/10`}
              </div>
            </div>
          );
        })}
      </div>

      <div className="overlap-callout">
        <span>{sharedSummary}</span>
        <span className="mono-num" style={{ fontSize: 11.5 }}>
          06:00 — 20:00 {timing.city_label}
        </span>
      </div>
    </section>
  );
};
