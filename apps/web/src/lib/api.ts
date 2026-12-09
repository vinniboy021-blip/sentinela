import type { DashboardOut, Investigation, PageOut } from '../types/api';

export class NetworkError extends Error {
  constructor(cause?: unknown) {
    super('Sem conexão com o servidor. Verifique sua rede.');
    this.name = 'NetworkError';
    if (cause) this.cause = cause;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { credentials: 'include', ...init });
  } catch (cause) {
    throw new NetworkError(cause);
  }
  if (!res.ok) throw res;
  return res.json() as Promise<T>;
}

export function csrfHeaders(): HeadersInit {
  const token = typeof sessionStorage !== 'undefined' ? (sessionStorage.getItem('csrf_token') ?? '') : '';
  return { 'Content-Type': 'application/json', 'X-CSRF-Token': token };
}

export const api = {
  me: () => apiFetch<{ user: { id: string; email: string; role: string } }>('/api/v1/auth/me'),
  dashboard: () => apiFetch<DashboardOut>('/api/v1/dashboard'),
  investigations: (skip = 0, limit = 50) =>
    apiFetch<PageOut<Investigation>>(`/api/v1/investigations?skip=${skip}&limit=${limit}`),
  section: (endpoint: string, skip = 0, limit = 50) =>
    apiFetch<PageOut<unknown> | unknown[]>(`/api/v1/${endpoint}?skip=${skip}&limit=${limit}`),
};
