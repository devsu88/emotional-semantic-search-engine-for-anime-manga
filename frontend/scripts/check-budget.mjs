// Size budget of the production build (spec NFR-7): what the browser loads before any interaction.
// The initial JS and CSS are the files dist/index.html references; lazy chunks are not counted.
import { readFileSync } from 'node:fs';
import { gzipSync } from 'node:zlib';

const LIMITS_KB = { js: 200, css: 30 };
const dist = new URL('../dist/', import.meta.url);
const html = readFileSync(new URL('index.html', dist), 'utf8');

const sizes = { js: 0, css: 0 };
for (const [, path, ext] of html.matchAll(/(?:src|href)="\/(assets\/[^"]+\.(js|css))"/g)) {
  sizes[ext] += gzipSync(readFileSync(new URL(path, dist))).length;
}

const kb = (bytes) => (bytes / 1024).toFixed(1);
console.log(
  `initial JS ${kb(sizes.js)} KB gz (limit ${LIMITS_KB.js}), CSS ${kb(sizes.css)} KB gz (limit ${LIMITS_KB.css})`,
);
const over = Object.keys(LIMITS_KB).filter((ext) => sizes[ext] > LIMITS_KB[ext] * 1024);
if (sizes.js === 0) {
  console.error('budget check found no JS in dist/index.html');
  process.exit(1);
}
if (over.length > 0) {
  console.error(`budget exceeded: ${over.join(', ')}`);
  process.exit(1);
}
console.log('budget ok');
