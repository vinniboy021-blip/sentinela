'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { use, useState } from 'react';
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

const PAGE_SIZE = 50;

export default function Section({ params }: { params: Promise<{ section: string }> }) {
  const { section } = use(params);
  const endpoint = SECTION_TO_ENDPOINT[section] ?? section;
  const title = section.replaceAll('-', ' ');
  const [skip, setSkip] = useState(0);
  const [prevEndpoint, setPrevEndpoint] = useState(endpoint);

  // Volta para a primeira página ao trocar de seção (ajuste de estado durante
  // o render, conforme recomendado pelo React, em vez de um efeito).
  if (endpoint !== prevEndpoint) {
    setPrevEndpoint(endpoint);
    setSkip(0);
  }

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['section', endpoint, skip],
    queryFn: () => api.section(endpoint, skip, PAGE_SIZE),
  });

  const items = Array.isArray(data) ? data : ((data as { items?: unknown[] })?.items ?? []);
  const total = Array.isArray(data) ? items.length : ((data as { total?: number })?.total ?? items.length);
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

  const rangeStart = total === 0 ? 0 : skip + 1;
  const rangeEnd = Math.min(skip + PAGE_SIZE, total);
  const hasPrev = skip > 0;
  const hasNext = skip + PAGE_SIZE < total;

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
            <>
              <pre>{JSON.stringify(items, null, 2)}</pre>
              <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginTop: '1rem' }}>
                <button onClick={() => setSkip((s) => Math.max(0, s - PAGE_SIZE))} disabled={!hasPrev}>
                  ← Anterior
                </button>
                <span className="muted">
                  {rangeStart}–{rangeEnd} de {total}
                </span>
                <button onClick={() => setSkip((s) => s + PAGE_SIZE)} disabled={!hasNext}>
                  Próxima →
                </button>
              </div>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
