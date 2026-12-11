// Cuts Dela Gothic One's Japanese glyphs (944 KB) down to the characters the page shows: the sound
// effects and the masthead, all in src/lib/mood.ts. Run it after changing that text, then copy the
// printed unicode-range into src/styles/theme.css (tests/font.test.ts fails until they match):
//   node scripts/subset-font.mjs
// It needs uv: fonttools runs through uvx, at the version pinned below.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';

const FONTTOOLS = 'fonttools[woff]==4.69.1';

export const JAPANESE = /[　-ヿ一-鿿]/gu;

export function japaneseChars(text) {
  return [...new Set(text.match(JAPANESE) ?? [])].sort();
}

export function unicodeRange(chars) {
  return chars.map((char) => `U+${char.codePointAt(0).toString(16).toUpperCase()}`).join(', ');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = fileURLToPath(new URL('..', import.meta.url));
  const source = `${root}node_modules/@fontsource/dela-gothic-one/files/dela-gothic-one-japanese-400-normal.woff2`;
  const output = `${root}src/assets/fonts/dela-gothic-one-sfx.woff2`;
  const chars = japaneseChars(readFileSync(`${root}src/lib/mood.ts`, 'utf8'));
  execFileSync(
    'uvx',
    [
      '--quiet',
      '--from',
      FONTTOOLS,
      'pyftsubset',
      source,
      `--text=${chars.join('')}`,
      '--flavor=woff2',
      // Keep the vertical forms (the masthead is set vertically) and the OFL notice in the name table.
      '--layout-features=*',
      '--name-IDs=*',
      `--output-file=${output}`,
    ],
    { stdio: 'inherit' },
  );
  console.log(`${chars.length} glyphs → src/assets/fonts/dela-gothic-one-sfx.woff2`);
  console.log(`unicode-range: ${unicodeRange(chars)};`);
}
