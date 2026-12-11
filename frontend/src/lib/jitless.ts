// The CSP allows no eval (spec §8). Zod, which the AI SDK uses to read the answer stream, builds
// faster parsers with `new Function`, and probes for it when it builds its first object schema: the
// probe alone is a CSP violation. Jitless mode skips both. main.tsx imports this module first, so it
// runs before any schema is built.
import { config } from 'zod';

config({ jitless: true });
