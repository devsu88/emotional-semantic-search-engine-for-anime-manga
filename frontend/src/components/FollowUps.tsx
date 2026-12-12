import { type FormEvent, useState } from 'react';
import { plural } from '../lib/format';
import { AdvisorAnswer, type AnswerState } from './AdvisorBalloon';

export type FollowUp = { key: string; question: string; state: AnswerState };

type Props = {
  followUps: readonly FollowUp[];
  ranks: ReadonlyMap<number, number>;
  onStop: () => void;
  onRetry: () => void;
};

/** The reader's questions in caption boxes, the advisor's answers in balloons, newest last. */
export function FollowUps({ followUps, ranks, onStop, onRetry }: Props) {
  if (followUps.length === 0) return null;
  return (
    <section aria-labelledby="vs-follow-ups" className="flex flex-col gap-3.5 md:gap-[18px]">
      <h2 id="vs-follow-ups" className="sr-only">
        Follow-up questions
      </h2>
      {followUps.map((followUp) => (
        <div key={followUp.key} className="flex flex-col gap-3.5 md:gap-[18px]">
          <div className="max-w-[300px] self-end border-3 border-ink bg-accent px-3.5 py-2.5 text-on-accent shadow-ink-3 md:max-w-[520px] md:px-4 md:py-3 md:shadow-ink-4">
            <span className="mb-0.5 block font-mono font-semibold text-[11px] tracking-[0.14em] md:mb-1 md:text-[12px]">
              YOU
            </span>
            <p className="text-[16px] italic [overflow-wrap:anywhere] md:text-[17px]">{followUp.question}</p>
          </div>
          <AdvisorAnswer
            state={followUp.state}
            first={false}
            ranks={ranks}
            onStop={onStop}
            onRetry={onRetry}
          />
        </div>
      ))}
    </section>
  );
}

type AskProps = {
  /** Questions left for these panels (spec FR-8); null while /api/meta has not answered. */
  left: number | null;
  maxLength: number | undefined;
  /** An answer is on its way, or the last one needs a retry first. */
  disabled: boolean;
  onAsk: (question: string) => void;
};

export function AskForm({ left, maxLength, disabled, onAsk }: AskProps) {
  const [question, setQuestion] = useState('');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = question.trim();
    if (disabled || text === '') return;
    onAsk(text);
    setQuestion('');
  };
  if (left !== null && left <= 0) {
    return (
      <p className="border-ink border-t-3 border-dashed pt-[18px] font-mono text-[13px] text-muted">
        No questions left · a new search starts a new chat
      </p>
    );
  }
  return (
    <form
      onSubmit={submit}
      className="flex flex-wrap items-stretch gap-2.5 border-ink border-t-3 border-dashed pt-3.5 md:gap-3 md:pt-[18px]"
    >
      <label htmlFor="vs-ask" className="sr-only">
        Ask the advisor about these panels
      </label>
      <input
        id="vs-ask"
        type="text"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        maxLength={maxLength}
        placeholder="Ask about these panels…"
        className="min-h-[50px] min-w-0 flex-[1_1_220px] rounded-none border-3 border-ink bg-panel px-3 py-2.5 font-medium text-[16px] text-ink md:min-h-[52px] md:px-4 md:py-3 md:text-[17px] md:shadow-ink-4"
      />
      <button
        type="submit"
        disabled={disabled}
        className="min-h-[50px] border-3 border-ink bg-ink px-4 font-display text-[16px] text-panel shadow-action-4 disabled:cursor-not-allowed disabled:opacity-60 md:min-h-[52px] md:px-6 md:text-[17px]"
      >
        Ask
      </button>
      <p className="basis-full font-mono text-[12px] text-muted md:text-[13px]">
        {left === null ? 'A' : `${plural(left, 'question', 'questions')} left · a`} new search starts a new
        chat
      </p>
    </form>
  );
}
