import { useState } from 'react';
import type { SearchResult } from '../api/gen';
import { formatEpisodes, formatRank, formatScore, formatYear } from '../lib/format';
import { Starburst } from './Sfx';

type Kind = 'splash' | 'wide' | 'small';

/** The page layout (spec §7.3): rank 1 a 2×2 splash, rank 2 and ranks 9–10 2×1, the rest 1×1. */
export function kindOf(rank: number): Kind {
  if (rank === 1) return 'splash';
  return rank === 2 || rank >= 9 ? 'wide' : 'small';
}

// Below 761 px every panel is a horizontal card except the splash; above, the grid takes over.
// The PICK stamp sits on the poster: under the rank on phones; on wider screens next to the rank
// on the splash, and at the bottom of the narrower posters, clear of the score's starburst.
const LAYOUT: Record<
  Kind,
  { panel: string; poster: string; initial: string; title: string; synopsis: string; pick: string }
> = {
  splash: {
    panel: 'flex-col md:col-span-2 @3xl:row-span-2',
    poster: 'h-[150px] border-b-3 md:h-auto md:min-h-[240px] md:flex-[1_1_240px]',
    initial: 'text-[88px] md:text-[150px]',
    title: 'text-[22px] md:text-[26px]',
    synopsis: 'line-clamp-4 md:line-clamp-5',
    pick: 'md:top-3 md:left-[50px]',
  },
  wide: {
    panel: 'flex-row md:col-span-2',
    poster: 'w-[92px] shrink-0 border-r-3 md:w-[36%]',
    initial: 'text-[40px] md:text-[64px]',
    title: 'text-[16px] md:text-[18px]',
    synopsis: 'line-clamp-2 md:line-clamp-3',
    pick: 'md:top-auto md:bottom-3',
  },
  small: {
    panel: 'flex-row md:flex-col',
    poster: 'w-[92px] shrink-0 border-r-3 md:h-24 md:w-auto md:border-r-0 md:border-b-3',
    initial: 'text-[40px] md:text-[34px]',
    title: 'text-[16px]',
    synopsis: 'line-clamp-2',
    pick: 'md:top-auto md:bottom-2',
  },
};

type Props = {
  result: SearchResult;
  /** The advisor picked this title in its first answer. */
  pick: boolean;
  /** Position on the page, for the staggered entrance. */
  index: number;
};

export function Panel({ result, pick, index }: Props) {
  const kind = kindOf(result.rank);
  const layout = LAYOUT[kind];
  const [broken, setBroken] = useState(false);
  const poster = result.image_url && !broken ? result.image_url : null;
  const facts = [formatYear(result.year), formatEpisodes(result.episodes), `★ ${formatScore(result.score)}`];
  if (kind !== 'small') facts.push(`#${result.popularity_rank.toLocaleString('en-US')} popular`);

  return (
    <li
      id={`anime-${result.uid}`}
      tabIndex={-1}
      // Panels pop in 60 ms apart (spec §7.1); reduced motion turns the animation off.
      style={{ animationDelay: `${index * 60}ms` }}
      className={`vs-panel relative flex min-w-0 animate-pop overflow-hidden border-3 border-ink bg-panel shadow-ink-4 ${layout.panel}`}
    >
      <div
        aria-hidden="true"
        className={`tone relative grid min-h-[120px] place-items-center border-ink bg-paper md:min-h-[72px] ${layout.poster}`}
      >
        <span className={`font-display text-ink leading-none opacity-85 ${layout.initial}`}>
          {result.title.charAt(0).toUpperCase()}
        </span>
        {poster && (
          <img
            src={poster}
            alt=""
            loading={result.rank === 1 ? 'eager' : 'lazy'}
            decoding="async"
            referrerPolicy="no-referrer"
            onError={() => setBroken(true)}
            className="absolute inset-0 size-full object-cover object-[50%_25%]"
          />
        )}
        <span className="absolute top-0 left-0 bg-ink px-2 py-1 font-mono font-semibold text-[13px] text-panel">
          {formatRank(result.rank)}
        </span>
        <Starburst
          score={formatScore(result.score)}
          size={kind === 'small' ? 50 : 58}
          className="absolute right-0.5 bottom-0.5 md:top-1 md:right-1 md:bottom-auto"
        />
        {pick && (
          <span
            className={`absolute top-[34px] left-2 -rotate-8 border-3 border-vermilion bg-panel px-2 py-0.5 font-display text-[14px] text-vermilion tracking-[0.08em] md:-rotate-9 md:px-2.5 md:py-[3px] md:text-[17px] ${layout.pick}`}
          >
            PICK
          </span>
        )}
      </div>
      <div className="flex min-w-0 flex-auto flex-col gap-1.5 px-3 pt-2.5 pb-3 md:px-3.5 md:pt-3 md:pb-3.5">
        <h3 className={`font-extrabold leading-[1.2] ${layout.title}`}>
          {result.title}
          {pick && <span className="sr-only"> — the advisor's pick</span>}
        </h3>
        <p className="font-mono font-semibold text-[11px] text-muted uppercase leading-[1.45] tracking-[0.03em] md:text-[12px]">
          {facts.join(' · ')}
        </p>
        <p
          className={`font-mono font-semibold text-[11px] text-muted uppercase leading-[1.45] tracking-[0.03em] md:text-[12px] ${kind === 'small' ? 'line-clamp-1' : 'line-clamp-2'}`}
        >
          {result.genres.length > 0 ? result.genres.join(' · ') : '—'}
        </p>
        <p className={`text-[14px] leading-[1.45] ${layout.synopsis}`}>{result.synopsis}</p>
        <a
          href={result.url}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`${result.title} on MyAnimeList (opens in a new tab)`}
          className="mt-auto self-start pt-0.5 font-mono font-semibold text-[12px] text-ink underline decoration-2 decoration-accent-line underline-offset-[3px] md:text-[13px]"
        >
          MyAnimeList ↗
        </a>
      </div>
    </li>
  );
}
