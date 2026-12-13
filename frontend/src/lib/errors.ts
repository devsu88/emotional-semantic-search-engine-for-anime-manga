// What the page says when something fails (spec FR-11). Messages never repeat request text, and the
// server's own messages are safe to show by contract.
import { ApiError, apiError } from '../api/client';

export type Problem = {
  title: string;
  detail: string;
  /** A command that fixes it, shown as code: the index cases. */
  command?: string;
  /** Whether trying again can help. */
  retry: boolean;
};

const RESTART = 'Run this from the project folder, then restart the server:';

function busy(retryAfter: number | null): string {
  const wait = retryAfter ? `in ${Math.ceil(retryAfter)} seconds` : 'in a few seconds';
  return `OpenRouter is rate-limiting requests right now. Try again ${wait}.`;
}

function withRequestId(text: string, requestId: string | null): string {
  return requestId ? `${text} (request ${requestId})` : text;
}

/** A failed /api/meta or /api/search. */
export function searchProblem(error: unknown): Problem {
  if (!(error instanceof ApiError)) {
    return { title: 'Something went wrong.', detail: 'The page could not read the answer.', retry: true };
  }
  switch (error.code) {
    case 'index_missing':
      return {
        title: 'There is no search index yet.',
        detail: RESTART,
        command: 'make ingest',
        retry: false,
      };
    case 'index_model_mismatch':
      return {
        title: 'The search index was built with another embedding model or template.',
        detail: `Rebuild it. ${RESTART}`,
        command: 'make ingest',
        retry: false,
      };
    case 'validation':
      return { title: 'The search was not accepted.', detail: error.message, retry: false };
    case 'upstream_rate_limited':
      return { title: 'The search could not start.', detail: busy(error.retryAfter), retry: true };
    case 'upstream_error':
      return { title: 'The search could not start.', detail: 'The embedding provider failed.', retry: true };
    case 'too_many_requests':
      return { title: 'The search could not start.', detail: error.message, retry: true };
    case 'network':
      return { title: 'The server is not answering.', detail: 'Check that it is running.', retry: true };
    default:
      return {
        title: 'Something went wrong on the server.',
        detail: withRequestId('The server log has the details.', error.requestId),
        retry: true,
      };
  }
}

/** The chat failed: an HTTP error before the stream, or an error chunk with a code inside it. */
export function advisorProblem(error: Error): Problem {
  const status = (error as { statusCode?: unknown }).statusCode;
  if (typeof status === 'number') {
    const failure = apiError(status, (error as { responseBody?: string }).responseBody ?? error.message);
    if (failure.code === 'conversation_limit') {
      return {
        title: 'This conversation is full.',
        detail: 'Start a new search to keep asking.',
        retry: false,
      };
    }
    if (failure.code === 'index_missing' || failure.code === 'index_model_mismatch') {
      return searchProblem(failure);
    }
    if (failure.code === 'upstream_rate_limited') {
      return { title: "The advisor couldn't answer.", detail: busy(null), retry: true };
    }
    return {
      title: "The advisor couldn't answer.",
      detail: failure.message,
      retry: failure.code !== 'validation',
    };
  }
  switch (error.message) {
    case 'upstream_rate_limited':
      return {
        title: "The advisor couldn't answer.",
        detail: `${busy(null)} Your panels are still here.`,
        retry: true,
      };
    case 'upstream_error':
      return {
        title: "The advisor couldn't answer.",
        detail: 'The model provider returned an error.',
        retry: true,
      };
    case 'timeout':
      return {
        title: "The advisor couldn't answer.",
        detail: 'The model took too long to answer.',
        retry: true,
      };
    case 'internal':
      return {
        title: "The advisor couldn't answer.",
        detail: 'Something went wrong on the server.',
        retry: true,
      };
    default:
      return { title: "The advisor couldn't answer.", detail: 'The connection was lost.', retry: true };
  }
}

/** The index state /api/meta reports, as the problem a search would hit; null when it is ready. */
export function indexProblem(status: 'ready' | 'missing' | 'model_mismatch'): Problem | null {
  if (status === 'ready') return null;
  const code = status === 'missing' ? 'index_missing' : 'index_model_mismatch';
  return searchProblem(new ApiError(code, ''));
}
