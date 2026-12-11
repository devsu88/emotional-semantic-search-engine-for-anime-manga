// Drawn decoration: sound effects, the score starburst, balloon tails, concentration lines. All of it
// is hidden from screen readers; the text next to it says the same thing in words.

/** A sound effect in Japanese (spec §7.2): decoration only. */
export function Sfx({ children, className = '' }: { children: string; className?: string }) {
  return (
    <span
      aria-hidden="true"
      lang="ja"
      className={`pointer-events-none font-display leading-none select-none ${className}`}
    >
      {children}
    </span>
  );
}

const STAR_POINTS = Array.from({ length: 28 }, (_, i) => {
  const radius = i % 2 ? 20 : 28;
  const angle = (i / 28) * Math.PI * 2 - Math.PI / 2;
  return `${(radius * Math.cos(angle)).toFixed(1)},${(radius * Math.sin(angle)).toFixed(1)}`;
}).join(' ');

/** The score in a yellow starburst, the same in both themes. */
export function Starburst({
  score,
  size,
  className = '',
}: {
  score: string;
  size: number;
  className?: string;
}) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="-30 -30 60 60" className={className}>
      <polygon points={STAR_POINTS} className="fill-yellow stroke-on-yellow" strokeWidth="2.5" />
      <text x="0" y="5" textAnchor="middle" className="fill-on-yellow font-display" fontSize="14">
        {score}
      </text>
    </svg>
  );
}

/** The tail at the lower left of a speech balloon. */
export function BalloonTail({ className = '' }: { className?: string }) {
  return (
    <svg aria-hidden="true" width="64" height="40" viewBox="0 0 64 40" className={`absolute ${className}`}>
      <path d="M2 0 L58 0 L12 38 Z" className="fill-panel stroke-ink" strokeWidth="3" />
      <rect x="4" y="-1" width="52" height="5" className="fill-panel" />
    </svg>
  );
}

const RAYS = Array.from({ length: 90 }, (_, i) => {
  const angle = (i / 90) * Math.PI * 2 + (((i * 37) % 11) - 5) * 0.006;
  const inner = 170 + ((i * 53) % 7) * 22;
  const spread = 0.004 + ((i * 29) % 5) * 0.0022;
  const point = (r: number, t: number) => `${(Math.cos(t) * r).toFixed(1)} ${(Math.sin(t) * r).toFixed(1)}`;
  return `M${point(inner, angle)}L${point(820, angle - spread)}L${point(820, angle + spread)}Z`;
}).join('');

/** Manga concentration lines, turning slowly while the search runs. */
export function ConcentrationLines() {
  return (
    <svg
      aria-hidden="true"
      viewBox="-820 -820 1640 1640"
      className="absolute top-1/2 left-1/2 -mt-[820px] -ml-[820px] size-[1640px] max-w-none animate-spin-slow"
    >
      <path d={RAYS} className="fill-ink" />
    </svg>
  );
}

export function SunIcon() {
  return (
    <svg
      aria-hidden="true"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="square"
    >
      <circle cx="12" cy="12" r="4.5" />
      <path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1" />
    </svg>
  );
}

export function MoonIcon() {
  return (
    <svg
      aria-hidden="true"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
    >
      <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z" />
    </svg>
  );
}

export function ChevronIcon({ className = '' }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      width="16"
      height="16"
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      className={className}
    >
      <path d="M3 6l5 5 5-5" />
    </svg>
  );
}
