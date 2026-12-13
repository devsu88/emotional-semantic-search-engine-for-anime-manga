// NFR-5: axe finds no serious or critical violation in any state, at 1440 and 390 px, light and dark.
import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import {
  answered,
  answers,
  COZY,
  expect,
  firstAnswer,
  hold,
  openApp,
  panels,
  RATE_LIMITED_STREAM,
  search,
  settled,
  test,
} from './fixtures';

const SIZES = [
  { name: 'desktop', viewport: { width: 1440, height: 900 } },
  { name: 'mobile', viewport: { width: 390, height: 844 } },
] as const;
const THEMES = ['light', 'dark'] as const;

type Result = Awaited<ReturnType<AxeBuilder['analyze']>>['violations'][number];

async function expectAccessible(page: Page, state: string): Promise<void> {
  await settled(page);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(serious(violations), `axe, ${state}`).toEqual([]);
  await expectContrast(page, state);
}

/**
 * The paper grain and the screentones are background images, so axe cannot tell the colour behind
 * the text that sits on them (the page ground, the error panels) and reports its contrast as
 * "incomplete", neither passed nor failed. Here the images go (a constructed style sheet, which the
 * CSP allows) and axe checks that contrast on the solid colours.
 * The Japanese sound effects are left out: they are pure decoration, hidden from screen readers
 * (spec §7.2), which WCAG 1.4.3 exempts; the yellow ones carry an ink outline that axe cannot see.
 */
async function expectContrast(page: Page, state: string): Promise<void> {
  await page.evaluate(() => {
    const flat = new CSSStyleSheet();
    flat.replaceSync('*, *::before, *::after { background-image: none !important; }');
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, flat];
  });
  const { violations } = await new AxeBuilder({ page })
    .withRules(['color-contrast'])
    .exclude('[lang="ja"][aria-hidden="true"]')
    .analyze();
  await page.evaluate(() => {
    document.adoptedStyleSheets = document.adoptedStyleSheets.slice(0, -1);
  });
  expect(serious(violations), `contrast without screentones, ${state}`).toEqual([]);
}

function serious(violations: Result[]): string[] {
  return violations
    .filter((violation) => violation.impact === 'serious' || violation.impact === 'critical')
    .map(
      (violation) => `${violation.id}: ${violation.nodes.map((node) => node.target.join(' ')).join(', ')}`,
    );
}

/** On a phone the options fold away under a disclosure: open them so axe sees them. */
async function openOptions(page: Page): Promise<void> {
  const disclosure = page.getByRole('button', { name: /^Options/ });
  if (await disclosure.isVisible()) {
    await disclosure.click();
    await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
  }
}

for (const size of SIZES) {
  for (const theme of THEMES) {
    test.describe(`${size.name}, ${theme}`, () => {
      test.use({ viewport: size.viewport, colorScheme: theme });

      test('the way to an answer passes axe', async ({ page }) => {
        await openApp(page);
        await expectAccessible(page, 'empty');
        await openOptions(page);
        await expectAccessible(page, 'options open');
        await page.getByRole('button', { name: 'All 26 genres…' }).click();
        await expectAccessible(page, 'genre dialog');
        await page.keyboard.press('Escape');

        const releaseSearch = await hold(page, '/api/search');
        const releaseChat = await hold(page, '/api/chat');
        await search(page);
        await expect(page.getByText('Searching 24 titles…')).toBeVisible();
        await expectAccessible(page, 'searching');
        releaseSearch();
        await expect(panels(page)).toHaveCount(10);
        await expectAccessible(page, 'waiting for the advisor');
        releaseChat();
        await answered(page);
        await expectAccessible(page, 'results');

        await page.getByLabel('Ask the advisor about these panels').fill('Which one is shorter?');
        await page.getByRole('button', { name: 'Ask', exact: true }).click();
        await expect(answers(page)).toHaveCount(2);
        await expect(answers(page).last()).toHaveAttribute('aria-busy', 'false');
        await expectAccessible(page, 'follow-up');
      });

      test('the privacy notice of free models passes axe', async ({ page }) => {
        // The demo's models are free (intent 0002); the offline server's are not, so meta is edited.
        await page.route('**/api/meta', async (route) => {
          const response = await route.fetch();
          const meta = await response.json();
          const models = { chat: 'vendor/chat:free', embedding: 'vendor/embedding:free' };
          await route.fulfill({ response, json: { ...meta, models } });
        });
        await openApp(page);
        await expect(page.getByText(/go to free AI models/)).toBeVisible();
        await expectAccessible(page, 'privacy notice');
      });

      test('the failures pass axe', async ({ page }) => {
        await page.route(
          '**/api/chat',
          (route) =>
            route.fulfill({
              contentType: 'text/event-stream',
              headers: { 'x-vercel-ai-ui-message-stream': 'v1' },
              body: RATE_LIMITED_STREAM,
            }),
          { times: 1 },
        );
        await openApp(page);
        await search(page);
        await expect(firstAnswer(page).getByRole('button', { name: 'Try again' })).toBeVisible();
        await expectAccessible(page, 'advisor error');

        const releaseChat = await hold(page, '/api/chat');
        await firstAnswer(page).getByRole('button', { name: 'Try again' }).click();
        await firstAnswer(page).getByRole('button', { name: 'Stop' }).click();
        releaseChat();
        await expect(firstAnswer(page)).toContainText('You stopped the advisor before it answered.');
        await expectAccessible(page, 'stopped');

        await openOptions(page);
        await page.getByRole('button', { name: 'Romance', exact: true }).click();
        await page.getByRole('button', { name: 'Action', exact: true }).click();
        await search(page);
        await expect(page.getByRole('heading', { name: 'No titles match these filters.' })).toBeVisible();
        await expectAccessible(page, 'no results');

        await page.route('**/api/search', (route) =>
          route.fulfill({
            status: 503,
            json: { detail: { code: 'index_missing', message: 'There is no search index yet.' } },
          }),
        );
        await search(page);
        await expect(page.getByRole('heading', { name: 'There is no search index yet.' })).toBeVisible();
        await expectAccessible(page, 'index missing');
      });
    });
  }
}

/** The example queries the fixture index files under each mood (and the cozy one of the flows). */
const MOODS = {
  neutral: 'Qualcosa di malinconico e delicato, come un pomeriggio di pioggia',
  melancholic:
    "I'm looking for a melancholic, quiet, and reflective anime, maybe with a slightly mysterious or supernatural atmosphere",
  epic: 'I want something truly epic and inspiring, that gives me a huge emotional and visual charge',
  romantic: 'a tear-jerking romantic story between a boy and a girl from different social classes',
  dark: 'Recommend something dark, psychological, a bit unsettling, that makes you think about human nature',
  lighthearted: 'I need to unwind with a light, funny romantic comedy that makes me feel good',
  cozy: COZY,
} as const;

for (const theme of THEMES) {
  test.describe(`every mood, ${theme}`, () => {
    test.use({ colorScheme: theme });

    for (const [mood, query] of Object.entries(MOODS)) {
      test(`${mood}: the mood's colours keep text readable`, async ({ page }) => {
        await openApp(page);
        await search(page, query);
        await answered(page);
        await expect(page.locator('[data-mood]')).toHaveAttribute('data-mood', mood);
        // The mood badge, a pressed genre stamp and the reader's caption boxes take the mood's colour.
        await page.getByRole('button', { name: 'Drama', exact: true }).click();
        await page.getByLabel('Ask the advisor about these panels').fill('Which one is shorter?');
        await page.getByRole('button', { name: 'Ask', exact: true }).click();
        await expect(answers(page)).toHaveCount(2);
        await expect(answers(page).last()).toHaveAttribute('aria-busy', 'false');
        await expectAccessible(page, mood);
      });
    }
  });
}
