// What every browser test shares: guards that fail a test on a CSP violation, an uncaught error or a
// request to another site, stand-in posters, and the steps the tests repeat.
import { test as base, expect, type Locator, type Page, type Request } from '@playwright/test';

export { expect };

/** The query of the offline flows: the fixture index calls it cozy and puts Teacup Hill Inn first. */
export const COZY = 'something cozy with good food and kind friends';

/** This title's poster fails to load, to show the drawn placeholder of a broken image. */
export const BROKEN_POSTER = 900012;

/** The stream the server sends when OpenRouter answers 429 (as in backend/tests/test_chat.py). */
export const RATE_LIMITED_STREAM = `${[
  { type: 'start' },
  { type: 'error', errorText: 'upstream_rate_limited' },
  { type: 'finish-step' },
  { type: 'finish', finishReason: 'error' },
]
  .map((chunk) => `data: ${JSON.stringify(chunk)}\n\n`)
  .join('')}data: [DONE]\n\n`;

const POSTER = /^https:\/\/cdn\.myanimelist\.net\/images\/anime\/\d+\/(\d+)\./;
const HUES = [8, 38, 152, 205, 262, 330];

/** The invented titles have no real posters: each gets a drawn stand-in, served at the CDN address. */
function poster(uid: number): string {
  const hue = HUES[uid % HUES.length] ?? 0;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="225" height="320" viewBox="0 0 225 320">
  <rect width="225" height="320" fill="hsl(${hue} 45% 62%)"/>
  <circle cx="150" cy="96" r="54" fill="hsl(${hue} 70% 88%)"/>
  <path d="M0 250 L70 170 L120 220 L170 150 L225 214 V320 H0 Z" fill="hsl(${hue} 40% 30%)"/>
</svg>`;
}

type Guard = { violations: string[]; errors: string[]; external: string[] };

export const test = base.extend<{ guard: Guard }>({
  guard: [
    async ({ page, baseURL }, use) => {
      const guard: Guard = { violations: [], errors: [], external: [] };
      await page.exposeFunction('__vsViolation', (text: string) => guard.violations.push(text));
      await page.addInitScript(() => {
        document.addEventListener('securitypolicyviolation', (event) => {
          const report = (window as unknown as { __vsViolation: (text: string) => void }).__vsViolation;
          report(`${event.effectiveDirective} ${event.blockedURI}`);
        });
      });
      page.on('pageerror', (error) => guard.errors.push(error.message));
      page.on('console', (message) => {
        // A failed poster and the error responses the tests stage are logged as failed resources.
        if (message.type() === 'error' && !message.text().startsWith('Failed to load resource')) {
          guard.errors.push(message.text());
        }
      });
      await page.route(
        (url) => !url.href.startsWith(`${baseURL}/`),
        async (route) => {
          const uid = Number(POSTER.exec(route.request().url())?.[1]);
          if (!uid) {
            guard.external.push(route.request().url());
            await route.abort('blockedbyclient');
          } else if (uid === BROKEN_POSTER) {
            await route.abort('failed');
          } else {
            await route.fulfill({ contentType: 'image/svg+xml', body: poster(uid) });
          }
        },
      );
      await use(guard);
      expect(guard.violations, 'Content Security Policy violations').toEqual([]);
      expect(guard.errors, 'errors in the page').toEqual([]);
      expect(guard.external, 'requests to other sites').toEqual([]);
    },
    { auto: true },
  ],
});

/** Opens the page and waits for /api/meta to fill it in. */
export async function openApp(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.getByRole('banner')).toContainText('24 titles');
}

export const queryBox = (page: Page): Locator => page.getByLabel('What do you feel like watching?');
export const searchButton = (page: Page): Locator =>
  page.getByRole('button', { name: 'Search', exact: true });

export async function search(page: Page, query = COZY): Promise<void> {
  await queryBox(page).fill(query);
  await searchButton(page).click();
}

export const status = (page: Page): Locator => page.getByRole('status');
export const panels = (page: Page): Locator =>
  page.getByRole('region', { name: /^\d+ panels?$/ }).getByRole('listitem');
export const firstAnswer = (page: Page): Locator =>
  page.getByRole('region', { name: "The advisor's answer" });
export const answers = (page: Page): Locator => page.locator('.vs-answer');

/** Waits until the first answer is complete and the page has announced the advisor's picks. */
export async function answered(page: Page, results = 10): Promise<void> {
  await expect(status(page)).toHaveText(
    new RegExp(`^${results} results?\\. The advisor picked \\d titles?\\.$`),
  );
}

/** The requests the page sent to one API route, in order. */
export function requests(page: Page, path: string): Request[] {
  const sent: Request[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === path) sent.push(request);
  });
  return sent;
}

/** Holds the next request to an API route until the returned function is called. */
export async function hold(page: Page, path: string): Promise<() => void> {
  let release = () => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      await released;
      // The page may have given up on the request in the meantime (Stop, a new search).
      await route.continue().catch(() => {});
    },
    { times: 1 },
  );
  return release;
}

/** Waits for the entrance animations to end, so checks see the page as it settles. */
export async function settled(page: Page): Promise<void> {
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Number.POSITIVE_INFINITY)
        .map((animation) => animation.finished.catch(() => undefined)),
    ),
  );
}

export async function runningAnimations(page: Page): Promise<number> {
  return page.evaluate(
    () => document.getAnimations().filter((animation) => animation.playState === 'running').length,
  );
}
