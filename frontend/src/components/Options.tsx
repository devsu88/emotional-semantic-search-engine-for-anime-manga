import { useState } from 'react';
import type { MetaResponse } from '../api/gen';
import { describeOptions, type SearchOptions } from '../lib/options';
import { GenreDialog, GenreStamp } from './GenreDialog';
import { PopularitySlider } from './PopularitySlider';
import { ChevronIcon } from './Sfx';

/** How many genres the panel shows as stamps; the dialog has all of them (spec §7.3). */
export const TOP_GENRES = 12;

type Props = {
  meta: MetaResponse | null;
  options: SearchOptions;
  onChange: (options: SearchOptions) => void;
  error: string | null;
};

export function Options({ meta, options, onChange, error }: Props) {
  // On small screens the options fold away under a disclosure; above 760 px they are always open.
  const [folded, setFolded] = useState(true);
  const open = !folded || error !== null;
  const genres = meta?.genres ?? [];
  const top = genres.slice(0, TOP_GENRES).map((genre) => genre.name);
  const stamps = [...top, ...options.genres.filter((name) => !top.includes(name))];
  const set = (patch: Partial<SearchOptions>) => onChange({ ...options, ...patch });
  const toggle = (name: string) =>
    set({
      genres: options.genres.includes(name)
        ? options.genres.filter((genre) => genre !== name)
        : [...options.genres, name],
    });
  const field =
    'min-h-11 w-full rounded-none border-2 border-ink bg-paper px-2.5 py-2 font-mono text-[16px] text-ink';

  return (
    <section
      aria-label="Search options"
      className="border-3 border-ink bg-panel shadow-ink-4 md:border-0 md:bg-transparent md:shadow-none"
    >
      <button
        type="button"
        aria-expanded={open}
        aria-controls="vs-options"
        onClick={() => setFolded(open)}
        className="flex min-h-12 w-full items-center justify-between gap-2 px-3.5 font-bold text-[15px] md:hidden"
      >
        <span>Options</span>
        <span className="flex items-center gap-2 font-mono font-semibold text-[12px] text-muted">
          {describeOptions(options)}
          <ChevronIcon className={open ? 'rotate-180' : ''} />
        </span>
      </button>
      <fieldset
        id="vs-options"
        className={`${open ? 'flex' : 'hidden'} min-w-0 flex-col gap-[18px] border-ink px-3.5 pt-1 pb-4 md:flex md:border-3 md:bg-panel md:px-[18px] md:pt-3.5 md:pb-5 md:shadow-ink-5`}
      >
        <legend className="px-2 font-display text-[17px] max-md:sr-only">Options</legend>

        <fieldset className="min-w-0">
          <legend className="mb-2 font-bold text-[14px]">
            Genres <span className="font-medium text-muted">· all selected must match</span>
          </legend>
          <div className="flex flex-wrap gap-2">
            {stamps.map((name, index) => (
              <GenreStamp
                key={name}
                name={name}
                on={options.genres.includes(name)}
                onToggle={toggle}
                tilt={index % 2 ? 'right' : 'left'}
              />
            ))}
            {genres.length > TOP_GENRES && (
              <GenreDialog genres={genres} selected={options.genres} onToggle={toggle} />
            )}
          </div>
        </fieldset>

        <div className="flex gap-3">
          <label className="flex flex-1 flex-col gap-1.5 font-bold text-[14px]">
            From year
            <input
              type="number"
              inputMode="numeric"
              step={1}
              min={meta?.years?.min}
              max={meta?.years?.max}
              placeholder={meta?.years ? String(meta.years.min) : undefined}
              value={options.yearFrom}
              onChange={(event) => set({ yearFrom: event.target.value })}
              className={field}
            />
          </label>
          <label className="flex flex-1 flex-col gap-1.5 font-bold text-[14px]">
            To year
            <input
              type="number"
              inputMode="numeric"
              step={1}
              min={meta?.years?.min}
              max={meta?.years?.max}
              placeholder={meta?.years ? String(meta.years.max) : undefined}
              value={options.yearTo}
              onChange={(event) => set({ yearTo: event.target.value })}
              className={field}
            />
          </label>
        </div>

        <div className="flex flex-col gap-1">
          <div className="flex justify-between gap-2 font-bold text-[14px]">
            <label htmlFor="vs-min-score">Minimum score</label>
            <span aria-hidden="true" className="font-mono font-semibold">
              {options.minScore > 0 ? `≥ ${options.minScore.toFixed(1)}` : 'off'}
            </span>
          </div>
          <input
            id="vs-min-score"
            type="range"
            min={0}
            max={10}
            step={0.5}
            value={options.minScore}
            onChange={(event) => set({ minScore: Number(event.target.value) })}
            aria-valuetext={options.minScore > 0 ? `at least ${options.minScore.toFixed(1)}` : 'off'}
          />
        </div>

        <PopularitySlider value={options.popularity} onChange={(popularity) => set({ popularity })} />

        {error && (
          <p role="alert" className="font-semibold text-[14px] text-vermilion">
            {error}
          </p>
        )}
      </fieldset>
    </section>
  );
}
