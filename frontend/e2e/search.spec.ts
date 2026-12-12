// The flows of spec §10.3 on the real app in offline mode: search, the streamed answer, PICK stamps,
// follow-ups up to the limit, Stop and Try again, filters, the popularity slider and the failures.
import {
  answered,
  answers,
  BROKEN_POSTER,
  COZY,
  expect,
  firstAnswer,
  openApp,
  panels,
  RATE_LIMITED_STREAM,
  requests,
  search,
  searchButton,
  status,
  test,
} from './fixtures';

const FOLLOW_UPS = [
  'Which of the two is better for a quiet evening?',
  'Quale dei due è più adatto a una serata tranquilla?',
  'Is either of them short enough for one weekend?',
  'Which one has the best food scenes?',
  'Is there anything sad in them?',
  'Which one would a ten-year-old enjoy?',
  'Do I need to know anything before starting?',
  'One last question: which should I start with?',
];

test('a search draws ten panels in rank order, then the advisor picks two of them', async ({ page }) => {
  const searches = requests(page, '/api/search');
  const chats = requests(page, '/api/chat');
  await openApp(page);
  const column = page.getByRole('complementary', { name: 'Search' });
  const before = await column.boundingBox();

  await search(page, `  ${COZY}  `);
  await expect(panels(page)).toHaveCount(10);
  await answered(page);
  await expect(status(page)).toHaveText('10 results. The advisor picked 2 titles.');
  // NFR-7: arriving panels do not move the search column.
  expect(await column.boundingBox()).toEqual(before);

  // FR-2 and FR-3: rank order, and everything a panel shows.
  const titles = await panels(page).getByRole('heading', { level: 3 }).allTextContents();
  // Screen readers hear the PICK stamp in the title.
  expect(titles.slice(0, 3)).toEqual([
    "Teacup Hill Inn — the advisor's pick",
    "Seasons at Komorebi Farm — the advisor's pick",
    'Letters to the Lighthouse Keeper',
  ]);
  const first = page.locator('#anime-900016');
  await expect(first).toContainText('2016 · 12 eps · ★ 8.01 · #2,780 popular');
  await expect(first).toContainText('Slice of Life · Comedy');
  const mal = first.getByRole('link', { name: 'Teacup Hill Inn on MyAnimeList (opens in a new tab)' });
  await expect(mal).toHaveAttribute('href', 'https://myanimelist.net/anime/900016');
  await expect(mal).toHaveAttribute('target', '_blank');
  await expect(first.locator('img')).toHaveAttribute('alt', '');
  await expect
    .poll(() => first.locator('img').evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0);
  // A poster that fails to load leaves the drawn placeholder.
  await page.locator(`#anime-${BROKEN_POSTER}`).scrollIntoViewIfNeeded();
  await expect(page.locator(`#anime-${BROKEN_POSTER} img`)).toHaveCount(0);

  // FR-7: the first link to each title puts a PICK stamp on its panel and a badge in the balloon.
  await expect(firstAnswer(page).getByText(/^PICK · \d\d$/)).toHaveText(['PICK · 01', 'PICK · 02']);
  await expect(first).toContainText("the advisor's pick");
  await expect(page.locator('#anime-900017')).toContainText("the advisor's pick");
  await expect(page.locator('#anime-900007')).not.toContainText("the advisor's pick");

  // FR-9: the mood names itself and colours the page.
  await expect(page.getByRole('banner')).toContainText('Cozy');
  await expect(page.locator('[data-mood]')).toHaveAttribute('data-mood', 'cozy');

  // A citation scrolls to its panel and moves focus there.
  await firstAnswer(page).getByRole('link', { name: 'Seasons at Komorebi Farm', exact: true }).click();
  await expect(page.locator('#anime-900017')).toBeFocused();

  expect(searches).toHaveLength(1);
  expect(searches[0]?.postDataJSON()).toMatchObject({ query: COZY, popularity: 0 });
  expect(chats).toHaveLength(1);
  expect(chats[0]?.postDataJSON()).toMatchObject({
    trigger: 'submit-message',
    uids: [900016, 900017, 900007, 900020, 900001, 900005, 900012, 900002, 900004, 900013],
  });
});

test('follow-ups go up to the limit, and a new search starts a new conversation', async ({ page }) => {
  const chats = requests(page, '/api/chat');
  await openApp(page);
  await search(page);
  await answered(page);
  await expect(page.getByText('8 questions left · a new search starts a new chat')).toBeVisible();

  const ask = page.getByLabel('Ask the advisor about these panels');
  for (const [index, question] of FOLLOW_UPS.entries()) {
    await ask.fill(question);
    await page.getByRole('button', { name: 'Ask', exact: true }).click();
    await expect(answers(page)).toHaveCount(index + 2);
    const answer = answers(page).last();
    await expect(answer).toHaveAttribute('aria-busy', 'false');
    // Answers follow the language of the question.
    await expect(answer).toContainText(index === 1 ? 'In modalità offline' : 'In offline mode');
    await expect(page.getByText(question, { exact: true })).toBeVisible();
  }
  await expect(status(page)).toHaveText('The advisor answered your question.');
  await expect(page.getByText('No questions left · a new search starts a new chat')).toBeVisible();
  await expect(ask).toHaveCount(0);
  // Only the first answer stamps its picks.
  await expect(page.getByText(/^PICK · \d\d$/)).toHaveCount(2);

  expect(chats).toHaveLength(9);
  const last = chats[8]?.postDataJSON() as { messages: { role: string }[] };
  expect(last.messages).toHaveLength(17);

  await searchButton(page).click();
  await answered(page);
  await expect(answers(page)).toHaveCount(1);
  await expect(page.getByText('8 questions left · a new search starts a new chat')).toBeVisible();
  expect((chats[9]?.postDataJSON() as { messages: unknown[] } | undefined)?.messages).toHaveLength(1);
});

test('Stop keeps what arrived, and Try again answers without searching again', async ({ page }) => {
  const searches = requests(page, '/api/search');
  const chats = requests(page, '/api/chat');
  await openApp(page);
  await search(page);

  await expect(firstAnswer(page)).toContainText('Teacup');
  await firstAnswer(page).getByRole('button', { name: 'Stop' }).click();
  await expect(status(page)).toHaveText('Stopped.');
  await expect(firstAnswer(page).getByText('Stopped.', { exact: true })).toBeVisible();
  // What arrived stays; the rest never comes.
  await expect(firstAnswer(page)).toContainText('Teacup');
  await expect(firstAnswer(page)).not.toContainText('Offline mode: this answer is scripted');

  await firstAnswer(page).getByRole('button', { name: 'Try again' }).click();
  await answered(page);
  await expect(firstAnswer(page)).toContainText('Offline mode: this answer is scripted');
  expect(searches).toHaveLength(1);
  expect(chats.map((chat) => (chat.postDataJSON() as { trigger: string }).trigger)).toEqual([
    'submit-message',
    'regenerate-message',
  ]);
});

test('a rate-limited advisor keeps the panels and offers a retry', async ({ page }) => {
  const searches = requests(page, '/api/search');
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

  await expect(firstAnswer(page)).toContainText('OpenRouter is rate-limiting requests right now.');
  await expect(status(page)).toHaveText(/^The advisor couldn't answer\./);
  await expect(panels(page)).toHaveCount(10);

  await firstAnswer(page).getByRole('button', { name: 'Try again' }).click();
  await answered(page);
  await expect(page.getByText(/^PICK · \d\d$/)).toHaveCount(2);
  expect(searches).toHaveLength(1);
});

test('filters narrow the search, and every panel matches them', async ({ page }) => {
  const searches = requests(page, '/api/search');
  await openApp(page);
  await page.getByRole('button', { name: 'Drama', exact: true }).click();
  await page.getByLabel('From year').fill('2005');
  const minScore = page.getByRole('slider', { name: 'Minimum score' });
  await minScore.focus();
  for (let step = 0; step < 16; step += 1) await page.keyboard.press('ArrowRight');
  await expect(minScore).toHaveAttribute('aria-valuetext', 'at least 8.0');

  await search(page);
  await expect(page.getByRole('heading', { name: '3 panels' })).toBeVisible();
  await answered(page, 3);
  for (const panel of await panels(page).all()) {
    const [facts, genres] = await panel.locator('p').allTextContents();
    const [year, , score] = (facts ?? '').split(' · ');
    expect(Number(year)).toBeGreaterThanOrEqual(2005);
    expect(Number(score?.replace('★ ', ''))).toBeGreaterThanOrEqual(8);
    expect(genres?.split(' · ')).toContain('Drama');
  }
  expect(searches[0]?.postDataJSON()).toMatchObject({
    filters: { genres: ['Drama'], year_from: 2005, year_to: null, min_score: 8 },
  });
});

test('the popularity slider changes the order of the next search', async ({ page }) => {
  const searches = requests(page, '/api/search');
  await openApp(page);
  const slider = page.getByRole('slider', { name: 'Popularity' });
  await slider.focus();
  await page.keyboard.press('End');
  await expect(slider).toHaveAttribute('aria-valuetext', '+1.00 · leaning mainstream');
  await search(page);
  await expect(panels(page).first().getByRole('heading')).toHaveText(/^Skybreaker Legend/);
  await expect(
    page.getByText('Order: vibe match · score · popularity (+1.00 · leaning mainstream)'),
  ).toBeVisible();

  // Options apply to the next search, not to the page on screen.
  await slider.focus();
  await page.keyboard.press('Home');
  await expect(slider).toHaveAttribute('aria-valuetext', '−1.00 · hidden gems');
  expect(searches).toHaveLength(1);
  await expect(panels(page).first().getByRole('heading')).toHaveText(/^Skybreaker Legend/);

  await searchButton(page).click();
  const first = panels(page).first();
  await expect(first.getByRole('heading')).toHaveText(/^Night Bakery Kuma/);
  // Missing values show as "—", and a missing poster as the drawn placeholder (FR-3).
  await expect(first).toContainText('— · — eps · ★ —');
  await expect(first.locator('img')).toHaveCount(0);
  expect(searches.map((request) => (request.postDataJSON() as { popularity: number }).popularity)).toEqual([
    1, -1,
  ]);
});

test('no results offers to clear the filters and search again', async ({ page }) => {
  await openApp(page);
  await page.getByRole('button', { name: 'Romance', exact: true }).click();
  await page.getByRole('button', { name: 'All 26 genres…' }).click();
  const dialog = page.getByRole('dialog', { name: 'All genres' });
  await dialog.getByRole('button', { name: 'Sports 1', exact: true }).click();
  await dialog.getByRole('button', { name: 'Done' }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('button', { name: 'Sports', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );

  await search(page);
  await expect(page.getByRole('heading', { name: 'No titles match these filters.' })).toBeVisible();
  await expect(status(page)).toHaveText('No titles match these filters.');
  await page.getByRole('button', { name: 'Clear filters' }).click();
  await expect(panels(page)).toHaveCount(10);
  await expect(page.getByRole('button', { name: 'Romance', exact: true })).toHaveAttribute(
    'aria-pressed',
    'false',
  );
  await expect(page.getByRole('button', { name: 'Sports', exact: true })).toHaveCount(0);
});

test('a query that is too short is not sent', async ({ page }) => {
  const searches = requests(page, '/api/search');
  await openApp(page);
  await search(page, '  hi  ');
  await expect(page.getByText('Describe the vibe in at least 3 characters.')).toBeVisible();
  await expect(page.getByLabel('What do you feel like watching?')).toBeFocused();
  expect(searches).toHaveLength(0);
});

test('a missing index shows the command that builds it', async ({ page }) => {
  await page.route('**/api/search', (route) =>
    route.fulfill({
      status: 503,
      json: {
        detail: {
          code: 'index_missing',
          message: 'There is no search index yet. Build it with: make ingest, then restart the server.',
        },
      },
    }),
  );
  await openApp(page);
  await search(page);
  await expect(page.getByRole('heading', { name: 'There is no search index yet.' })).toBeVisible();
  await expect(page.getByText('make ingest', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Try again' })).toHaveCount(0);
});

test('the page says at once when the server has no index', async ({ page }) => {
  await page.route('**/api/meta', async (route) => {
    const response = await route.fetch();
    const meta = await response.json();
    await route.fulfill({
      response,
      json: {
        ...meta,
        titles: 0,
        genres: [],
        years: null,
        snapshot: null,
        index: { status: 'missing', built_at: null, partial: false },
      },
    });
  });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'There is no search index yet.' })).toBeVisible();
  await expect(page.getByText('make ingest', { exact: true })).toBeVisible();
});

test('a rate-limited search says when to try again, and Try again searches', async ({ page }) => {
  await page.route(
    '**/api/search',
    (route) =>
      route.fulfill({
        status: 429,
        headers: { 'retry-after': '20' },
        json: {
          detail: {
            code: 'upstream_rate_limited',
            message: 'The embedding provider is rate-limiting requests.',
          },
        },
      }),
    { times: 1 },
  );
  await openApp(page);
  await search(page);
  await expect(page.getByRole('heading', { name: 'The search could not start.' })).toBeVisible();
  await expect(
    page.getByText('OpenRouter is rate-limiting requests right now. Try again in 20 seconds.', {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(panels(page)).toHaveCount(10);
  await answered(page);
});
