'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { api } from '../../src/lib/api';

const NAV_ALL: [string, string][] = [
  ['Investigações', '/investigations'],
  ['Fontes OSINT', '/sources'],
  ['Monitoramento', '/monitors'],
  ['Coletas', '/jobs'],
  ['Observações', '/results'],
  ['Entidades', '/entities'],
  ['Correlações', '/correlations'],
  ['Grafo', '/graph'],
  ['Evidências', '/evidence'],
  ['Alertas', '/alerts'],
  ['Relatórios', '/reports'],
];

const CARD_LABELS: Record<string, string> = {
  investigations: 'Investigações',
  observations: 'Observações',
  alerts: 'Alertas não lidos',
  entities: 'Entidades',
  jobs_failed: 'Coletas com falha',
  connectors_healthy: 'Fontes saudáveis',
};

const NAV_ADMIN: [string, string][] = [['Administração', '/admin']];

export default function Dashboard() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const meQuery = useQuery({ queryKey: ['me'], queryFn: api.me });
  const dashQuery = useQuery({ queryKey: ['dashboard'], queryFn: api.dashboard });

  useEffect(() => {
    if (meQuery.error instanceof Response && meQuery.error.status === 401) {
      router.push('/login');
    }
  }, [meQuery.error, router]);

  const user = meQuery.data?.user ?? null;
  const data = dashQuery.data ?? {};
  const isAdmin = user?.role === 'admin';
  const isAnalyst = user?.role === 'analyst' || isAdmin;
  const navItems = [...NAV_ALL, ...(isAdmin ? NAV_ADMIN : [])];

  return (
    <div className="shell">
      <aside className="side">
        <h2>Sentinela</h2>
        {user && (
          <div style={{ fontSize: '0.8em', marginBottom: '1rem', opacity: 0.7 }}>
            <div>{user.email}</div>
            <div style={{ textTransform: 'capitalize' }}>{rolePtBr(user.role)}</div>
          </div>
        )}
        <nav>
          {navItems.map(([label, href]) => (
            <Link key={href} href={href}>{label}</Link>
          ))}
        </nav>
        <div style={{ marginTop: 'auto', paddingTop: '1rem' }}>
          <button
            style={{ background: 'none', border: 'none', color: '#94a3b8', fontSize: '0.85em', cursor: 'pointer', padding: 0 }}
            onClick={async () => {
              const csrf = sessionStorage.getItem('csrf_token') ?? '';
              await fetch('/api/v1/auth/logout', {
                method: 'POST',
                credentials: 'include',
                headers: { 'X-CSRF-Token': csrf },
              });
              sessionStorage.removeItem('csrf_token');
              queryClient.clear();
              router.push('/login');
            }}>
            Sair
          </button>
        </div>
      </aside>
      <main className="main">
        <h1>Dashboard</h1>
        <p className="muted">Visão operacional das investigações autorizadas.</p>
        {dashQuery.isError && (
          <p role="alert" className="error">Não foi possível carregar o painel.</p>
        )}
        {dashQuery.isLoading && <p className="muted">Carregando…</p>}
        <div className="grid">
          {Object.entries(data).map(([key, value]) => (
            <div className="card" key={key}>
              <h3>{CARD_LABELS[key] ?? key}</h3>
              <strong>{String(value)}</strong>
            </div>
          ))}
        </div>
        {isAnalyst && (
          <div className="card">
            <h2>Próximos passos</h2>
            <Link href="/investigations/new">Criar investigação</Link>
          </div>
        )}
        {!isAnalyst && user && (
          <div className="card">
            <p className="muted">Sua conta é somente leitura. Contacte um administrador para obter permissões de edição.</p>
          </div>
        )}
      </main>
    </div>
  );
}

function rolePtBr(role: string): string {
  const map: Record<string, string> = {
    admin: 'Administrador',
    analyst: 'Analista',
    viewer: 'Visualizador',
  };
  return map[role] ?? role;
}
