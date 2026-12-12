import type { ReactNode } from 'react';
import { anchorUid } from '../lib/citations';
import { formatRank } from '../lib/format';
import { renderMarkdown, settle } from '../lib/markdown';

/** Scroll to a panel and move focus there, so keyboard and screen reader users land on it too. */
export function showPanel(uid: number): void {
  const panel = document.getElementById(`anime-${uid}`);
  if (!panel) return;
  const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
  panel.scrollIntoView?.({ behavior: still ? 'auto' : 'smooth', block: 'center' });
  panel.focus({ preventScroll: true });
}

type Props = {
  text: string;
  /** Still arriving: half-typed Markdown is tidied (see settle). */
  streaming: boolean;
  /** The rank of each title on the page, by uid. Only links to these stay links. */
  ranks: ReadonlyMap<number, number>;
  /** Badge the first link to each title with "PICK · rank": the first answer only (spec FR-7). */
  badges: boolean;
};

/** An answer of the advisor. A link to one of the panels scrolls to it; any other link is plain text. */
export function Markdown({ text, streaming, ranks, badges }: Props): ReactNode {
  const badged = new Set<number>();
  return renderMarkdown(streaming ? settle(text) : text, (href, label, key) => {
    const uid = anchorUid(href);
    const rank = uid === null ? undefined : ranks.get(uid);
    if (uid === null || rank === undefined) return <span key={key}>{label}</span>;
    const badge = badges && !badged.has(uid);
    badged.add(uid);
    return (
      <span key={key}>
        <a
          href={`#anime-${uid}`}
          onClick={(event) => {
            event.preventDefault();
            showPanel(uid);
          }}
        >
          {label}
        </a>
        {badge && <span className="vs-pick">PICK · {formatRank(rank)}</span>}
      </span>
    );
  });
}
