// The advisor's Markdown, turned into React elements. Raw HTML in the text is shown as text, and
// every link goes through the caller's renderer, which decides what stays a link (spec §7.5).
import { lexer, type Token, type Tokens } from 'marked';
import { Fragment, type ReactNode } from 'react';

export type LinkRenderer = (href: string, label: ReactNode, key: string) => ReactNode;

/**
 * Hide what half-typed Markdown would show while an answer streams: the unfinished tail of a link
 * (`[Title` or `[Title](#anime-12`) shows as its label, and an unclosed `**` or code span is closed.
 * Only the last line can be unfinished.
 */
export function settle(text: string): string {
  const start = text.lastIndexOf('\n') + 1;
  let line = text.slice(start);
  const open = line.lastIndexOf('[');
  if (open !== -1) {
    const unfinished = /^\[([^\]]*)(?:\](?:\([^)]*)?)?$/.exec(line.slice(open));
    if (unfinished) line = line.slice(0, open) + (unfinished[1] ?? '');
  }
  return text.slice(0, start) + closeMarker(closeMarker(line, '**'), '`');
}

function closeMarker(line: string, marker: string): string {
  if ((line.split(marker).length - 1) % 2 === 0) return line;
  return line.endsWith(marker) ? line.slice(0, -marker.length) : line + marker;
}

const ENTITY = /&(#\d{1,7}|#x[\da-f]{1,6}|amp|lt|gt|quot|apos|nbsp);/gi;
const NAMED: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };

function codePoint(code: number): string {
  const valid = code > 0 && code <= 0x10ffff && (code < 0xd800 || code > 0xdfff);
  return valid ? String.fromCodePoint(code) : '�';
}

/** Markdown text keeps entity references as written; the page shows the characters. */
function decode(text: string): string {
  return text.replace(ENTITY, (whole, name: string) => {
    const lower = name.toLowerCase();
    if (lower.startsWith('#x')) return codePoint(Number.parseInt(lower.slice(2), 16));
    if (lower.startsWith('#')) return codePoint(Number.parseInt(lower.slice(1), 10));
    return NAMED[lower] ?? whole;
  });
}

export function renderMarkdown(markdown: string, link: LinkRenderer): ReactNode[] {
  return blocks(lexer(markdown), link, 'b');
}

function blocks(tokens: readonly Token[], link: LinkRenderer, prefix: string): ReactNode[] {
  return tokens.map((token, index) => block(token, link, `${prefix}${index}`));
}

function block(token: Token, link: LinkRenderer, key: string): ReactNode {
  switch (token.type) {
    case 'heading': {
      const heading = token as Tokens.Heading;
      // The answer sits under the page's own h2s: its headings start at h3.
      const Tag = heading.depth <= 3 ? 'h3' : 'h4';
      return <Tag key={key}>{inline(heading.tokens, link, key)}</Tag>;
    }
    case 'paragraph':
      return <p key={key}>{inline((token as Tokens.Paragraph).tokens, link, key)}</p>;
    case 'text': {
      const text = token as Tokens.Text;
      return (
        <Fragment key={key}>{text.tokens ? inline(text.tokens, link, key) : decode(text.text)}</Fragment>
      );
    }
    case 'list': {
      const list = token as Tokens.List;
      const items = list.items.map((item, index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: parsed Markdown has no identity but its position
        <li key={`${key}.${index}`}>{blocks(item.tokens, link, `${key}.${index}.`)}</li>
      ));
      if (!list.ordered) return <ul key={key}>{items}</ul>;
      const start = typeof list.start === 'number' && list.start !== 1 ? list.start : undefined;
      return (
        <ol key={key} start={start}>
          {items}
        </ol>
      );
    }
    case 'blockquote':
      return (
        <blockquote key={key}>{blocks((token as Tokens.Blockquote).tokens, link, `${key}.`)}</blockquote>
      );
    case 'code':
      return (
        <pre key={key}>
          <code>{(token as Tokens.Code).text}</code>
        </pre>
      );
    case 'table':
      return table(token as Tokens.Table, link, key);
    case 'hr':
      return <hr key={key} />;
    case 'html':
      return <p key={key}>{(token as Tokens.HTML).text}</p>;
    case 'space':
    case 'def':
      return null;
    default:
      return 'text' in token && typeof token.text === 'string' ? <p key={key}>{token.text}</p> : null;
  }
}

function table(token: Tokens.Table, link: LinkRenderer, key: string): ReactNode {
  return (
    <table key={key}>
      <thead>
        <tr>
          {token.header.map((cell, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: parsed Markdown has no identity but its position
            <th key={`${key}h${index}`} scope="col">
              {inline(cell.tokens, link, `${key}h${index}`)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {token.rows.map((row, rowIndex) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: parsed Markdown has no identity but its position
          <tr key={`${key}r${rowIndex}`}>
            {row.map((cell, index) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: parsed Markdown has no identity but its position
              <td key={`${key}r${rowIndex}c${index}`}>
                {inline(cell.tokens, link, `${key}r${rowIndex}c${index}`)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function inline(tokens: readonly Token[] | undefined, link: LinkRenderer, prefix: string): ReactNode[] {
  return (tokens ?? []).map((token, index) => {
    const key = `${prefix}-${index}`;
    switch (token.type) {
      case 'text': {
        const text = token as Tokens.Text;
        return text.tokens ? (
          <Fragment key={key}>{inline(text.tokens, link, key)}</Fragment>
        ) : (
          decode(text.text)
        );
      }
      case 'escape':
        return (token as Tokens.Escape).text;
      case 'strong':
        return <strong key={key}>{inline((token as Tokens.Strong).tokens, link, key)}</strong>;
      case 'em':
        return <em key={key}>{inline((token as Tokens.Em).tokens, link, key)}</em>;
      case 'del':
        return <del key={key}>{inline((token as Tokens.Del).tokens, link, key)}</del>;
      case 'codespan':
        return <code key={key}>{(token as Tokens.Codespan).text}</code>;
      case 'br':
        return <br key={key} />;
      case 'link': {
        const anchor = token as Tokens.Link;
        return link(anchor.href, inline(anchor.tokens, link, key), key);
      }
      case 'image':
        return (token as Tokens.Image).text;
      case 'html':
        return (token as Tokens.Tag).text;
      default:
        return 'text' in token && typeof token.text === 'string' ? token.text : null;
    }
  });
}
