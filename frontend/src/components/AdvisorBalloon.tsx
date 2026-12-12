import type { ReactNode } from 'react';
import type { Problem } from '../lib/errors';
import { Markdown } from './Markdown';
import { BalloonTail } from './Sfx';
import { TroublePanel } from './StatePanel';

/** Where one answer of the advisor stands. */
export type AnswerState =
  | { kind: 'waiting' }
  | { kind: 'streaming'; text: string }
  | { kind: 'done'; text: string; stopped: boolean }
  | { kind: 'failed'; problem: Problem };

const QUIET_BUTTON =
  'min-h-11 border-2 border-ink bg-paper px-4 font-bold text-[15px] text-ink active:translate-x-px active:translate-y-px';

function Balloon({ children, first }: { children: ReactNode; first: boolean }) {
  return (
    <div className={`relative mb-[30px] ${first ? '' : 'max-w-[660px] self-start'}`}>
      <div
        className={`border-3 border-ink bg-panel ${
          first
            ? 'rounded-[24px] px-[18px] pt-4 pb-[18px] shadow-ink-5 md:rounded-[30px] md:px-7 md:pt-[22px] md:pb-6 md:shadow-ink-6'
            : 'rounded-[22px] px-[18px] py-3.5 shadow-ink-4 md:rounded-[26px] md:px-[22px] md:py-4 md:shadow-ink-5'
        }`}
      >
        {children}
      </div>
      <BalloonTail className={`-bottom-[37px] ${first ? 'left-10 md:left-16' : 'left-8 md:left-12'}`} />
    </div>
  );
}

type Props = {
  state: AnswerState;
  /** The first answer: the ADVISOR label and the PICK badges. */
  first: boolean;
  ranks: ReadonlyMap<number, number>;
  onStop: () => void;
  onRetry: () => void;
};

export function AdvisorAnswer({ state, first, ranks, onStop, onRetry }: Props) {
  if (state.kind === 'failed') {
    return (
      <TroublePanel problem={state.problem} onRetry={state.problem.retry ? onRetry : null} heading={false} />
    );
  }
  const busy = state.kind === 'waiting' || state.kind === 'streaming';
  const text = state.kind === 'waiting' ? '' : state.text;
  const stopped = state.kind === 'done' && state.stopped;
  return (
    <Balloon first={first}>
      {first && (
        <span className="mb-2.5 inline-block bg-ink px-[7px] py-[3px] font-mono font-semibold text-[11px] text-panel tracking-[0.14em] md:mb-3 md:px-2 md:py-1 md:text-[12px]">
          ADVISOR
        </span>
      )}
      {stopped && text === '' ? (
        <p className="text-[17px]">You stopped the advisor before it answered.</p>
      ) : (
        <div className="vs-answer" aria-busy={busy}>
          <Markdown text={text} streaming={busy} ranks={ranks} badges={first} />
        </div>
      )}
      {busy && (
        <button type="button" onClick={onStop} className={`mt-3.5 ${QUIET_BUTTON}`}>
          Stop
        </button>
      )}
      {stopped && (
        <p className="mt-3 flex flex-wrap items-center gap-3 text-[14px] text-muted">
          {text !== '' && <span>Stopped.</span>}
          <button type="button" onClick={onRetry} className={QUIET_BUTTON}>
            Try again
          </button>
        </p>
      )}
    </Balloon>
  );
}
