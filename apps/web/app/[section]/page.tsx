'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { use } from 'react';
import { NetworkError, api } from '../../src/lib/api';

const SECTION_TO_ENDPOINT: Record<string, string> = {
  investigations: 'investigations',
  alerts: 'alerts',
  evidence: 'evidence',
  reports: 'reports',
  monitors: 'monitors',
  entities: 'entities',
  results: 'observations',
  sources: 'connectors',
  admin: 'admin/users',
};

export default function Section({ params }: { params: Promise<{ section: string }> }) {
  const { section } = use(params);
  const endpoint = SECTION_TO_ENDPOINT[section] ?? section;
  const title = section.replaceAll('-', ' ');

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['section', endpoint],
    queryFn: () => api.section(endpoint),
  });

  const items = Array.isArray(data) ? data : ((data as { items?: unknown[] })?.items ?? []);
  const errorMsg =
    error instanceof NetworkError
      ? error.message
      : error instanceof Response
        ? error.status === 401
          ? 'Sessão expirada. Faça login novamente.'
          : error.status === 403
            ? 'Acesso não autorizado.'
            : `Erro ${error.status} ao carregar dados.`
        : isError
          ? 'Erro ao carregar dados.'
          : '';

  return (
    <div className="shell">
      <aside className="side">
        <Link href="/dashboard">← Dashboard</Link>
      </aside>
      <main className="main">
        <h1 style={{ textTransform: 'capitalize' }}>{title}</h1>
        <div className="card">
          <p className="muted">
            Dados persistidos no backend. Selecione uma investigação para filtrar os resultados.
          </p>
          {isLoading && <p className="muted">Carregando…</p>}
          {isError && <p role="alert" className="error">{errorMsg}</p>}
          {!isLoading && !isError && items.length === 0 && (
            <p>Nenhum registro disponível.</p>
          )}
          {!isLoading && items.length > 0 && (
            <pre>{JSON.stringify(items, null, 2)}</pre>
          )}
        </div>
      </main>
    </div>
  );
}
