import { afterEach, describe, expect, it, vi } from 'vitest';
import { NetworkError, api, describeError, send } from './api';

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

afterEach(() => vi.unstubAllGlobals());

describe('send', () => {
  it('sends JSON with the session CSRF token and cookies', async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal('fetch', fetchMock);
    vi.stubGlobal('sessionStorage', { getItem: () => 'csrf-123' });
    await send('POST', '/api/v1/x', { a: 1 });
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/v1/x');
    expect(init).toMatchObject({ method: 'POST', credentials: 'include', body: '{"a":1}' });
    expect(init.headers['X-CSRF-Token']).toBe('csrf-123');
  });

  it('turns connection failures into NetworkError', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')));
    await expect(send('POST', '/api/v1/x')).rejects.toBeInstanceOf(NetworkError);
  });
});

describe('api.section', () => {
  it('uses the offset parameter name the endpoint expects', async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ items: [], total: 0 }));
    vi.stubGlobal('fetch', fetchMock);
    await api.section('monitors', { page: 50, pageParam: 'offset', params: { investigation_id: 'abc' } });
    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain('offset=50');
    expect(url).not.toContain('skip=');
    expect(url).toContain('investigation_id=abc');
  });
});

describe('describeError', () => {
  it('explains network, auth and API detail errors', async () => {
    expect(await describeError(new NetworkError())).toMatch(/conexão/);
    expect(await describeError(new Response(null, { status: 401 }))).toMatch(/Sessão expirada/);
    expect(await describeError(json({ detail: 'Monitor pausado' }, 409))).toBe('Monitor pausado');
    expect(await describeError(json({ detail: [{ msg: 'campo inválido' }] }, 422))).toBe('campo inválido');
    expect(await describeError(new Response('x', { status: 500 }))).toBe('Erro 500.');
    expect(await describeError(new Error('boom'))).toBe('Erro inesperado.');
  });
});
