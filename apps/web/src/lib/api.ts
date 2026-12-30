import type { DashboardOut, Investigation, PageOut } from '../types/api';

export class NetworkError extends Error {
  constructor(cause?: unknown) {
    super('Sem conexão com o servidor. Verifique sua rede.');
    this.name = 'NetworkError';
    if (cause) this.cause = cause;
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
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

function csrfToken(): string {
  return typeof sessionStorage !== 'undefined' ? (sessionStorage.getItem('csrf_token') ?? '') : '';
}

/** Envia JSON com o token CSRF da sessão (POST/PATCH/PUT). */
export function send<T>(method: 'POST' | 'PATCH' | 'PUT', path: string, body?: unknown): Promise<T> {
  return apiFetch<T>(path, {
    method,
    headers: csrfHeaders(),
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

/** Upload multipart; o navegador define o Content-Type com o boundary. */
export function sendForm<T>(path: string, form: FormData): Promise<T> {
  return apiFetch<T>(path, { method: 'POST', headers: { 'X-CSRF-Token': csrfToken() }, body: form });
}

/** Mensagem legível para qualquer erro lançado por apiFetch/send (inclui o `detail` da API). */
export async function describeError(error: unknown): Promise<string> {
  if (error instanceof NetworkError) return error.message;
  if (error instanceof Response) {
    if (error.status === 401) return 'Sessão expirada. Faça login novamente.';
    if (error.status === 403) return 'Acesso não autorizado.';
    const body = await error.json().catch(() => null);
    const detail = body?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
    return `Erro ${error.status}.`;
  }
  return 'Erro inesperado.';
}

export interface SectionOptions {
  page?: number;
  limit?: number;
  /** Nome do parâmetro de deslocamento: a API usa `skip` em core e `offset` em coleta/inteligência. */
  pageParam?: 'skip' | 'offset';
  params?: Record<string, string>;
}

export const api = {
  me: () => apiFetch<{ user: { id: string; email: string; role: string } }>('/api/v1/auth/me'),
  dashboard: () => apiFetch<DashboardOut>('/api/v1/dashboard'),
  investigations: (skip = 0, limit = 50) =>
    apiFetch<PageOut<Investigation>>(`/api/v1/investigations?skip=${skip}&limit=${limit}`),
  section: (
    endpoint: string,
    { page = 0, limit = 50, pageParam = 'skip', params = {} }: SectionOptions = {},
  ) => {
    const query = new URLSearchParams({ ...params, [pageParam]: String(page), limit: String(limit) });
    return apiFetch<PageOut<unknown> | unknown[]>(`/api/v1/${endpoint}?${query}`);
  },
};
