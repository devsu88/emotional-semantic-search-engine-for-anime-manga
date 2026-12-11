export function Header() {
  return (
    <header className="border-b-3 border-ink bg-panel">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-7 gap-y-4 px-8 py-[18px]">
        <div className="flex flex-col gap-1.5">
          <h1 className="m-0 font-display text-[40px] leading-none tracking-[0.02em] [text-shadow:3px_3px_0_var(--vs-vermilion)]">
            VIBE SEARCH
          </h1>
          <p className="m-0 text-[15px] text-muted">Anime by feeling</p>
        </div>
        <div className="flex-auto" />
        <span
          aria-hidden="true"
          className="border-l-3 border-ink pl-3 font-display text-[17px] leading-none tracking-[0.12em] [writing-mode:vertical-rl]"
        >
          感情検索
        </span>
      </div>
    </header>
  );
}
