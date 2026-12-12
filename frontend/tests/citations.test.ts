import { describe, expect, test } from 'vitest';
import { anchorUid, citedUids, picksOf } from '../src/lib/citations';

describe('anchorUid', () => {
  test.each([
    ['#anime-345', 345],
    ['#anime-0', 0],
    ['#anime-', null],
    ['#anime-12x', null],
    ['https://myanimelist.net/anime/345', null],
    ['javascript:alert(1)', null],
    [' #anime-1', null],
  ])('%s → %s', (href, uid) => {
    expect(anchorUid(href)).toBe(uid);
  });
});

describe('citedUids', () => {
  test('keeps the order of the first link to each title', () => {
    const answer = [
      'Two picks:',
      '### [B](#anime-2)',
      'Like [A](#anime-1) but slower; [B](#anime-2) again.',
      '- [C](#anime-3) in a list',
      '',
      '| Title | Why |',
      '|---|---|',
      '| [D](#anime-4) | a table |',
    ].join('\n');
    expect(citedUids(answer)).toEqual([2, 1, 3, 4]);
  });

  test('ignores other links and bare mentions', () => {
    expect(
      citedUids('See [MAL](https://myanimelist.net/anime/5), #anime-6 and <https://x.example>.'),
    ).toEqual([]);
  });
});

describe('picksOf', () => {
  test('keeps only titles on the page, in citation order', () => {
    const onPage = new Map([
      [10, 1],
      [20, 2],
      [30, 3],
    ]);
    expect(picksOf('[X](#anime-30) and [Y](#anime-99) then [Z](#anime-10)', onPage)).toEqual([30, 10]);
  });
});
