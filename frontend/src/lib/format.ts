/** Formatting helpers for daily timing scores and classical house ordinals. */

export function formatOrdinal(n: number): string {
  const num = Math.trunc(n);
  const abs = Math.abs(num);
  const mod100 = abs % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${num}th`;
  switch (abs % 10) {
    case 1:
      return `${num}st`;
    case 2:
      return `${num}nd`;
    case 3:
      return `${num}rd`;
    default:
      return `${num}th`;
  }
}

/** Map backend raw score (-5..+4) cleanly onto an intuitive 1..10 display scale. */
export function normalizeTimingScore(rawScore: number): number {
  return Math.max(1, Math.min(10, Math.round(rawScore + 6)));
}
