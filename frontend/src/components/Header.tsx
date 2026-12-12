import type { MetaResponse } from '../api/gen';
import { formatCount } from '../lib/format';
import { MOODS, type Mood, SOUNDS } from '../lib/mood';
import type { Theme } from '../lib/theme';
import { MoonIcon, Sfx, SunIcon } from './Sfx';

type Props = {
  meta: MetaResponse | null;
  /** The mood of the search on the page, once there is one. */
  mood: Mood | null;
  theme: Theme;
  onToggleTheme: () => void;
};

export function Header({ meta, mood, theme, onToggleTheme }: Props) {
  return (
    <header className="border-ink border-b-3 bg-panel">
      {/* On phones two rows, as in the mock: the logotype and the theme toggle, then the subtitle and
          the mood. From 761 px one row: logotype and subtitle stacked, the mood, the toggle, the masthead. */}
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-3 px-4 py-3.5 md:gap-x-7 md:gap-y-4 md:px-8 md:py-[18px]">
        <div className="contents md:flex md:flex-col md:gap-1.5">
          <h1 className="order-1 min-w-0 flex-1 font-display md:flex-none text-[27px] leading-none tracking-[0.02em] [text-shadow:2px_2px_0_var(--vs-accent-line)] md:text-[40px] md:[text-shadow:3px_3px_0_var(--vs-accent-line)]">
            VIBE SEARCH
          </h1>
          <p className="order-4 min-w-0 flex-1 text-[13px] md:flex-none text-muted leading-snug md:text-[15px]">
            Anime by feeling
            {meta && meta.titles > 0 && (
              <>
                {' · '}
                {formatCount(meta.titles)} titles
                {meta.snapshot && <span className="max-md:hidden"> · {meta.snapshot}</span>}
                {meta.index.partial && <span> (partial index)</span>}
              </>
            )}
          </p>
        </div>
        <div className="hidden flex-auto md:block" />
        {mood && <MoodBadge mood={mood} />}
        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          className="order-2 grid size-11 shrink-0 place-items-center border-3 md:order-none border-ink bg-panel text-ink shadow-ink-3 md:size-12"
        >
          {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
        </button>
        <div className="order-3 h-2.5 basis-full md:hidden" />
        <Sfx className="hidden border-ink border-l-3 pl-3 text-[17px] tracking-[0.12em] [writing-mode:vertical-rl] md:block">
          {SOUNDS.masthead}
        </Sfx>
      </div>
    </header>
  );
}

function MoodBadge({ mood }: { mood: Mood }) {
  const { label, sound } = MOODS[mood];
  return (
    <p className="order-5 flex shrink-0 items-center gap-2 border-3 md:order-none border-ink bg-accent px-2.5 py-1.5 text-on-accent md:min-h-11 md:gap-2.5 md:px-3.5 md:py-2 md:shadow-ink-3">
      <span className="font-mono font-semibold text-[12px] tracking-[0.14em] max-md:sr-only">MOOD</span>
      <strong className="text-[14px] md:text-[17px]">{label}</strong>
      <Sfx className="text-[15px] md:text-[19px]">{sound}</Sfx>
    </p>
  );
}
