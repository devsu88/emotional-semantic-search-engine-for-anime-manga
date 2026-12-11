/** How the page shows a missing value (spec FR-3). */
export const MISSING = '—';

export const formatCount = (n: number): string => n.toLocaleString('en-US');

export const formatRank = (rank: number): string => String(rank).padStart(2, '0');

export const formatScore = (score: number | null): string => (score === null ? MISSING : score.toFixed(2));

export const formatYear = (year: number | null): string => (year === null ? MISSING : String(year));

export function formatEpisodes(episodes: number | null): string {
  if (episodes === null) return `${MISSING} eps`;
  return episodes === 1 ? '1 ep' : `${episodes} eps`;
}

/** A slider value with its sign: +0.60, −0.35, 0.00. */
export function formatSigned(value: number): string {
  const sign = value > 0 ? '+' : value < 0 ? '−' : '';
  return sign + Math.abs(value).toFixed(2);
}

export function popularityMeaning(value: number): string {
  if (value > 0.05) return 'leaning mainstream';
  if (value < -0.05) return 'hidden gems';
  return 'ignore popularity';
}

export const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;
