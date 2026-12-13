// The page's states, driven through a fake server: meta, search and the chat stream (spec §7.4).
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { App } from '../src/App';
import type { SearchResponse } from '../src/api/gen';
import { META, SEARCH } from './fixtures';

type Call = { path: string; body: Record<string, unknown> | undefined };
type Handler = (body: Record<string, unknown> | undefined, signal: AbortSignal | null) => Response;

const FIRST_ANSWER = [
  'Two quiet ones:',
  '### [Teacup Hill Inn](#anime-900001)',
  'Warm meals and kind neighbours.',
  '### [Lanterns over Mirefield](#anime-900002)',
  'Slow evenings by the water.',
].join('\n');

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
}

function sse(chunks: object[], { open = false, signal = null as AbortSignal | null } = {}): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(`data: ${JSON.stringify(chunk)}\n\n`));
      if (!open) {
        controller.enqueue(encoder.encode('data: [DONE]\n\n'));
        controller.close();
        return;
      }
      // Like a real response: the body fails when the request is aborted.
      signal?.addEventListener('abort', () => controller.error(new DOMException('Aborted', 'AbortError')));
    },
  });
  return new Response(body, {
    headers: { 'content-type': 'text/event-stream', 'x-vercel-ai-ui-message-stream': 'v1' },
  });
}

function answer(text: string, end: 'finish' | { error: string } | 'open' = 'finish'): object[] {
  const chunks: object[] = [{ type: 'start' }, { type: 'start-step' }, { type: 'text-start', id: 't1' }];
  for (const word of text.split(/(?<= )/)) chunks.push({ type: 'text-delta', id: 't1', delta: word });
  if (end === 'finish')
    chunks.push({ type: 'text-end', id: 't1' }, { type: 'finish-step' }, { type: 'finish' });
  else if (end !== 'open') chunks.push({ type: 'error', errorText: end.error });
  return chunks;
}

function fakeServer(routes: { meta?: Handler[]; search?: Handler[]; chat?: Handler[] } = {}): Call[] {
  const calls: Call[] = [];
  const next = (handlers: Handler[] | undefined, fallback: Handler): Handler => handlers?.shift() ?? fallback;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = typeof input === 'string' ? input : input instanceof URL ? input.pathname : input.url;
      const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined;
      calls.push({ path, body });
      const signal = init?.signal ?? null;
      if (path.endsWith('/api/meta')) return next(routes.meta, () => json(META))(body, signal);
      if (path.endsWith('/api/search')) return next(routes.search, () => json(SEARCH))(body, signal);
      return next(routes.chat, () => sse(answer(FIRST_ANSWER)))(body, signal);
    }),
  );
  return calls;
}

const chatCalls = (calls: Call[]) => calls.filter((call) => call.path.endsWith('/api/chat'));
const searchCalls = (calls: Call[]) => calls.filter((call) => call.path.endsWith('/api/search'));

async function searchFor(text: string) {
  await screen.findByText(/24 titles/);
  fireEvent.change(screen.getByLabelText('What do you feel like watching?'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
}

function panels() {
  return within(screen.getByRole('region', { name: /\d+ panels?/ })).getAllByRole('listitem');
}

beforeEach(() => {
  localStorage.clear();
  document.documentElement.dataset.theme = 'light';
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('the empty page invites a search', async () => {
  fakeServer();
  render(<App />);
  expect(screen.getByRole('heading', { level: 1, name: 'VIBE SEARCH' })).toBeTruthy();
  expect(await screen.findByRole('heading', { name: 'Describe a vibe.' })).toBeTruthy();
  expect(await screen.findByText(/24 titles/)).toBeTruthy();
});

test('a search draws ten panels, then the advisor picks two of them', async () => {
  const calls = fakeServer();
  render(<App />);
  await searchFor('  something cozy  ');

  expect(await screen.findByText('PICK · 01')).toBeTruthy();
  expect(screen.getByText('PICK · 02')).toBeTruthy();
  expect(panels()).toHaveLength(10);
  const [first, second, third] = panels();
  expect(within(first as HTMLElement).getByText('PICK')).toBeTruthy();
  expect(within(second as HTMLElement).getByText('PICK')).toBeTruthy();
  expect(within(third as HTMLElement).queryByText('PICK')).toBeNull();
  await waitFor(() =>
    expect(screen.getByRole('status').textContent).toBe('10 results. The advisor picked 2 titles.'),
  );
  expect(screen.getByText('8 questions left · a new search starts a new chat')).toBeTruthy();
  expect(screen.getByText('Cozy')).toBeTruthy();

  expect(searchCalls(calls)[0]?.body).toEqual({
    query: 'something cozy',
    popularity: 0,
    filters: { genres: [], year_from: null, year_to: null, min_score: null },
  });
  const chat = chatCalls(calls)[0]?.body;
  expect(chat?.uids).toEqual(SEARCH.results.map((result) => result.uid));
  expect(chat?.trigger).toBe('submit-message');
  expect(chat?.messages).toMatchObject([{ role: 'user', parts: [{ type: 'text', text: 'something cozy' }] }]);
});

test('a citation link moves focus to its panel', async () => {
  fakeServer();
  render(<App />);
  await searchFor('something cozy');
  const link = await screen.findByRole('link', { name: 'Lanterns over Mirefield' });
  fireEvent.click(link);
  expect(document.activeElement?.id).toBe('anime-900002');
});

test('a follow-up sends the whole conversation and counts down the questions', async () => {
  const calls = fakeServer({
    chat: [
      () => sse(answer(FIRST_ANSWER)),
      () => sse(answer('[Teacup Hill Inn](#anime-900001) is the shorter one.')),
    ],
  });
  render(<App />);
  await searchFor('something cozy');
  await screen.findByText('PICK · 01');

  fireEvent.change(screen.getByLabelText('Ask the advisor about these panels'), {
    target: { value: 'Which one is shorter?' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }));

  expect(await screen.findByText('is the shorter one.', { exact: false })).toBeTruthy();
  expect(screen.getByText('Which one is shorter?')).toBeTruthy();
  await waitFor(() =>
    expect(screen.getByRole('status').textContent).toBe('The advisor answered your question.'),
  );
  expect(screen.getByText('7 questions left · a new search starts a new chat')).toBeTruthy();
  // Only the first answer badges its picks.
  expect(screen.getAllByText(/^PICK · /)).toHaveLength(2);

  const followUp = chatCalls(calls)[1]?.body;
  expect(followUp?.uids).toEqual(SEARCH.results.map((result) => result.uid));
  expect((followUp?.messages as { role: string }[] | undefined)?.map((message) => message.role)).toEqual([
    'user',
    'assistant',
    'user',
  ]);
});

test('an advisor failure keeps the panels and offers a retry', async () => {
  const calls = fakeServer({
    chat: [
      () => sse(answer('Half an ', { error: 'upstream_rate_limited' })),
      () => sse(answer(FIRST_ANSWER)),
    ],
  });
  render(<App />);
  await searchFor('something cozy');

  const retry = await screen.findByRole('button', { name: 'Try again' });
  expect(screen.getAllByText(/OpenRouter is rate-limiting requests right now/).length).toBeGreaterThan(0);
  expect(panels()).toHaveLength(10);
  expect(screen.getByRole('status').textContent).toMatch(/^The advisor couldn't answer\./);

  fireEvent.click(retry);
  expect(await screen.findByText('PICK · 01')).toBeTruthy();
  const again = chatCalls(calls)[1]?.body;
  expect(again?.trigger).toBe('regenerate-message');
  expect((again?.messages as unknown[] | undefined)?.length).toBe(1);
});

test('stop keeps what arrived and offers a retry', async () => {
  fakeServer({ chat: [(_body, signal) => sse(answer('A slow and ', 'open'), { open: true, signal })] });
  render(<App />);
  await searchFor('something cozy');

  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }));
  expect((await screen.findAllByText('Stopped.')).length).toBeGreaterThan(0);
  expect(screen.getByText(/A slow and/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
  expect(screen.getByRole('status').textContent).toBe('Stopped.');
});

test('a missing index shows the command that builds it', async () => {
  fakeServer({
    search: [
      () => json({ detail: { code: 'index_missing', message: 'There is no search index yet.' } }, 503),
    ],
  });
  render(<App />);
  await searchFor('something cozy');
  expect(await screen.findByRole('heading', { name: 'There is no search index yet.' })).toBeTruthy();
  expect(screen.getByText('make ingest')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
});

test('a free model puts the privacy notice under the search box', async () => {
  fakeServer({ meta: [() => json({ ...META, models: { ...META.models, embedding: 'vendor/embed:free' } })] });
  render(<App />);
  const notice = await screen.findByText(/go to free AI models/);
  expect(notice.id).toBe('vs-query-notice');
  const box = screen.getByLabelText('What do you feel like watching?');
  expect(box.getAttribute('aria-describedby')).toBe('vs-query-help vs-query-notice');
});

test('without free models there is no privacy notice', async () => {
  fakeServer();
  render(<App />);
  await screen.findByText(/24 titles/);
  expect(screen.queryByText(/go to free AI models/)).toBeNull();
  const box = screen.getByLabelText('What do you feel like watching?');
  expect(box.getAttribute('aria-describedby')).toBe('vs-query-help');
});

// A cold start keeps /api/meta waiting for seconds, and a search may go out meanwhile (intent 0002).
test('the privacy notice shows until /api/meta rules free models out', async () => {
  fakeServer();
  render(<App />);
  expect(screen.getByText(/go to free AI models/)).toBeTruthy();
  await screen.findByText(/24 titles/);
  expect(screen.queryByText(/go to free AI models/)).toBeNull();
});

test('the privacy notice stays when /api/meta fails', async () => {
  fakeServer({ meta: [serverDown] });
  render(<App />);
  await screen.findByRole('heading', { name: 'The server is not answering.' });
  expect(screen.getByText(/go to free AI models/)).toBeTruthy();
});

// The demo's firewall answers its rate limit with a 429 of its own, not in the §6 shape (intent 0002):
// the body production sent on 2026-12-13.
const firewall429: Handler = () =>
  json({ error: { code: '429', message: 'Too Many Requests', id: 'fra1::example' } }, 429);

test("the firewall's rate limit on a search asks to wait a minute", async () => {
  fakeServer({ search: [firewall429] });
  render(<App />);
  await searchFor('something cozy');
  expect(await screen.findByRole('heading', { name: 'The search could not start.' })).toBeTruthy();
  expect(
    screen.getByText('Too many requests from this connection. Wait a minute, then try again.'),
  ).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
});

test("the firewall's rate limit on the advisor keeps the panels and asks to wait a minute", async () => {
  fakeServer({ chat: [firewall429] });
  render(<App />);
  await searchFor('something cozy');
  // Twice: in the advisor's balloon and in the status region.
  expect(await screen.findAllByText(/Too many requests from this connection/)).toHaveLength(2);
  expect(panels()).toHaveLength(10);
  expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
});

const serverDown: Handler = () => {
  throw new TypeError('Failed to fetch');
};

test('a page opened while the server is down offers to try again', async () => {
  fakeServer({ meta: [serverDown] });
  render(<App />);
  expect(await screen.findByRole('heading', { name: 'The server is not answering.' })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByRole('heading', { name: 'Describe a vibe.' })).toBeTruthy();
  expect(screen.getByText(/24 titles/)).toBeTruthy();
});

test('a search after a failed meta loads it again, so follow-ups can be asked', async () => {
  const calls = fakeServer({ meta: [serverDown] });
  render(<App />);
  await screen.findByRole('heading', { name: 'The server is not answering.' });
  fireEvent.change(screen.getByLabelText('What do you feel like watching?'), {
    target: { value: 'something cozy' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
  await screen.findByText('PICK · 01');
  expect(await screen.findByText('8 questions left · a new search starts a new chat')).toBeTruthy();
  expect(screen.getByText(/24 titles/)).toBeTruthy();
  expect(calls.filter((call) => call.path.endsWith('/api/meta'))).toHaveLength(2);
});

test('no results offers to clear the filters and search again', async () => {
  const empty: SearchResponse = { ...SEARCH, results: [], mood: 'neutral' };
  const calls = fakeServer({ search: [() => json(empty), () => json(SEARCH)] });
  render(<App />);
  await screen.findByText(/24 titles/);
  fireEvent.click(screen.getByRole('button', { name: 'Drama' }));
  await searchFor('something cozy');

  fireEvent.click(await screen.findByRole('button', { name: 'Clear filters' }));
  await screen.findByText('PICK · 01');
  expect(
    searchCalls(calls).map((call) => (call.body?.filters as { genres: string[] } | undefined)?.genres),
  ).toEqual([['Drama'], []]);
  expect(screen.getByRole('button', { name: 'Drama' }).getAttribute('aria-pressed')).toBe('false');
});

test('a query that is too short is not sent', async () => {
  const calls = fakeServer();
  render(<App />);
  await searchFor(' hi ');
  expect(screen.getByText('Describe the vibe in at least 3 characters.')).toBeTruthy();
  expect(searchCalls(calls)).toHaveLength(0);
});

test('an example fills the box without searching', async () => {
  const calls = fakeServer();
  render(<App />);
  await screen.findByText(/24 titles/);
  fireEvent.click(screen.getByRole('button', { name: 'Carefree fantasy adventure' }));
  expect((screen.getByLabelText('What do you feel like watching?') as HTMLTextAreaElement).value).toBe(
    'A carefree adventure in a colorful fantasy world, to dream a little',
  );
  expect(searchCalls(calls)).toHaveLength(0);
});

test('the theme toggle switches and remembers the theme', async () => {
  fakeServer();
  render(<App />);
  fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }));
  expect(document.documentElement.dataset.theme).toBe('dark');
  expect(localStorage.getItem('vs-theme')).toBe('dark');
  expect(screen.getByRole('button', { name: 'Switch to light theme' })).toBeTruthy();
});
