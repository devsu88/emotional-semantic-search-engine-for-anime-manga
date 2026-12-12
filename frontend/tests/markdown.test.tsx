import { cleanup, render } from '@testing-library/react';
import { afterEach, describe, expect, test } from 'vitest';
import { Markdown } from '../src/components/Markdown';
import { settle } from '../src/lib/markdown';

afterEach(cleanup);

const RANKS = new Map([
  [345, 3],
  [30771, 8],
]);

function renderAnswer(text: string, { badges = true, streaming = false } = {}) {
  return render(
    <div>
      <Markdown text={text} streaming={streaming} ranks={RANKS} badges={badges} />
    </div>,
  ).container;
}

describe('the link rule', () => {
  test('a link to a title on the page stays an in-page link', () => {
    const page = renderAnswer('### [Emma](#anime-345)\nA maid in London.');
    const links = page.querySelectorAll('a');
    expect(links).toHaveLength(1);
    expect(links[0]?.getAttribute('href')).toBe('#anime-345');
    expect(links[0]?.textContent).toBe('Emma');
    expect(page.querySelector('h3')?.textContent).toContain('Emma');
  });

  test('any other link becomes plain text', () => {
    const page = renderAnswer(
      [
        '[Not on the page](#anime-999) [MAL](https://myanimelist.net/anime/1)',
        '[Script](javascript:alert(1)) https://bare.example <https://auto.example>',
        '![poster](https://images.example/p.jpg) [ref][1]',
        '',
        '[1]: https://ref.example',
      ].join('\n'),
    );
    expect(page.querySelectorAll('a')).toHaveLength(0);
    expect(page.querySelectorAll('img')).toHaveLength(0);
    expect(page.textContent).toContain('Not on the page');
    expect(page.textContent).toContain('https://bare.example');
    expect(page.textContent).toContain('poster');
  });

  test('raw HTML is shown as text, never rendered', () => {
    const page = renderAnswer(
      '<script>alert(1)</script>\n\nHello <b>bold</b> <img src=x onerror=alert(1)> <a href="https://x.example">x</a>',
    );
    expect(page.querySelector('script, b, img, a')).toBeNull();
    expect(page.textContent).toContain('<script>alert(1)</script>');
    expect(page.textContent).toContain('<img src=x onerror=alert(1)>');
  });

  test('entities show as characters, code keeps its text', () => {
    const page = renderAnswer('Tom &amp; Jerry &lt;3 &#x2764; `a &amp; b`');
    expect(page.textContent).toContain('Tom & Jerry <3 ❤');
    expect(page.querySelector('code')?.textContent).toBe('a &amp; b');
  });
});

describe('PICK badges', () => {
  test('only the first link to each title gets one, with its rank', () => {
    const page = renderAnswer('[Emma](#anime-345), [Mudai](#anime-30771), and [Emma](#anime-345) again.');
    const badges = [...page.querySelectorAll('.vs-pick')].map((badge) => badge.textContent);
    expect(badges).toEqual(['PICK · 03', 'PICK · 08']);
  });

  test('follow-up answers get none', () => {
    const page = renderAnswer('[Emma](#anime-345)', { badges: false });
    expect(page.querySelectorAll('.vs-pick')).toHaveLength(0);
    expect(page.querySelectorAll('a')).toHaveLength(1);
  });
});

describe('Markdown blocks', () => {
  test('lists, emphasis and headings render as elements', () => {
    const page = renderAnswer('# Big\n\n**Why:** it is *quiet*.\n\n1. one\n2. two\n\n- a\n- b');
    expect(page.querySelector('h3')?.textContent).toBe('Big');
    expect(page.querySelector('strong')?.textContent).toBe('Why:');
    expect(page.querySelector('em')?.textContent).toBe('quiet');
    expect(page.querySelectorAll('ol > li')).toHaveLength(2);
    expect(page.querySelectorAll('ul > li')).toHaveLength(2);
  });
});

describe('settle', () => {
  test.each([
    ['### [Teacup Hill', '### Teacup Hill'],
    ['### [Teacup Hill Inn]', '### Teacup Hill Inn'],
    ['### [Teacup Hill Inn](#anime-9000', '### Teacup Hill Inn'],
    ['### [Teacup Hill Inn](#anime-900016)', '### [Teacup Hill Inn](#anime-900016)'],
    ['Why **it fits', 'Why **it fits**'],
    ['Why **', 'Why '],
    ['Use `code', 'Use `code`'],
    ['done.\n### [Next', 'done.\n### Next'],
    ['[A](#anime-1) and [B', '[A](#anime-1) and B'],
    ['plain text', 'plain text'],
  ])('%j → %j', (streamed, shown) => {
    expect(settle(streamed)).toBe(shown);
  });

  test('a streaming answer never shows half a link', () => {
    const page = renderAnswer('### [Emma](#anime-34', { streaming: true });
    expect(page.textContent).toBe('Emma');
    expect(page.querySelectorAll('a')).toHaveLength(0);
  });
});
