// OpenRouter's free models (ids ending in ":free") run only on providers that may keep prompts and
// train on them, so the page warns visitors when the server uses one (intent 0002).
import type { Models } from '../api/gen';

export function usesFreeModels({ chat, embedding }: Models): boolean {
  return [chat, embedding].some((model) => model.endsWith(':free'));
}
