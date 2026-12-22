import React, { useMemo, useState } from 'react';
import type { PanchangResponse } from '../types/astro';

interface SolarTimelineProps {
  data: PanchangResponse;
}

const TRACK_START_MIN = 240; // 04:00
const TRACK_END_MIN = 1260; // 21:00
const TRACK_SPAN = TRACK_END_MIN - TRACK_START_MIN;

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

function parseIsoLocalMinutes(isoStr: string | undefined, baseDate: string): number | null {
  if (!isoStr) return null;
  const m = isoStr.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})/);
  if (!m) return null;
  const [, isoDate, hhStr, mmStr] = m;
  let total = Number(hhStr) * 60 + Number(mmStr);
  if (isoDate > baseDate) total += 1440;
  else if (isoDate < baseDate) total -= 1440;
  return total;
}

function getCityNow(timezone: string): { dateIso: string; minutes: number; clockLabel: string } | null {
  try {
    const now = new Date();
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(now);
    const lookup: Record<string, string> = {};
    for (const p of parts) {
      if (p.type !== 'literal') lookup[p.type] = p.value;
    }
    const hh = Number(lookup.hour) % 24;
    const mm = Number(lookup.minute);
    const dateIso = `${lookup.year}-${lookup.month}-${lookup.day}`;
    const hour12 = hh % 12 === 0 ? 12 : hh % 12;
    const ampm = hh >= 12 ? 'PM' : 'AM';
    const clockLabel = `${hour12}:${String(mm).padStart(2, '0')} ${ampm}`;
    return { dateIso, minutes: hh * 60 + mm, clockLabel };
  } catch {
    return null;
  }
}

function toPct(minutes: number): number {
  const clamped = Math.max(TRACK_START_MIN, Math.min(TRACK_END_MIN, minutes));
  return ((clamped - TRACK_START_MIN) / TRACK_SPAN) * 100;
}

const LunarPhaseGlyph: React.FC<{ paksha?: string; tithiNum?: number }> = ({
  paksha = 'Shukla',
  tithiNum = 8,
}) => {
  const cx = 22;
  const cy = 22;
  const r = 16;
  const isWaxing = paksha !== 'Krishna';
  const clampedDay = Math.max(1, Math.min(15, tithiNum));
  const phase = isWaxing ? clampedDay / 15 : 1 - clampedDay / 15;
  const rx = Math.max(0.5, Math.abs(Math.cos(phase * Math.PI)) * r);
  const sweepInner = phase < 0.5 ? (isWaxing ? 0 : 1) : isWaxing ? 1 : 0;
  const sweepOuter = isWaxing ? 1 : 0;

  let litPath = '';
  if (phase >= 0.96) {
    litPath = `M ${cx} ${cy - r} A ${r} ${r} 0 1 1 ${cx} ${cy + r} A ${r} ${r} 0 1 1 ${cx} ${cy - r}`;
  } else if (phase > 0.04) {
    litPath = [
      `M ${cx} ${cy - r}`,
      `A ${r} ${r} 0 0 ${sweepOuter} ${cx} ${cy + r}`,
      `A ${rx.toFixed(2)} ${r} 0 0 ${sweepInner} ${cx} ${cy - r}`,
      'Z',
    ].join(' ');
  }

  return (
    <svg className="lunar-svg" viewBox="0 0 44 44" role="img" aria-label={`${paksha} Paksha Day ${clampedDay}`}>
      <circle cx={cx} cy={cy} r={r} fill="hsl(35, 22%, 90%)" stroke="hsl(34, 18%, 62%)" strokeWidth="1.2" />
      {litPath && <path d={litPath} fill="hsl(36, 48%, 42%)" fillOpacity="0.88" />}
      <circle cx={cx} cy={cy} r={r + 3.5} fill="none" stroke="hsl(35, 20%, 84%)" strokeWidth="0.8" strokeDasharray="2 3" />
    </svg>
  );
};

interface SegmentSpec {
  id: string;
  label: string;
  display: string;
  tone: 'good' | 'avoid' | 'soft';
  startMin: number;
  endMin: number;
}

export const SolarTimeline: React.FC<SolarTimelineProps> = ({ data }) => {
  const [selectedSegId, setSelectedSegId] = useState<string | null>(null);
  const t0 = data.tithis?.[0];

  const { sunriseMin, sunsetMin, segments, cityNow, liveStatus } = useMemo(() => {
    const sr = parseClockMinutes(data.sunrise) ?? 405;
    const ss = parseClockMinutes(data.sunset) ?? 1070;

    const specs: SegmentSpec[] = [];
    const candidates: Array<{
      id: string;
      label: string;
      tone: 'good' | 'avoid' | 'soft';
      win: { start_iso: string; end_iso: string; display: string };
    }> = [
      { id: 'brahma', label: 'Brahma Muhurta', tone: 'good', win: data.windows.brahma_muhurta },
      { id: 'rahu', label: 'Rahu Kaal', tone: 'avoid', win: data.windows.rahu_kaal },
      { id: 'abhijit', label: 'Abhijit Muhurta', tone: 'good', win: data.windows.abhijit_muhurta },
      { id: 'yamaganda', label: 'Yamaganda', tone: 'soft', win: data.windows.yamaganda },
      { id: 'gulika', label: 'Gulika Kaal', tone: 'soft', win: data.windows.gulika_kaal },
    ];

    for (const c of candidates) {
      const sMin = parseIsoLocalMinutes(c.win.start_iso, data.date);
      const eMin = parseIsoLocalMinutes(c.win.end_iso, data.date);
      if (sMin !== null && eMin !== null && eMin > sMin) {
        specs.push({
          id: c.id,
          label: c.label,
          display: c.win.display,
          tone: c.tone,
          startMin: sMin,
          endMin: eMin,
        });
      }
    }

    const nowInfo = getCityNow(data.timezone);
    const isToday = nowInfo !== null && nowInfo.dateIso === data.date;
    let statusTone: 'neutral' | 'good' | 'avoid' = 'neutral';
    let statusText = `Daylight ${data.day_length}`;

    if (isToday && nowInfo) {
      const active = specs.find((s) => nowInfo.minutes >= s.startMin && nowInfo.minutes <= s.endMin);
      if (active) {
        statusTone = active.tone === 'good' ? 'good' : 'avoid';
        statusText = `Now ${nowInfo.clockLabel} ${data.tz_abbr} · ${active.label}`;
      } else {
        statusText = `Now ${nowInfo.clockLabel} ${data.tz_abbr} · Clear Window`;
      }
    }

    return {
      sunriseMin: sr,
      sunsetMin: ss,
      segments: specs,
      cityNow: isToday ? nowInfo : null,
      liveStatus: { tone: statusTone, text: statusText },
    };
  }, [data]);

  const activeSeg = segments.find((s) => s.id === selectedSegId) || null;
  const daylightLeft = toPct(sunriseMin);
  const daylightWidth = Math.max(4, toPct(sunsetMin) - daylightLeft);

  return (
    <div className="solar-instrument" aria-label="Solar and Lunar Day Timeline">
      <div className="solar-head">
        <div className="lunar-lockup">
          <LunarPhaseGlyph paksha={t0?.paksha} tithiNum={t0?.number} />
          <div>
            <div className="lunar-tithi">{t0?.full_name || 'Lunar Day'}</div>
            <div className="lunar-meta">
              {t0?.paksha === 'Krishna' ? 'Waning' : 'Waxing'} · Day {t0?.number || 1} of 15 · Until{' '}
              <span className="mono-num">{t0?.end_time}</span>
            </div>
          </div>
        </div>

        <div
          className={`live-status-pill ${
            liveStatus.tone === 'good'
              ? 'live-status-pill--good'
              : liveStatus.tone === 'avoid'
                ? 'live-status-pill--avoid'
                : ''
          }`}
        >
          <span className="live-dot" aria-hidden="true" />
          <span>{liveStatus.text}</span>
        </div>
      </div>

      <div className="timeline-track-wrap">
        {cityNow && cityNow.minutes >= TRACK_START_MIN && cityNow.minutes <= TRACK_END_MIN && (
          <div
            className="timeline-now-tag"
            style={{ left: `${toPct(cityNow.minutes)}%` }}
          >
            NOW
          </div>
        )}

        <div className="timeline-track">
          <div
            className="timeline-daylight"
            style={{ left: `${daylightLeft}%`, width: `${daylightWidth}%` }}
            title={`Daylight: ${data.sunrise} – ${data.sunset}`}
          />

          {segments.map((seg) => {
            const left = toPct(seg.startMin);
            const right = toPct(seg.endMin);
            const width = Math.max(1.2, right - left);
            return (
              <button
                key={seg.id}
                type="button"
                className={`timeline-seg timeline-seg--${seg.tone} ${
                  selectedSegId === seg.id ? 'timeline-seg--active' : ''
                }`}
                style={{ left: `${left}%`, width: `${width}%` }}
                aria-label={`${seg.label}: ${seg.display}`}
                title={`${seg.label}: ${seg.display}`}
                onClick={() => setSelectedSegId((prev) => (prev === seg.id ? null : seg.id))}
              />
            );
          })}

          {cityNow && cityNow.minutes >= TRACK_START_MIN && cityNow.minutes <= TRACK_END_MIN && (
            <div className="timeline-now-pin" style={{ left: `${toPct(cityNow.minutes)}%` }} />
          )}
        </div>

        <div className="timeline-ticks">
          <span>04:00</span>
          <span>Sunrise {data.sunrise}</span>
          <span>12:30</span>
          <span>Sunset {data.sunset}</span>
          <span>21:00</span>
        </div>
      </div>

      <div className="timeline-footer">
        <div className="timeline-legend">
          <span className="legend-item">
            <span className="legend-swatch legend-swatch--good" aria-hidden="true" />
            Supportive (Brahma / Abhijit)
          </span>
          <span className="legend-item">
            <span className="legend-swatch legend-swatch--avoid" aria-hidden="true" />
            Avoid Starts (Rahu / Yamaganda / Gulika)
          </span>
        </div>
        <div className="mono-num" style={{ fontSize: 12 }}>
          {activeSeg
            ? `${activeSeg.label}: ${activeSeg.display}`
            : `Abhijit ${data.windows.abhijit_muhurta.display} · Rahu ${data.windows.rahu_kaal.display}`}
        </div>
      </div>
    </div>
  );
};
