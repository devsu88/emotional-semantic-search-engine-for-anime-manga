import { defineConfig } from '@hey-api/openapi-ts';

// Types only: the app calls the API through its own small client (src/api/client.ts).
export default defineConfig({
  input: 'openapi.json',
  output: 'src/api/gen',
  plugins: ['@hey-api/typescript'],
});
