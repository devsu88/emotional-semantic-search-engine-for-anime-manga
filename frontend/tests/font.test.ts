import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from 'vitest';
// @ts-expect-error: a plain .mjs script without type declarations
import { japaneseChars, unicodeRange } from '../scripts/subset-font.mjs';

const src = join(process.cwd(), 'src');

function sources(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) return entry.name === 'gen' ? [] : sources(path);
    return /\.(ts|tsx)$/.test(entry.name) ? [path] : [];
  });
}

test('Japanese text lives only in lib/mood.ts, where the font subset reads it', () => {
  const elsewhere = sources(src).filter(
    (path) => !path.endsWith('lib/mood.ts') && japaneseChars(readFileSync(path, 'utf8')).length > 0,
  );
  expect(elsewhere).toEqual([]);
});

test('the subset font covers every Japanese character: run scripts/subset-font.mjs if not', () => {
  const wanted = unicodeRange(japaneseChars(readFileSync(join(src, 'lib/mood.ts'), 'utf8')));
  const theme = readFileSync(join(src, 'styles/theme.css'), 'utf8');
  const declared = /unicode-range:\s*([^;]+);/.exec(theme)?.[1]?.replace(/\s+/g, ' ').trim();
  expect(declared).toBe(wanted);
});
