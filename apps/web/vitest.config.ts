import { defineConfig } from 'vitest/config';

// Só testes unitários de src/; os specs de tests/e2e rodam pelo Playwright.
export default defineConfig({ test: { include: ['src/**/*.test.ts'] } });
