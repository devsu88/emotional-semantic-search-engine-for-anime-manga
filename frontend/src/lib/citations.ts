import { lexer, type Token, type Tokens } from 'marked';

const ANCHOR = /^#anime-(\d+)$/;

/** The uid an in-page citation link points to (`#anime-<uid>`), or null for any other link. */
export function anchorUid(href: string): number | null {
  const match = ANCHOR.exec(href);
  return match ? Number(match[1]) : null;
}

function* linkTargets(tokens: readonly Token[]): Generator<string> {
  for (const token of tokens) {
    if (token.type === 'link') yield (token as Tokens.Link).href;
    if (token.type === 'list') {
      for (const item of (token as Tokens.List).items) yield* linkTargets(item.tokens);
    } else if (token.type === 'table') {
      const table = token as Tokens.Table;
      for (const cell of [...table.header, ...table.rows.flat()]) yield* linkTargets(cell.tokens);
    } else if ('tokens' in token && Array.isArray(token.tokens)) {
      yield* linkTargets(token.tokens);
    }
  }
}

/** The uids an answer links to, in the order of their first link (spec §5.4). */
export function citedUids(markdown: string): number[] {
  const uids = new Set<number>();
  for (const href of linkTargets(lexer(markdown))) {
    const uid = anchorUid(href);
    if (uid !== null) uids.add(uid);
  }
  return [...uids];
}

/** The advisor's picks: titles on the page that the first answer links to (spec FR-7). */
export function picksOf(firstAnswer: string, onPage: ReadonlyMap<number, unknown>): number[] {
  return citedUids(firstAnswer).filter((uid) => onPage.has(uid));
}
