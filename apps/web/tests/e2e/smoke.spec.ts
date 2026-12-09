import { test, expect, request as apiRequest } from '@playwright/test';

const API = process.env.API_URL ?? 'http://localhost:8000';
const ANALYST_EMAIL = process.env.E2E_EMAIL ?? 'analyst@sentinela.test';
const ANALYST_PASSWORD = process.env.E2E_PASSWORD ?? 'sentinela_e2e_pass';

// Shared storage state so the authenticated suite logs in once.
let storageState: { cookies: { name: string; value: string; domain: string; path: string }[] } | undefined;

test.beforeAll(async () => {
  const ctx = await apiRequest.newContext({ baseURL: API });
  // Get a CSRF token first (the API sets it on /auth/session or any GET).
  const meRes = await ctx.get('/api/v1/auth/me', { failOnStatusCode: false });
  const setCookieHeader = meRes.headers()['set-cookie'] ?? '';
  const csrfMatch = setCookieHeader.match(/csrf_token=([^;]+)/);
  const csrfToken = csrfMatch ? csrfMatch[1] : '';

  const loginRes = await ctx.post('/api/v1/auth/login', {
    headers: { 'x-csrf-token': csrfToken, 'content-type': 'application/json' },
    data: { email: ANALYST_EMAIL, password: ANALYST_PASSWORD },
    failOnStatusCode: false,
  });

  if (loginRes.status() !== 200) {
    // Skip authenticated tests gracefully when no test user is seeded.
    storageState = undefined;
    return;
  }

  const cookies = (await ctx.storageState()).cookies.map((c) => ({
    name: c.name,
    value: c.value,
    domain: c.domain,
    path: c.path,
    secure: c.secure,
    httpOnly: c.httpOnly,
    sameSite: c.sameSite as 'Strict' | 'Lax' | 'None' | undefined,
  }));
  storageState = { cookies };
  await ctx.dispose();
});

test.describe('Página inicial', () => {
  test('oferece link de autenticação', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText('Entrar')).toBeVisible();
  });
});

test.describe('Dashboard autenticado', () => {
  test('exibe dashboard após login via cookie de sessão', async ({ browser }) => {
    test.skip(!storageState, 'Usuário de teste não disponível — configure E2E_EMAIL / E2E_PASSWORD');

    const ctx = await browser.newContext({ storageState });
    const page = await ctx.newPage();

    await page.goto('/dashboard');

    // Should stay on /dashboard (not redirected to /login).
    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByRole('heading', { name: /dashboard/i })).toBeVisible();
    await ctx.close();
  });

  test('analista consegue criar uma investigação', async ({ browser }) => {
    test.skip(!storageState, 'Usuário de teste não disponível — configure E2E_EMAIL / E2E_PASSWORD');

    const ctx = await browser.newContext({ storageState });
    const page = await ctx.newPage();

    await page.goto('/dashboard');

    const link = page.getByRole('link', { name: /criar investigação/i });
    await expect(link).toBeVisible();
    await link.click();

    await expect(page).toHaveURL(/\/investigations\/new/);
    await ctx.close();
  });
});

test.describe('Página de login', () => {
  test('apresenta campos acessíveis', async ({ page }) => {
    await page.goto('/login');
    await expect(page.getByLabel('E-mail')).toBeVisible();
    await expect(page.getByLabel('Senha')).toBeVisible();
  });

  test('exibe erro com credenciais inválidas', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('E-mail').fill('invalido@example.com');
    await page.getByLabel('Senha').fill('senhaerrada');
    await page.getByRole('button', { name: 'Entrar' }).click();
    await expect(page.getByRole('alert')).toBeVisible();
  });

  test('botão desabilitado durante envio', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('E-mail').fill('test@example.com');
    await page.getByLabel('Senha').fill('senha123');
    const button = page.getByRole('button', { name: /entrar/i });
    await button.click();
    await expect(button).toBeDisabled();
  });
});
