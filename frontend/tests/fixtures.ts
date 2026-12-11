// Invented data in the shapes of the API (no MyAnimeList text in the repo).
import type { MetaResponse, SearchResponse, SearchResult } from '../src/api/gen';

export const META: MetaResponse = {
  titles: 24,
  snapshot: 'Invented catalog (offline mode)',
  genres: [
    'Drama',
    'Comedy',
    'Fantasy',
    'Slice of Life',
    'Romance',
    'Action',
    'Adventure',
    'Mystery',
    'Sci-Fi',
    'School',
    'Supernatural',
    'Music',
    'Sports',
    'Mecha',
  ].map((name, index) => ({ name, count: 20 - index })),
  years: { min: 1988, max: 2021 },
  moods: ['neutral', 'melancholic', 'epic', 'romantic', 'dark', 'lighthearted', 'cozy'],
  limits: { query: [3, 500], followups: 8, message: 1000 },
  models: { chat: 'offline/scripted', embedding: 'offline/feature-hashing' },
  index: { status: 'ready', built_at: '2026-12-11T09:00:00Z', partial: false },
};

const NAMES = [
  'Teacup Hill Inn',
  'Lanterns over Mirefield',
  'The Clockwork Orchard',
  'Paper Moon Courier',
  'Saltwind Academy',
  'Echoes of Ninefold Bay',
  'Cinder & Thistle',
  'Starlit Ferry Line',
  'A Quiet Year in Hollowmere',
  'Riverstone Bakery Club',
];

export function result(rank: number, changes: Partial<SearchResult> = {}): SearchResult {
  const uid = 900000 + rank;
  return {
    uid,
    rank,
    title: NAMES[rank - 1] ?? `Invented title ${rank}`,
    year: 2000 + rank,
    episodes: rank === 3 ? 1 : 12,
    score: 8 - rank / 10,
    popularity_rank: rank * 100,
    genres: ['Slice of Life', 'Drama'],
    synopsis: `An invented synopsis for title ${rank}. Nothing here comes from a real catalog.`,
    image_url: null,
    url: `https://myanimelist.net/anime/${uid}`,
    similarity: 0.8 - rank / 100,
    combined: 0.7 - rank / 100,
    ...changes,
  };
}

export const SEARCH: SearchResponse = {
  mood: 'cozy',
  popularity: 0.6,
  results: Array.from({ length: 10 }, (_, index) => result(index + 1)),
  timings_ms: { embed: 1, query: 2, rank: 0, total: 3 },
};
