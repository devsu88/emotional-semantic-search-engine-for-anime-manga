// Screenshots of the states, for the comparison with the mock and for the pull request (spec §7).
// They land in test-results/screens/; nothing is compared automatically.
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

const MELANCHOLIC =
  "I'm looking for a melancholic, quiet, and reflective anime, maybe with a slightly mysterious or supernatural atmosphere";

async function shoot(page: Page, name: string): Promise<void> {
  // The whole page in one picture: load the posters below the fold, and hide the spell checker's marks.
  await page.evaluate(() => {
    for (const image of document.images) image.loading = 'eager';
    for (const box of document.querySelectorAll('textarea, input')) box.setAttribute('spellcheck', 'false');
  });
  await page.waitForFunction(() => [...document.images].every((image) => image.complete));
  await settled(page);
  await page.screenshot({
    path: `${test.info().project.outputDir}/screens/${name}.png`,
    fullPage: true,
    animations: 'disabled',
    caret: 'hide',
  });
}

async function followUp(page: Page, question: string): Promise<void> {
  await page.getByLabel('Ask the advisor about these panels').fill(question);
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(answers(page).last()).toHaveAttribute('aria-busy', 'false');
}

const SIZES = [
  { name: 'desktop', viewport: { width: 1440, height: 900 } },
  { name: 'mobile', viewport: { width: 390, height: 844 } },
] as const;

for (const size of SIZES) {
  for (const theme of ['light', 'dark'] as const) {
    test.describe(`${size.name}, ${theme}`, () => {
      test.use({ viewport: size.viewport, colorScheme: theme });
      const name = (state: string) => `${size.name}-${theme}-${state}`;

      test('screenshots of the way to an answer', async ({ page }) => {
        await openApp(page);
        await shoot(page, name('1-empty'));
        const release = await hold(page, '/api/search');
        await search(page, theme === 'light' ? COZY : MELANCHOLIC);
        await expect(page.getByText('Searching 24 titles…')).toBeVisible();
        await shoot(page, name('2-searching'));
        release();
        await answered(page);
        await shoot(page, name('3-results'));
        await followUp(page, 'Which of the two is better for a quiet evening?');
        await followUp(page, 'Quale dei due è più adatto a una serata tranquilla?');
        await shoot(page, name('4-follow-up'));
      });

      test('screenshots of the failures', async ({ page }) => {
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
        await expect(panels(page)).toHaveCount(10);
        await shoot(page, name('5-advisor-error'));

        await page.route('**/api/search', (route) =>
          route.fulfill({
            status: 503,
            json: { detail: { code: 'index_missing', message: 'There is no search index yet.' } },
          }),
        );
        await search(page);
        await expect(page.getByRole('heading', { name: 'There is no search index yet.' })).toBeVisible();
        await shoot(page, name('6-index-missing'));
      });
    });
  }
}
