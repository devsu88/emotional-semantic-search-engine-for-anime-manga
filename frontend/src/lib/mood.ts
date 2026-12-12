import type { SearchResponse } from '../api/gen';

export type Mood = SearchResponse['mood'];

/**
 * Every Japanese word on the page lives in this file. They are decoration, hidden from screen readers
 * (spec §7.2), and scripts/subset-font.mjs cuts the display font's Japanese glyphs down to them.
 */
export const SOUNDS = {
  empty: 'シーン',
  searching: 'ドドド',
  error: 'ガーン',
  masthead: '感情検索',
} as const;

export const MOODS: Record<Mood, { label: string; sound: string }> = {
  neutral: { label: 'Neutral', sound: 'ドン' },
  melancholic: { label: 'Melancholic', sound: 'しとしと' },
  epic: { label: 'Epic', sound: 'ドドド' },
  romantic: { label: 'Romantic', sound: 'ドキドキ' },
  dark: { label: 'Dark', sound: 'ゴゴゴ' },
  lighthearted: { label: 'Lighthearted', sound: 'ワイワイ' },
  cozy: { label: 'Cozy', sound: 'ほっこり' },
};
