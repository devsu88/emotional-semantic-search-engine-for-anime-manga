import type { SearchRequest } from '../api/gen';
import { formatSigned, plural } from './format';

/** The Options panel as the user set it. Years stay text until a search sends them. */
export type SearchOptions = {
  genres: string[];
  yearFrom: string;
  yearTo: string;
  /** 0 means off. */
  minScore: number;
  popularity: number;
};

/** Popularity ignored: the evals judged it better than the notebook's weights (spec C-8). */
export const DEFAULT_POPULARITY = 0;
/** The notebook's weights, 0.3 / 0.1 / 0.6 (spec §4.2). */
export const NOTEBOOK_POPULARITY = 0.6;

export const DEFAULT_OPTIONS: SearchOptions = {
  genres: [],
  yearFrom: '',
  yearTo: '',
  minScore: 0,
  popularity: DEFAULT_POPULARITY,
};

/** "Clear filters" keeps the popularity slider: it orders the results, it filters nothing. */
export function withoutFilters(options: SearchOptions): SearchOptions {
  return { ...DEFAULT_OPTIONS, popularity: options.popularity };
}

const year = (text: string): number | null => (text.trim() === '' ? null : Number(text));

/** Why these options cannot be sent, or null. */
export function optionsProblem(options: SearchOptions): string | null {
  const from = year(options.yearFrom);
  const to = year(options.yearTo);
  if ([from, to].some((value) => value !== null && !Number.isInteger(value))) {
    return 'Years must be whole numbers, like 2004.';
  }
  if (from !== null && to !== null && from > to) return 'The "from" year comes after the "to" year.';
  return null;
}

export function toSearchRequest(query: string, options: SearchOptions): SearchRequest {
  return {
    query: query.trim(),
    popularity: options.popularity,
    filters: {
      genres: [...options.genres],
      year_from: year(options.yearFrom),
      year_to: year(options.yearTo),
      min_score: options.minScore > 0 ? options.minScore : null,
    },
  };
}

export function filterCount(options: SearchOptions): number {
  const years = options.yearFrom.trim() !== '' || options.yearTo.trim() !== '' ? 1 : 0;
  return options.genres.length + years + (options.minScore > 0 ? 1 : 0);
}

/** One line for the folded Options panel on small screens. */
export function describeOptions(options: SearchOptions): string {
  const count = filterCount(options);
  const filters = count === 0 ? 'no filters' : plural(count, 'filter', 'filters');
  return `${filters} · popularity ${formatSigned(options.popularity)}`;
}
