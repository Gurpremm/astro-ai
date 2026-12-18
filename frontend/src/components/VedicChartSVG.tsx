import React from 'react';
import type { VargaChart } from '../types/astro';

interface VedicChartSVGProps {
  chart: VargaChart;
  style: 'north' | 'south';
  labelMode: 'vedic' | 'english';
  retrogradeMap?: Record<string, boolean>;
}

const PLANET_LABELS: Record<string, { vedic: string; english: string; color: string }> = {
  Lagna: { vedic: 'Lg', english: 'As', color: '#B33B1D' },
  Sun: { vedic: 'Sur', english: 'Su', color: '#B84B14' },
  Moon: { vedic: 'Cha', english: 'Mo', color: '#2F5E8E' },
  Mars: { vedic: 'Man', english: 'Ma', color: '#A82626' },
  Mercury: { vedic: 'Bud', english: 'Me', color: '#28724F' },
  Jupiter: { vedic: 'Gur', english: 'Ju', color: '#9E6E14' },
  Venus: { vedic: 'Shu', english: 'Ve', color: '#8E3A6C' },
  Saturn: { vedic: 'Sha', english: 'Sa', color: '#394161' },
  Rahu: { vedic: 'Rah', english: 'Ra', color: '#5D4C6E' },
  Ketu: { vedic: 'Ket', english: 'Ke', color: '#6E5840' },
};

const RASHI_SHORT = ['Mes', 'Vri', 'Mit', 'Kar', 'Sim', 'Kan', 'Tul', 'Vsc', 'Dha', 'Mak', 'Kum', 'Mee'];

// North Indian Diamond chart centers for Houses 1..12 in a 320x320 coordinate space
const NORTH_CENTERS: Record<number, { x: number; y: number; signX: number; signY: number; isSide?: boolean }> = {
  1: { x: 160, y: 78, signX: 160, signY: 140 },
  2: { x: 80, y: 30, signX: 80, signY: 66 },
  3: { x: 27, y: 80, signX: 67, signY: 84, isSide: true },
  4: { x: 78, y: 160, signX: 140, signY: 164 },
  5: { x: 27, y: 240, signX: 67, signY: 244, isSide: true },
  6: { x: 80, y: 292, signX: 80, signY: 262 },
  7: { x: 160, y: 242, signX: 160, signY: 186 },
  8: { x: 240, y: 292, signX: 240, signY: 262 },
  9: { x: 293, y: 240, signX: 253, signY: 244, isSide: true },
  10: { x: 242, y: 160, signX: 180, signY: 164 },
  11: { x: 293, y: 80, signX: 253, signY: 84, isSide: true },
  12: { x: 240, y: 30, signX: 240, signY: 66 },
};

// South Indian 4x4 grid positions for Rashis 0 (Aries) .. 11 (Pisces)
const SOUTH_GRID: Record<number, { col: number; row: number }> = {
  11: { col: 0, row: 0 }, // Meena
  0: { col: 1, row: 0 },  // Mesha
  1: { col: 2, row: 0 },  // Vrishabha
  2: { col: 3, row: 0 },  // Mithuna
  3: { col: 3, row: 1 },  // Karka
  4: { col: 3, row: 2 },  // Simha
  5: { col: 3, row: 3 },  // Kanya
  6: { col: 2, row: 3 },  // Tula
  7: { col: 1, row: 3 },  // Vrishchika
  8: { col: 0, row: 3 },  // Dhanu
  9: { col: 0, row: 2 },  // Makara
  10: { col: 0, row: 1 }, // Kumbha
};

export const VedicChartSVG: React.FC<VedicChartSVGProps> = ({
  chart,
  style,
  labelMode,
  retrogradeMap = {},
}) => {
  const formatBody = (body: string) => {
    const meta = PLANET_LABELS[body] || { vedic: body.slice(0, 3), english: body.slice(0, 2), color: '#222' };
    const lbl = labelMode === 'vedic' ? meta.vedic : meta.english;
    const isRetro = body !== 'Lagna' && body !== 'Rahu' && body !== 'Ketu' && retrogradeMap[body];
    return { text: isRetro ? `${lbl}(R)` : lbl, color: meta.color };
  };

  if (style === 'north') {
    return (
      <svg
        viewBox="0 0 320 320"
        style={{ width: '100%', maxWidth: 340, display: 'block', margin: '0 auto' }}
        role="img"
        aria-label={`${chart.code} ${chart.name} North Indian Chart`}
      >
        <rect x="4" y="4" width="312" height="312" rx="4" fill="#FDF9F1" stroke="#B69868" strokeWidth="1.6" />
        {/* Outer diagonals */}
        <line x1="4" y1="4" x2="316" y2="316" stroke="#CBB38B" strokeWidth="1.2" />
        <line x1="316" y1="4" x2="4" y2="316" stroke="#CBB38B" strokeWidth="1.2" />
        {/* Inner diamond */}
        <polygon points="160,4 316,160 160,316 4,160" fill="none" stroke="#B69868" strokeWidth="1.4" />

        {Array.from({ length: 12 }, (_, idx) => {
          const house = idx + 1;
          const signNum = ((chart.lagna_sign + idx) % 12) + 1;
          const pos = NORTH_CENTERS[house];
          const residents = chart.houses[String(house)] || [];

          // Stack 1 per row in narrow side triangles (3,5,9,11); up to 2 per row elsewhere
          const perRow = pos.isSide ? 1 : 2;
          const rows: string[][] = [];
          for (let i = 0; i < residents.length; i += perRow) {
            rows.push(residents.slice(i, i + perRow));
          }
          const lineH = pos.isSide && residents.length >= 4 ? 11.5 : 13.5;
          const fontSize = pos.isSide && residents.length >= 4 ? '10' : '11.2';
          const startY = pos.y - ((rows.length - 1) * lineH) / 2 + 4;

          return (
            <g key={house}>
              {/* Sign number */}
              <text
                x={pos.signX}
                y={pos.signY}
                textAnchor="middle"
                fontSize="10.2"
                fontFamily="JetBrains Mono, monospace"
                fill="#9A7E52"
                fontWeight="500"
              >
                {signNum}
              </text>

              {/* Residents */}
              {rows.map((rowBodies, rIdx) => (
                <text
                  key={rIdx}
                  x={pos.x}
                  y={startY + rIdx * lineH}
                  textAnchor="middle"
                  fontSize={fontSize}
                  fontFamily="Plus Jakarta Sans, sans-serif"
                  fontWeight="700"
                >
                  {rowBodies.map((b, bIdx) => {
                    const fmt = formatBody(b);
                    return (
                      <tspan key={b} fill={fmt.color}>
                        {bIdx > 0 ? ' ' : ''}
                        {fmt.text}
                      </tspan>
                    );
                  })}
                </text>
              ))}
            </g>
          );
        })}
      </svg>
    );
  }

  // South Indian Square Chart
  const cell = 78;
  const pad = 4;

  return (
    <svg
      viewBox="0 0 320 320"
      style={{ width: '100%', maxWidth: 340, display: 'block', margin: '0 auto' }}
      role="img"
      aria-label={`${chart.code} ${chart.name} South Indian Chart`}
    >
      <rect x={pad} y={pad} width={cell * 4} height={cell * 4} rx="4" fill="#FDF9F1" stroke="#B69868" strokeWidth="1.6" />

      {/* Center info box */}
      <rect
        x={pad + cell}
        y={pad + cell}
        width={cell * 2}
        height={cell * 2}
        fill="#FAF2E4"
        stroke="#B69868"
        strokeWidth="1.2"
      />
      <text
        x="160"
        y="152"
        textAnchor="middle"
        fontFamily="Cormorant Garamond, serif"
        fontSize="20"
        fontWeight="700"
        fill="#272D3F"
      >
        {chart.code}
      </text>
      <text
        x="160"
        y="172"
        textAnchor="middle"
        fontFamily="Plus Jakarta Sans, sans-serif"
        fontSize="11.5"
        fontWeight="600"
        fill="#7A6546"
      >
        {chart.name}
      </text>
      <text
        x="160"
        y="190"
        textAnchor="middle"
        fontFamily="Plus Jakarta Sans, sans-serif"
        fontSize="10.5"
        fill="#9A7E52"
      >
        Lagna: {chart.lagna_rashi}
      </text>

      {/* 12 Sign Cells */}
      {Array.from({ length: 12 }, (_, signIdx) => {
        const { col, row } = SOUTH_GRID[signIdx];
        const x = pad + col * cell;
        const y = pad + row * cell;
        const bodies = chart.signs[String(signIdx)] || [];
        const isLagna = signIdx === chart.lagna_sign;

        const rows: string[][] = [];
        for (let i = 0; i < bodies.length; i += 2) {
          rows.push(bodies.slice(i, i + 2));
        }

        return (
          <g key={signIdx}>
            <rect
              x={x}
              y={y}
              width={cell}
              height={cell}
              fill={isLagna ? '#FDF1E8' : 'transparent'}
              stroke="#CBB38B"
              strokeWidth="1.1"
            />
            {/* Diagonal Lagna tick */}
            {isLagna && (
              <line x1={x} y1={y + 16} x2={x + 16} y2={y} stroke="#B33B1D" strokeWidth="1.4" />
            )}
            <text
              x={x + cell - 5}
              y={y + 13}
              textAnchor="end"
              fontSize="9.5"
              fontFamily="JetBrains Mono, monospace"
              fill="#A58A5E"
            >
              {RASHI_SHORT[signIdx]}
            </text>

            {rows.map((rowBodies, rIdx) => (
              <text
                key={rIdx}
                x={x + cell / 2}
                y={y + 30 + rIdx * 14}
                textAnchor="middle"
                fontSize="11"
                fontFamily="Plus Jakarta Sans, sans-serif"
                fontWeight="700"
              >
                {rowBodies.map((b, bIdx) => {
                  const fmt = formatBody(b);
                  return (
                    <tspan key={b} fill={fmt.color}>
                      {bIdx > 0 ? ' ' : ''}
                      {fmt.text}
                    </tspan>
                  );
                })}
              </text>
            ))}
          </g>
        );
      })}
    </svg>
  );
};
