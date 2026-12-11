import type { SearchResponse } from '../api/gen';
import { formatSigned, plural, popularityMeaning } from '../lib/format';
import { MOODS } from '../lib/mood';
import { Panel } from './Panel';
import { Sfx } from './Sfx';

type Props = {
  response: SearchResponse;
  picks: ReadonlySet<number>;
};

/** The results as manga panels, in rank order: DOM order is rank order (spec §7.5). */
export function PanelGrid({ response, picks }: Props) {
  const { results, popularity, mood } = response;
  return (
    <section aria-labelledby="vs-panels" className="flex flex-col gap-[18px]">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 id="vs-panels" className="font-display text-[21px] md:text-[24px]">
            {plural(results.length, 'panel', 'panels')}
          </h2>
          <p className="mt-1 font-mono text-[13px] text-muted">
            Order: vibe match · score · popularity ({formatSigned(popularity)} ·{' '}
            {popularityMeaning(popularity)})
          </p>
        </div>
        <Sfx className="-rotate-6 text-[40px] text-accent [-webkit-text-stroke:var(--vs-sfx-stroke)] md:text-[56px]">
          {MOODS[mood].sound}
        </Sfx>
      </div>
      <ol className="grid grid-cols-1 gap-3 md:auto-rows-[minmax(236px,auto)] md:grid-cols-2 md:gap-3.5 @3xl:grid-cols-4">
        {results.map((result, index) => (
          <Panel key={result.uid} result={result} pick={picks.has(result.uid)} index={index} />
        ))}
      </ol>
    </section>
  );
}
