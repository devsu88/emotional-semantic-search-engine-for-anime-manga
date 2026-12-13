import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getMeta, search } from './api/client';
import type { MetaResponse, SearchResponse } from './api/gen';
import { AdvisorAnswer, type AnswerState } from './components/AdvisorBalloon';
import { Examples } from './components/Examples';
import { AskForm, type FollowUp, FollowUps } from './components/FollowUps';
import { Header } from './components/Header';
import { Options } from './components/Options';
import { PanelGrid } from './components/PanelGrid';
import { SearchForm } from './components/SearchForm';
import { EmptyPanel, NoResultsPanel, SearchingPanel, TroublePanel } from './components/StatePanel';
import { type Advisor, type Exchange, exchanges, useAdvisor } from './lib/advisor';
import { picksOf } from './lib/citations';
import { advisorProblem, indexProblem, type Problem, searchProblem } from './lib/errors';
import { plural } from './lib/format';
import { usesFreeModels } from './lib/models';
import {
  DEFAULT_OPTIONS,
  filterCount,
  optionsProblem,
  type SearchOptions,
  toSearchRequest,
  withoutFilters,
} from './lib/options';
import { useTheme } from './lib/theme';

type Page =
  | { kind: 'empty' }
  | { kind: 'searching' }
  | { kind: 'results'; query: string; options: SearchOptions; response: SearchResponse }
  | { kind: 'failed'; problem: Problem; retry: (() => void) | null };

type MetaState = { meta: MetaResponse | null; problem: Problem | null };

/** /api/meta, loaded with the page; `reload` asks again, for instance once the server is up. */
function useMeta(): MetaState & { reload: () => void } {
  const [state, setState] = useState<MetaState>({ meta: null, problem: null });
  const pending = useRef<AbortController | null>(null);
  const reload = useCallback(() => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    getMeta(controller.signal).then(
      (meta) => setState({ meta, problem: null }),
      (error: unknown) => {
        if (!controller.signal.aborted) setState({ meta: null, problem: searchProblem(error) });
      },
    );
  }, []);
  useEffect(() => {
    reload();
    return () => pending.current?.abort();
  }, [reload]);
  return { ...state, reload };
}

const busy = (advisor: Advisor) => advisor.status === 'submitted' || advisor.status === 'streaming';

/** Where an answer stands: only the last one can still be arriving, failed or stopped. */
function answerState(exchange: Exchange | undefined, last: boolean, advisor: Advisor): AnswerState {
  const text = exchange?.answer ?? '';
  if (!last) return { kind: 'done', text, stopped: false };
  if (busy(advisor)) return text === '' ? { kind: 'waiting' } : { kind: 'streaming', text };
  if (advisor.status === 'error' && advisor.error)
    return { kind: 'failed', problem: advisorProblem(advisor.error) };
  if (!exchange) return { kind: 'waiting' };
  return { kind: 'done', text, stopped: advisor.stopped };
}

/** What the status region announces (spec §7.5). The streaming text itself is not announced. */
function announcement(page: Page, advisor: Advisor, picks: number): string {
  switch (page.kind) {
    case 'empty':
      return '';
    case 'searching':
      return 'Searching…';
    case 'failed':
      return `${page.problem.title} ${page.problem.detail}`;
    case 'results': {
      const count = page.response.results.length;
      if (count === 0) return 'No titles match these filters.';
      const found = `${plural(count, 'result', 'results')}.`;
      const turns = exchanges(advisor.messages);
      const followUp = turns.length > 1;
      if (busy(advisor)) return followUp ? 'The advisor is answering…' : `${found} The advisor is answering…`;
      if (advisor.status === 'error' && advisor.error) {
        const problem = advisorProblem(advisor.error);
        return `${problem.title} ${problem.detail}`;
      }
      if (advisor.stopped) return 'Stopped.';
      if (followUp) return 'The advisor answered your question.';
      if (turns[0]?.answer) return `${found} The advisor picked ${plural(picks, 'title', 'titles')}.`;
      return found;
    }
  }
}

export function App() {
  const { meta, problem: metaProblem, reload: reloadMeta } = useMeta();
  const [theme, toggleTheme] = useTheme();
  const [query, setQuery] = useState('');
  const [queryError, setQueryError] = useState<string | null>(null);
  const [options, setOptions] = useState<SearchOptions>(DEFAULT_OPTIONS);
  const [optionsError, setOptionsError] = useState<string | null>(null);
  const [page, setPage] = useState<Page>({ kind: 'empty' });
  const advisor = useAdvisor();
  const pending = useRef<AbortController | null>(null);
  const queryBox = useRef<HTMLTextAreaElement>(null);

  const runSearch = async (text: string, chosen: SearchOptions) => {
    const trimmed = text.trim();
    const shortest = meta?.limits.query[0] ?? 1;
    if (trimmed.length < shortest) {
      setQueryError(`Describe the vibe in at least ${plural(shortest, 'character', 'characters')}.`);
      queryBox.current?.focus();
      return;
    }
    const problem = optionsProblem(chosen);
    setQueryError(null);
    setOptionsError(problem);
    if (problem) return;

    // A new search stops the answer that is streaming and starts a new conversation (spec §7.5).
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    advisor.clear();
    setPage({ kind: 'searching' });
    try {
      const response = await search(toSearchRequest(trimmed, chosen), controller.signal);
      setPage({ kind: 'results', query: trimmed, options: chosen, response });
      // The server answers now: if /api/meta failed while it was starting, ask again.
      if (!meta) reloadMeta();
      if (response.results.length > 0) {
        advisor.start(
          trimmed,
          response.results.map((result) => result.uid),
        );
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      const failure = searchProblem(error);
      setPage({
        kind: 'failed',
        problem: failure,
        retry: failure.retry ? () => void runSearch(text, chosen) : null,
      });
    }
  };

  const pickExample = (example: string) => {
    setQuery(example);
    setQueryError(null);
    queryBox.current?.focus();
  };

  const results = page.kind === 'results' ? page.response.results : [];
  const ranks = useMemo(() => new Map(results.map((result) => [result.uid, result.rank])), [results]);
  const turns = exchanges(advisor.messages);
  const picks = turns[0] ? picksOf(turns[0].answer, ranks) : [];
  const mood = page.kind === 'results' && results.length > 0 ? page.response.mood : null;

  let content: ReactNode;
  if (page.kind === 'searching') {
    content = <SearchingPanel titles={meta?.titles ?? null} />;
  } else if (page.kind === 'failed') {
    content = <TroublePanel problem={page.problem} onRetry={page.retry} heading />;
  } else if (page.kind === 'results' && results.length === 0) {
    const shown = page;
    const clear = () => {
      const cleared = withoutFilters(shown.options);
      setOptions(cleared);
      void runSearch(shown.query, cleared);
    };
    content = <NoResultsPanel onClearFilters={filterCount(shown.options) > 0 ? clear : null} />;
  } else if (page.kind === 'results') {
    const states = turns.map((turn, index) => answerState(turn, index === turns.length - 1, advisor));
    const followUps: FollowUp[] = turns.slice(1).map((turn, index) => ({
      key: turn.key,
      question: turn.question,
      state: states[index + 1] ?? { kind: 'waiting' },
    }));
    const last = states.at(-1);
    const canAsk = advisor.status === 'ready' && last?.kind === 'done' && last.text !== '';
    content = (
      <>
        <section aria-labelledby="vs-advisor">
          <h2 id="vs-advisor" className="sr-only">
            The advisor's answer
          </h2>
          <AdvisorAnswer
            state={states[0] ?? answerState(undefined, true, advisor)}
            first
            ranks={ranks}
            onStop={advisor.stop}
            onRetry={advisor.retry}
          />
        </section>
        <PanelGrid response={page.response} picks={new Set(picks)} />
        <FollowUps followUps={followUps} ranks={ranks} onStop={advisor.stop} onRetry={advisor.retry} />
        <AskForm
          left={meta ? meta.limits.followups - followUps.length : null}
          maxLength={meta?.limits.message}
          disabled={!canAsk}
          onAsk={advisor.ask}
        />
      </>
    );
  } else {
    const problem = metaProblem ?? (meta ? indexProblem(meta.index.status) : null);
    const retry = metaProblem?.retry ? reloadMeta : null;
    content = problem ? <TroublePanel problem={problem} onRetry={retry} heading /> : <EmptyPanel />;
  }

  return (
    <div data-mood={mood ?? 'neutral'} className="min-h-screen">
      <Header meta={meta} mood={mood} theme={theme} onToggleTheme={toggleTheme} />
      <main className="mx-auto grid max-w-[1440px] items-start gap-5 px-4 pt-[18px] pb-6 md:gap-7 md:px-8 md:pt-7 md:pb-9 lg:grid-cols-[minmax(320px,380px)_minmax(0,1fr)]">
        <aside aria-label="Search" className="flex min-w-0 flex-col gap-5 md:gap-6">
          <SearchForm
            query={query}
            onQueryChange={setQuery}
            onSearch={() => void runSearch(query, options)}
            limits={meta?.limits.query ?? null}
            error={queryError}
            inputRef={queryBox}
            // Until /api/meta says otherwise, assume free models: a search can go out before a cold
            // start answers it, and the notice must come first (intent 0002).
            freeModels={meta ? usesFreeModels(meta.models) : true}
          />
          <Examples onPick={pickExample} />
          <Options meta={meta} options={options} onChange={setOptions} error={optionsError} />
        </aside>
        <section aria-label="Results page" className="@container relative flex min-w-0 flex-col gap-[22px]">
          <p role="status" className="sr-only">
            {announcement(page, advisor, picks.length)}
          </p>
          {content}
        </section>
      </main>
      <footer className="mx-auto max-w-[1440px] px-4 pb-7 font-mono text-[12px] text-muted leading-[1.6] md:px-8">
        {meta
          ? `Data: ${meta.snapshot ?? 'none yet'} · Advisor: ${meta.models.chat} · Search: ${meta.models.embedding}`
          : 'Data: MyAnimeList via Kaggle · Models via OpenRouter'}
      </footer>
    </div>
  );
}
