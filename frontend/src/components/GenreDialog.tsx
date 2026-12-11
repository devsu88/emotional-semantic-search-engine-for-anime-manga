import { useRef } from 'react';
import type { GenreCount } from '../api/gen';
import { formatCount } from '../lib/format';

type StampProps = {
  name: string;
  on: boolean;
  onToggle: (name: string) => void;
  count?: number;
  tilt?: 'left' | 'right';
};

/** A genre as a toggle stamp: pressed stamps take the mood's colour and a slight tilt. */
export function GenreStamp({ name, on, onToggle, count, tilt = 'left' }: StampProps) {
  const pressed = on
    ? `bg-accent text-on-accent shadow-ink-2 ${tilt === 'left' ? '-rotate-2' : 'rotate-2'}`
    : 'bg-transparent text-ink';
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={() => onToggle(name)}
      className={`min-h-11 border-2 border-ink px-2.5 font-mono font-semibold text-[12px] uppercase tracking-[0.06em] ${pressed}`}
    >
      {name}
      {count !== undefined && <span className="ml-1.5 font-normal opacity-80">{formatCount(count)}</span>}
    </button>
  );
}

type Props = {
  genres: readonly GenreCount[];
  selected: readonly string[];
  onToggle: (name: string) => void;
};

/** Every genre of the index in a modal dialog; Escape or Done closes it. */
export function GenreDialog({ genres, selected, onToggle }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button
        type="button"
        onClick={() => dialog.current?.showModal()}
        className="min-h-11 border-2 border-ink border-dashed bg-transparent px-2.5 font-mono font-semibold text-[12px] text-ink tracking-[0.06em]"
      >
        All {genres.length} genres…
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="vs-genres-title"
        className="m-auto max-h-[85vh] w-[min(680px,calc(100vw-32px))] overflow-y-auto border-3 border-ink bg-panel p-5 text-ink shadow-ink-6 backdrop:bg-scrim md:p-7"
      >
        <h2 id="vs-genres-title" className="font-display text-[22px]">
          All genres
        </h2>
        <p className="mt-1 mb-4 text-[14px] text-muted">
          A title must have every genre you select. The numbers count titles in the index.
        </p>
        <div className="flex flex-wrap gap-2">
          {genres.map((genre, index) => (
            <GenreStamp
              key={genre.name}
              name={genre.name}
              count={genre.count}
              on={selected.includes(genre.name)}
              onToggle={onToggle}
              tilt={index % 2 ? 'right' : 'left'}
            />
          ))}
        </div>
        <form method="dialog" className="mt-5 flex justify-end">
          <button
            type="submit"
            className="min-h-11 border-3 border-ink bg-ink px-5 font-display text-[16px] text-panel shadow-action-4"
          >
            Done
          </button>
        </form>
      </dialog>
    </>
  );
}
