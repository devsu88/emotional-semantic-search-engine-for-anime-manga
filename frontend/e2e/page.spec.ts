// The page itself: themes, the keyboard path, reduced motion and the font budget (spec §10.3).
import type { Locator } from '@playwright/test';
import {
  answered,
  COZY,
  expect,
  firstAnswer,
  hold,
  openApp,
  panels,
  queryBox,
  runningAnimations,
  search,
  searchButton,
  test,
} from './fixtures';

async function expectFocusRing(element: Locator): Promise<void> {
  await expect(element).toBeFocused();
  await expect(element).toHaveCSS('outline-style', 'solid');
  await expect(element).toHaveCSS('outline-width', '3px');
}

test.describe('with a dark system theme', () => {
  test.use({ colorScheme: 'dark' });

  test('the page follows the system theme', async ({ page }) => {
    await openApp(page);
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await expect(page.locator('html')).toHaveCSS('background-color', 'rgb(23, 21, 28)');
  });
});

test('the theme toggle overrides the system theme and is remembered', async ({ page }) => {
  await openApp(page);
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await expect(page.locator('html')).toHaveCSS('background-color', 'rgb(243, 236, 223)');
  await page.getByRole('button', { name: 'Switch to dark theme' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');

  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByRole('button', { name: 'Switch to light theme' })).toBeVisible();
});

test('the whole search works from the keyboard', async ({ page }) => {
  await openApp(page);
  // Tab order follows the page, and every stop shows the focus ring.
  const stops = [
    page.getByRole('button', { name: 'Switch to dark theme' }),
    queryBox(page),
    searchButton(page),
    page.getByRole('button', { name: 'Epic, inspiring, a huge emotional charge' }),
  ];
  for (const stop of stops) {
    await page.keyboard.press('Tab');
    await expectFocusRing(stop);
  }
  for (let example = 1; example < 8; example += 1) await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expectFocusRing(page.getByRole('button', { name: 'Drama', exact: true }));

  // Space presses a genre stamp; the genre dialog opens with Enter and closes with Escape.
  await page.keyboard.press('Space');
  await expect(page.getByRole('button', { name: 'Drama', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.keyboard.press('Space');
  const all = page.getByRole('button', { name: 'All 26 genres…' });
  await all.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'All genres' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Drama 9', exact: true })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(all).toBeFocused();

  // Ctrl+Enter searches from the query box (⌘+Enter on a Mac).
  await queryBox(page).focus();
  await page.keyboard.type(COZY);
  await page.keyboard.press('Control+Enter');
  await answered(page);

  // A citation link works from the keyboard and moves focus to its panel.
  await firstAnswer(page).getByRole('link', { name: 'Teacup Hill Inn', exact: true }).focus();
  await page.keyboard.press('Enter');
  await expectFocusRing(page.locator('#anime-900016'));

  // Follow-ups too: Enter sends the question.
  const ask = page.getByLabel('Ask the advisor about these panels');
  await ask.focus();
  await page.keyboard.type('Which one is shorter?');
  await page.keyboard.press('Enter');
  await expect(page.getByText('7 questions left · a new search starts a new chat')).toBeVisible();
  await expect(page.getByText('Which one is shorter?', { exact: true })).toBeVisible();
});

test.describe('with reduced motion', () => {
  test.use({ reducedMotion: 'reduce' });

  test('nothing moves while searching, as the panels arrive or as the answer streams', async ({ page }) => {
    await openApp(page);
    const release = await hold(page, '/api/search');
    await search(page);
    await expect(page.getByText('Searching 24 titles…')).toBeVisible();
    expect(await runningAnimations(page)).toBe(0);
    release();
    await expect(panels(page)).toHaveCount(10);
    await expect(firstAnswer(page).getByRole('button', { name: 'Stop' })).toBeVisible();
    expect(await runningAnimations(page)).toBe(0);
    await answered(page);
    expect(await runningAnimations(page)).toBe(0);
  });
});

test('without reduced motion the searching page does move', async ({ page }) => {
  await openApp(page);
  const release = await hold(page, '/api/search');
  await search(page);
  await expect(page.getByText('Searching 24 titles…')).toBeVisible();
  expect(await runningAnimations(page)).toBeGreaterThan(0);
  release();
  await answered(page);
});

test('the fonts of a full page stay within 250 KB', async ({ page }) => {
  await openApp(page);
  await search(page);
  await answered(page);
  await page.getByRole('button', { name: 'Switch to dark theme' }).click();
  await page.evaluate(() => document.fonts.ready);
  const fonts = await page.evaluate(() =>
    performance
      .getEntriesByType('resource')
      .filter((entry) => entry.name.endsWith('.woff2'))
      .map((entry) => ({
        file: new URL(entry.name).pathname,
        bytes: (entry as PerformanceResourceTiming).encodedBodySize,
      })),
  );
  const total = fonts.reduce((sum, font) => sum + font.bytes, 0);
  test.info().annotations.push({
    type: 'fonts',
    description: `${fonts.length} files, ${(total / 1024).toFixed(1)} KB`,
  });
  expect(fonts.length).toBeGreaterThan(0);
  expect(total).toBeLessThanOrEqual(250 * 1024);
});
