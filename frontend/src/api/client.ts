// The JSON endpoints (spec §6). The chat stream goes through the AI SDK transport instead.
import type { ErrorDetail, MetaResponse, SearchRequest, SearchResponse } from './gen';

export type ApiErrorCode = ErrorDetail['code'] | 'network' | 'too_many_requests' | 'unexpected';

/** Every code of spec §6: tsc fails here when the API gains one the page does not know. */
const CODES: Record<ErrorDetail['code'], true> = {
  validation: true,
  conversation_limit: true,
  not_found: true,
  method_not_allowed: true,
  index_missing: true,
  index_model_mismatch: true,
  upstream_rate_limited: true,
  upstream_error: true,
  internal: true,
};

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status: number;
  readonly requestId: string | null;
  /** Seconds, from the Retry-After header of a 503 upstream_rate_limited. */
  readonly retryAfter: number | null;

  constructor(
    code: ApiErrorCode,
    message: string,
    details: { status?: number; requestId?: string | null; retryAfter?: number | null } = {},
  ) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = details.status ?? 0;
    this.requestId = details.requestId ?? null;
    this.retryAfter = details.retryAfter ?? null;
  }
}

function isDetail(value: unknown): value is ErrorDetail {
  if (typeof value !== 'object' || value === null) return false;
  const { code, message } = value as Record<string, unknown>;
  return typeof code === 'string' && code in CODES && typeof message === 'string';
}

const TOO_MANY_REQUESTS = 'Too many requests from this connection. Wait a minute, then try again.';

/**
 * The error an API answer describes: `{"detail": {"code", "message"}}`; "too_many_requests" for a 429
 * without that shape, which is the rate limit of the demo's firewall (intent 0002); else "unexpected".
 */
export function apiError(status: number, body: string, headers?: Headers): ApiError {
  let detail: unknown;
  try {
    detail = (JSON.parse(body) as { detail?: unknown }).detail;
  } catch {
    detail = undefined;
  }
  const retry = Number(headers?.get('retry-after') ?? Number.NaN);
  const details = {
    status,
    requestId: headers?.get('x-request-id') ?? null,
    retryAfter: Number.isFinite(retry) && retry > 0 ? retry : null,
  };
  if (isDetail(detail)) return new ApiError(detail.code, detail.message, details);
  if (status === 429) return new ApiError('too_many_requests', TOO_MANY_REQUESTS, details);
  return new ApiError('unexpected', `The server answered with status ${status}.`, details);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError('network', 'The server did not answer.');
  }
  if (!response.ok) throw apiError(response.status, await response.text(), response.headers);
  return (await response.json()) as T;
}

export function getMeta(signal?: AbortSignal): Promise<MetaResponse> {
  return request<MetaResponse>('/api/meta', signal ? { signal } : {});
}

export function search(body: SearchRequest, signal?: AbortSignal): Promise<SearchResponse> {
  return request<SearchResponse>('/api/search', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
    ...(signal ? { signal } : {}),
  });
}
