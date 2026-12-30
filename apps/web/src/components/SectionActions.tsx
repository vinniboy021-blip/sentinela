'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { type FormEvent, type ReactNode, useState } from 'react';
import { api, describeError, send, sendForm } from '../lib/api';
import type { Row } from '../lib/table';

type Notify = (message: string, isError?: boolean) => void;

interface Props {
  section: string;
  endpoint: string;
  investigationId: string;
  notify: Notify;
}

const ENTITY_TYPES = ['domain', 'ip', 'email', 'username', 'url', 'organization', 'sha256'];
const smallButton = { fontSize: '0.8em', padding: '0.2rem 0.6rem', marginRight: '0.4rem' } as const;

function useRefresh(endpoint: string) {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ['section', endpoint] });
}

function useConnectors(enabled: boolean) {
  const query = useQuery({
    queryKey: ['section', 'connectors', 'select'],
    queryFn: () => api.section('connectors', { limit: 200 }),
    enabled,
  });
  const items = (Array.isArray(query.data) ? query.data : (query.data?.items ?? [])) as Row[];
  return items.filter((connector) => connector.enabled !== false);
}

async function run(action: () => Promise<unknown>, notify: Notify, success: string, refresh: () => unknown) {
  try {
    await action();
    notify(success);
    await refresh();
  } catch (error) {
    notify(await describeError(error), true);
  }
}

function Form({ onSubmit, children, submit }: { onSubmit: () => void; children: ReactNode; submit: string }) {
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        onSubmit();
      }}
      style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: '1rem' }}
    >
      {children}
      <button type="submit">{submit}</button>
    </form>
  );
}

/** Formulário de criação exibido acima da lista, conforme a seção. */
export function CreateForm({ section, endpoint, investigationId, notify }: Props) {
  const refresh = useRefresh(endpoint);
  const connectors = useConnectors(section === 'monitors' || section === 'jobs');
  const [text, setText] = useState('');
  const [extra, setExtra] = useState('');
  const [choice, setChoice] = useState('');
  const [file, setFile] = useState<File | null>(null);

  const done = () => {
    setText('');
    setExtra('');
    setFile(null);
  };

  if (!investigationId) return null;

  if (section === 'evidence') {
    return (
      <Form
        submit="Enviar evidência"
        onSubmit={() => {
          if (!file) return notify('Selecione um arquivo.', true);
          const form = new FormData();
          form.set('investigation_id', investigationId);
          form.set('file', file);
          if (text) form.set('notes', text);
          void run(() => sendForm('/api/v1/evidence', form), notify, 'Evidência enviada.', refresh).then(done);
        }}
      >
        <label>Arquivo<br /><input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
        <label>Notas<br /><input value={text} onChange={(e) => setText(e.target.value)} /></label>
      </Form>
    );
  }
  if (section === 'reports') {
    return (
      <Form
        submit="Gerar relatório"
        onSubmit={() =>
          void run(
            () => send('POST', '/api/v1/reports', { investigation_id: investigationId, title: text || undefined, format: choice || 'json' }),
            notify, 'Relatório gerado.', refresh,
          ).then(done)
        }
      >
        <label>Título<br /><input value={text} onChange={(e) => setText(e.target.value)} placeholder="Relatório de investigação" /></label>
        <label>Formato<br />
          <select value={choice || 'json'} onChange={(e) => setChoice(e.target.value)}>
            <option value="json">JSON</option><option value="csv">CSV</option><option value="md">Markdown</option>
          </select>
        </label>
      </Form>
    );
  }
  if (section === 'entities') {
    return (
      <Form
        submit="Criar entidade"
        onSubmit={() =>
          void run(
            () => send('POST', '/api/v1/entities', { investigation_id: investigationId, type: choice || ENTITY_TYPES[0], canonical_value: text }),
            notify, 'Entidade criada.', refresh,
          ).then(done)
        }
      >
        <label>Tipo<br />
          <select value={choice || ENTITY_TYPES[0]} onChange={(e) => setChoice(e.target.value)}>
            {ENTITY_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
          </select>
        </label>
        <label>Valor<br /><input required value={text} onChange={(e) => setText(e.target.value)} /></label>
      </Form>
    );
  }
  if (section === 'monitors' || section === 'jobs') {
    const connectorId = choice || String(connectors[0]?.id ?? '');
    const isMonitor = section === 'monitors';
    return (
      <Form
        submit={isMonitor ? 'Criar monitor' : 'Iniciar coleta'}
        onSubmit={() =>
          void run(
            () =>
              isMonitor
                ? send('POST', '/api/v1/monitors', {
                    investigation_id: investigationId, connector_id: connectorId, query: text,
                    interval_seconds: Number(extra) || 3600,
                  })
                : send('POST', '/api/v1/jobs', { investigation_id: investigationId, connector_id: connectorId, query: text }),
            notify, isMonitor ? 'Monitor criado.' : 'Coleta enfileirada.', refresh,
          ).then(done)
        }
      >
        <label>Fonte<br />
          <select value={connectorId} onChange={(e) => setChoice(e.target.value)}>
            {connectors.map((c) => <option key={String(c.id)} value={String(c.id)}>{String(c.name ?? c.id)}</option>)}
          </select>
        </label>
        <label>Consulta<br /><input required value={text} onChange={(e) => setText(e.target.value)} /></label>
        {isMonitor && (
          <label>Intervalo (s)<br />
            <input type="number" min={60} value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="3600" />
          </label>
        )}
      </Form>
    );
  }
  if (section === 'correlations') {
    return (
      <Form
        submit="Sugerir correlações"
        onSubmit={() =>
          void run(
            () => send('POST', '/api/v1/correlations/suggest', { investigation_id: investigationId }),
            notify, 'Sugestões geradas a partir das entidades da investigação.', refresh,
          )
        }
      >
        <span className="muted">Compara as entidades da investigação; nada é confirmado automaticamente.</span>
      </Form>
    );
  }
  return null;
}

/** Ações por linha (baixar, verificar, pausar, cancelar, revisar...). */
export function RowActions({ section, endpoint, row, notify }: Omit<Props, 'investigationId'> & { row: Row }) {
  const refresh = useRefresh(endpoint);
  const [decision, setDecision] = useState<'confirmed' | 'rejected' | null>(null);
  const [notes, setNotes] = useState('');
  const id = String(row.id);
  const act = (action: () => Promise<unknown>, success: string) => () => void run(action, notify, success, refresh);

  switch (section) {
    case 'evidence':
      return (
        <>
          <a href={`/api/v1/evidence/${id}/download`} style={smallButton}>Baixar</a>
          <button style={smallButton} onClick={act(async () => {
            const result = await send<{ valid: boolean }>('POST', `/api/v1/evidence/${id}/verify`);
            if (!result.valid) throw new Error('integridade');
          }, 'Integridade (SHA-256) confirmada.')}>Verificar</button>
        </>
      );
    case 'reports':
      return <a href={`/api/v1/reports/${id}/download`} style={smallButton}>Baixar</a>;
    case 'alerts':
      return row.is_read ? null : (
        <button style={smallButton} onClick={act(() => send('PATCH', `/api/v1/alerts/${id}`), 'Alerta marcado como lido.')}>
          Marcar como lido
        </button>
      );
    case 'monitors':
      return (
        <>
          <button style={smallButton} onClick={act(() => send('PATCH', `/api/v1/monitors/${id}`, { enabled: !row.enabled }), row.enabled ? 'Monitor pausado.' : 'Monitor retomado.')}>
            {row.enabled ? 'Pausar' : 'Retomar'}
          </button>
          {Boolean(row.enabled) && (
            <button style={smallButton} onClick={act(() => send('POST', `/api/v1/monitors/${id}/run`), 'Coleta iniciada.')}>
              Executar agora
            </button>
          )}
        </>
      );
    case 'jobs': {
      const active = ['pending', 'queued', 'running'].includes(String(row.status));
      const retryable = ['failed', 'dead_letter', 'cancelled'].includes(String(row.status));
      return (
        <>
          {active && <button style={smallButton} onClick={act(() => send('POST', `/api/v1/jobs/${id}/cancel`), 'Coleta cancelada.')}>Cancelar</button>}
          {retryable && <button style={smallButton} onClick={act(() => send('POST', `/api/v1/jobs/${id}/retry`), 'Coleta reenviada.')}>Reenviar</button>}
        </>
      );
    }
    case 'correlations': {
      if (decision) {
        const submit = () => {
          if (decision === 'confirmed' && !notes.trim()) return notify('Confirmar exige uma justificativa.', true);
          void run(() => send('POST', `/api/v1/correlations/${id}/review`, { decision, notes }), notify,
            decision === 'confirmed' ? 'Associação confirmada.' : 'Associação rejeitada.', refresh)
            .then(() => { setDecision(null); setNotes(''); });
        };
        return (
          <form onSubmit={(event: FormEvent) => { event.preventDefault(); submit(); }} style={{ display: 'flex', gap: '0.4rem' }}>
            <input
              autoFocus
              style={{ width: '16rem' }}
              aria-label="Justificativa da revisão"
              placeholder={decision === 'confirmed' ? 'Justificativa (obrigatória)' : 'Motivo (opcional)'}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
            <button type="submit" style={smallButton}>Salvar</button>
            <button type="button" style={smallButton} onClick={() => { setDecision(null); setNotes(''); }}>Cancelar</button>
          </form>
        );
      }
      return (
        <>
          <button style={smallButton} onClick={() => setDecision('confirmed')}>Confirmar</button>
          <button style={smallButton} onClick={() => setDecision('rejected')}>Rejeitar</button>
        </>
      );
    }
    default:
      return null;
  }
}

export const ACTION_SECTIONS = new Set(['evidence', 'reports', 'alerts', 'monitors', 'jobs', 'correlations']);
