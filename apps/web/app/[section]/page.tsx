'use client';

import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { use, useState } from 'react';
import DataTable from '../../src/components/DataTable';
import { ACTION_SECTIONS, CreateForm, RowActions } from '../../src/components/SectionActions';
import { NetworkError, api } from '../../src/lib/api';
import type { Row } from '../../src/lib/table';

interface SectionConfig {
  endpoint: string;
  pageParam: 'skip' | 'offset';
  /** O endpoint exige `investigation_id`; a página mostra um seletor. */
  needsInvestigation?: boolean;
}

const SECTIONS: Record<string, SectionConfig> = {
  investigations: { endpoint: 'investigations', pageParam: 'skip' },
  alerts: { endpoint: 'alerts', pageParam: 'skip' },
  evidence: { endpoint: 'evidence', pageParam: 'offset', needsInvestigation: true },
  reports: { endpoint: 'reports', pageParam: 'offset', needsInvestigation: true },
  monitors: { endpoint: 'monitors', pageParam: 'offset', needsInvestigation: true },
  jobs: { endpoint: 'jobs', pageParam: 'offset', needsInvestigation: true },
  correlations: { endpoint: 'correlations', pageParam: 'offset', needsInvestigation: true },
  entities: { endpoint: 'entities', pageParam: 'skip', needsInvestigation: true },
  results: { endpoint: 'observations', pageParam: 'skip', needsInvestigation: true },
  sources: { endpoint: 'connectors', pageParam: 'skip' },
  admin: { endpoint: 'admin/users', pageParam: 'skip' },
};

const TITLES: Record<string, string> = {
  investigations: 'Investigações', alerts: 'Alertas', evidence: 'Evidências', reports: 'Relatórios',
  monitors: 'Monitoramento', jobs: 'Coletas', correlations: 'Correlações', entities: 'Entidades',
  results: 'Observações', sources: 'Fontes OSINT', admin: 'Administração',
};

const PAGE_SIZE = 50;

type InvestigationOption = { id: string; title: string };

export default function Section({ params }: { params: Promise<{ section: string }> }) {
  const { section } = use(params);
  const config = SECTIONS[section] ?? { endpoint: section, pageParam: 'skip' as const };
  const { endpoint, pageParam, needsInvestigation = false } = config;
  const title = TITLES[section] ?? section.replaceAll('-', ' ');

  const [chosen, setChosen] = useState('');
  const [skip, setSkip] = useState(0);
  const [feedback, setFeedback] = useState<{ message: string; isError: boolean } | null>(null);

  // A chave 'section' mantém a invalidação por prefixo usada nas telas de criação.
  const picker = useQuery({
    queryKey: ['section', 'investigations', 'picker'],
    queryFn: () => api.investigations(0, 200),
    enabled: needsInvestigation,
  });
  const options = (picker.data?.items ?? []) as InvestigationOption[];
  const investigationId = needsInvestigation ? chosen || options[0]?.id || '' : '';

  // Volta para a primeira página ao trocar de seção ou de investigação (ajuste de
  // estado durante o render, como recomenda o React, em vez de um efeito).
  const scope = `${endpoint}|${investigationId}`;
  const [prevScope, setPrevScope] = useState(scope);
  if (scope !== prevScope) {
    setPrevScope(scope);
    setSkip(0);
    setFeedback(null);
  }

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['section', endpoint, investigationId, skip],
    queryFn: () =>
      api.section(endpoint, {
        page: skip,
        limit: PAGE_SIZE,
        pageParam,
        params: investigationId ? { investigation_id: investigationId } : {},
      }),
    enabled: !needsInvestigation || investigationId !== '',
  });

  const notify = (message: string, isError = false) => setFeedback({ message, isError });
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
  const waitingForInvestigation = needsInvestigation && investigationId === '';

  return (
    <div className="shell">
      <aside className="side">
        <Link href="/dashboard">← Dashboard</Link>
      </aside>
      <main className="main" style={{ minWidth: 0 }}>
        <h1>{title}</h1>
        <div className="card">
          {needsInvestigation && (
            <p>
              <label>
                Investigação
                <br />
                <select
                  value={investigationId}
                  onChange={(e) => setChosen(e.target.value)}
                  disabled={options.length === 0}
                >
                  {options.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.title}
                    </option>
                  ))}
                </select>
              </label>
            </p>
          )}
          {feedback && (
            <p role={feedback.isError ? 'alert' : 'status'} className={feedback.isError ? 'error' : undefined}
              style={feedback.isError ? undefined : { color: 'var(--color-success, #4ade80)' }}>
              {feedback.message}
            </p>
          )}
          {investigationId && (
            <CreateForm key={section} section={section} endpoint={endpoint} investigationId={investigationId} notify={notify} />
          )}
          {waitingForInvestigation && picker.isLoading && <p className="muted">Carregando…</p>}
          {waitingForInvestigation && !picker.isLoading && (
            <p>
              {picker.isError
                ? 'Não foi possível carregar as investigações.'
                : 'Nenhuma investigação disponível. '}
              {!picker.isError && <Link href="/investigations/new">Criar investigação</Link>}
            </p>
          )}
          {!waitingForInvestigation && isLoading && <p className="muted">Carregando…</p>}
          {isError && <p role="alert" className="error">{errorMsg}</p>}
          {!waitingForInvestigation && !isLoading && !isError && items.length === 0 && (
            <p>Nenhum registro disponível.</p>
          )}
          {!isLoading && items.length > 0 && (
            <>
              <DataTable
                rows={items as Row[]}
                actions={
                  ACTION_SECTIONS.has(section)
                    ? (row) => <RowActions section={section} endpoint={endpoint} row={row} notify={notify} />
                    : undefined
                }
              />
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
