import type { FormEvent, KeyboardEvent, RefObject } from 'react';

type Props = {
  query: string;
  onQueryChange: (query: string) => void;
  onSearch: () => void;
  /** Characters after trimming, from /api/meta; null until it answers. */
  limits: readonly [number, number] | null;
  error: string | null;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  /** A configured model is free, so the box carries the privacy notice (intent 0002). */
  freeModels: boolean;
};

const apple = () => /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

export function SearchForm({ query, onQueryChange, onSearch, limits, error, inputRef, freeModels }: Props) {
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSearch();
  };
  const shortcut = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      onSearch();
    }
  };
  const describedBy = ['vs-query-help', freeModels && 'vs-query-notice', error && 'vs-query-error'];
  return (
    <form onSubmit={submit} className="flex flex-col gap-2.5 md:gap-3">
      <label
        htmlFor="vs-query"
        className="font-display text-[16px] leading-[1.3] md:text-[19px] md:leading-[1.25]"
      >
        What do you feel like watching?
      </label>
      <textarea
        id="vs-query"
        ref={inputRef}
        value={query}
        onChange={(event) => onQueryChange(event.target.value)}
        onKeyDown={shortcut}
        rows={4}
        maxLength={limits?.[1]}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy.filter(Boolean).join(' ')}
        className="w-full resize-y rounded-none border-3 border-ink bg-panel px-3.5 py-3 font-medium text-[16px] text-ink leading-[1.45] shadow-ink-4 md:px-4 md:py-3.5 md:text-[17px] md:shadow-ink-5"
      />
      <div className="flex items-center justify-between gap-3">
        <span id="vs-query-help" className="font-mono text-[13px] text-muted">
          {query.length}
          {limits && ` / ${limits[1]}`} · {apple() ? '⌘' : 'Ctrl'}+Enter
        </span>
        <button
          type="submit"
          className="min-h-12 border-3 border-ink bg-vermilion px-6 font-display text-[18px] text-on-action tracking-[0.04em] shadow-ink-4 active:translate-x-0.5 active:translate-y-0.5 active:shadow-ink-2"
        >
          Search
        </button>
      </div>
      {error && (
        <p id="vs-query-error" className="font-semibold text-[14px] text-vermilion">
          {error}
        </p>
      )}
      {freeModels && (
        <p id="vs-query-notice" className="border-ink border-l-3 pl-3 text-[13px] text-ink leading-[1.45]">
          Searches and questions go to free AI models whose providers may keep them and use them for training.
          Don't write anything personal.
        </p>
      )}
    </form>
  );
}
