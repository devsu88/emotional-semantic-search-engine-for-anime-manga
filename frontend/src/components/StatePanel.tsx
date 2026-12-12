// The page's big panels for the states without results (spec §7.4).
import type { ReactNode } from 'react';
import type { Problem } from '../lib/errors';
import { formatCount } from '../lib/format';
import { SOUNDS } from '../lib/mood';
import { ConcentrationLines, Sfx } from './Sfx';

const BOX = 'border-3 border-ink bg-panel shadow-ink-5';
const ACTION =
  'min-h-12 shrink-0 border-3 border-ink bg-vermilion px-[22px] font-display text-[17px] text-on-action shadow-ink-4 active:translate-x-0.5 active:translate-y-0.5 active:shadow-ink-2';

function QuietPanel({ children }: { children: ReactNode }) {
  return (
    <div className="tone relative grid min-h-[380px] place-items-center overflow-hidden border-3 border-ink bg-panel shadow-ink-6 md:min-h-[600px]">
      <Sfx className="absolute top-6 right-5 rotate-[8deg] text-[64px] text-accent [-webkit-text-stroke:var(--vs-sfx-stroke)] md:top-[30px] md:right-10 md:text-[104px]">
        {SOUNDS.empty}
      </Sfx>
      <div className={`relative m-5 max-w-[520px] px-6 py-6 text-center md:m-6 md:px-[34px] md:py-7 ${BOX}`}>
        {children}
      </div>
    </div>
  );
}

export function EmptyPanel() {
  return (
    <QuietPanel>
      <h2 className="mb-2.5 font-display text-[30px] leading-[1.1] md:text-[40px]">Describe a vibe.</h2>
      <p className="text-[17px] leading-normal md:text-[18px]">
        We'll draw the page: ten anime that match it, and an advisor who explains the best two or three.
      </p>
    </QuietPanel>
  );
}

export function NoResultsPanel({ onClearFilters }: { onClearFilters: (() => void) | null }) {
  return (
    <QuietPanel>
      <h2 className="mb-2.5 font-display text-[26px] leading-[1.15] md:text-[32px]">
        No titles match these filters.
      </h2>
      <p className="text-[17px] leading-normal">Every result must pass every filter: try fewer of them.</p>
      {onClearFilters && (
        <button type="button" onClick={onClearFilters} className={`mt-5 ${ACTION}`}>
          Clear filters
        </button>
      )}
    </QuietPanel>
  );
}

export function SearchingPanel({ titles }: { titles: number | null }) {
  return (
    <div className="relative grid h-[420px] place-items-center overflow-hidden border-3 border-ink bg-panel shadow-ink-6 md:h-[640px]">
      <ConcentrationLines />
      <div className={`relative m-6 px-[30px] py-[22px] text-center ${BOX}`}>
        <p className="font-display text-[24px] leading-[1.2] md:text-[30px]">
          Searching {titles ? `${formatCount(titles)} titles` : 'the catalog'}…
        </p>
        <p className="mt-2 font-mono font-semibold text-[13px] text-muted">
          Embedding the vibe · ranking the closest
        </p>
      </div>
      <Sfx className="absolute right-6 bottom-5 -rotate-6 text-[52px] text-vermilion [-webkit-text-stroke:2px_var(--vs-panel)] md:right-9 md:bottom-7 md:text-[76px]">
        {SOUNDS.searching}
      </Sfx>
    </div>
  );
}

type TroubleProps = {
  problem: Problem;
  onRetry: (() => void) | null;
  /** The page-level failure is a heading of its own; the advisor's sits inside the results. */
  heading: boolean;
};

/** The error panel: what failed, why, and the way out (spec §7.4). */
export function TroublePanel({ problem, onRetry, heading }: TroubleProps) {
  const Title = heading ? 'h2' : 'p';
  return (
    <div className="hatch flex flex-wrap items-center gap-x-[26px] gap-y-4 border-3 border-ink bg-panel px-4 py-4 shadow-ink-6 md:px-[26px] md:py-[22px]">
      <Sfx className="-rotate-8 text-[48px] text-vermilion md:text-[62px]">{SOUNDS.error}</Sfx>
      <div className="min-w-0 flex-[1_1_280px] border-3 border-ink bg-panel px-[18px] py-3.5">
        <Title className="mb-1.5 font-extrabold text-[18px] md:text-[19px]">{problem.title}</Title>
        <p className="text-[16px] leading-normal">{problem.detail}</p>
        {problem.command && (
          <p className="mt-3">
            <code className="inline-block border-2 border-ink bg-paper px-2.5 py-1 font-mono font-semibold text-[15px]">
              {problem.command}
            </code>
          </p>
        )}
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className={ACTION}>
          Try again
        </button>
      )}
    </div>
  );
}
