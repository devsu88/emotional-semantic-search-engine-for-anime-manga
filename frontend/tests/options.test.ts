import { describe, expect, test } from 'vitest';
import {
  DEFAULT_OPTIONS,
  describeOptions,
  optionsProblem,
  type SearchOptions,
  toSearchRequest,
  withoutFilters,
} from '../src/lib/options';

const options = (changes: Partial<SearchOptions>): SearchOptions => ({ ...DEFAULT_OPTIONS, ...changes });

describe('toSearchRequest', () => {
  test('defaults send no filters and the notebook popularity', () => {
    expect(toSearchRequest('  a cozy show  ', DEFAULT_OPTIONS)).toEqual({
      query: 'a cozy show',
      popularity: 0.6,
      filters: { genres: [], year_from: null, year_to: null, min_score: null },
    });
  });

  test('every option reaches the request', () => {
    const chosen = options({
      genres: ['Drama', 'Romance'],
      yearFrom: '1999',
      yearTo: ' 2010 ',
      minScore: 7.5,
      popularity: -0.35,
    });
    expect(toSearchRequest('rain', chosen)).toEqual({
      query: 'rain',
      popularity: -0.35,
      filters: { genres: ['Drama', 'Romance'], year_from: 1999, year_to: 2010, min_score: 7.5 },
    });
  });

  test('a minimum score of 0 means off', () => {
    expect(toSearchRequest('rain', options({ minScore: 0 })).filters?.min_score).toBeNull();
  });
});

describe('optionsProblem', () => {
  test.each([
    [options({}), null],
    [options({ yearFrom: '2000', yearTo: '2000' }), null],
    [options({ yearFrom: '2010', yearTo: '2000' }), 'The "from" year comes after the "to" year.'],
    [options({ yearFrom: '2000.5' }), 'Years must be whole numbers, like 2004.'],
  ])('%j', (chosen, problem) => {
    expect(optionsProblem(chosen)).toBe(problem);
  });
});

test('clearing filters keeps the popularity', () => {
  const cleared = withoutFilters(
    options({ genres: ['Drama'], yearFrom: '1990', minScore: 6, popularity: 0.2 }),
  );
  expect(cleared).toEqual({ ...DEFAULT_OPTIONS, popularity: 0.2 });
});

test.each([
  [options({}), 'no filters · popularity +0.60'],
  [options({ genres: ['Drama'], popularity: 0 }), '1 filter · popularity 0.00'],
  [
    options({ genres: ['Drama', 'Romance'], yearTo: '2001', minScore: 7, popularity: -1 }),
    '4 filters · popularity −1.00',
  ],
])('describeOptions %#', (chosen, summary) => {
  expect(describeOptions(chosen)).toBe(summary);
});
