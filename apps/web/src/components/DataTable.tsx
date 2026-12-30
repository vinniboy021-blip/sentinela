import type { ReactNode } from 'react';
import { type Row, columnLabel, formatCell, inferColumns } from '../lib/table';

const cell = { padding: '0.5rem 0.75rem' } as const;

export default function DataTable({
  rows,
  actions,
}: {
  rows: Row[];
  actions?: (row: Row) => ReactNode;
}) {
  // Com coluna de ações, menos colunas de dados para a tabela caber sem rolagem horizontal.
  const columns = inferColumns(rows, actions ? 4 : 7);
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.9em' }}>
        <thead>
          <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.1)', textAlign: 'left' }}>
            {columns.map((key) => (
              <th key={key} style={cell}>{columnLabel(key)}</th>
            ))}
            {actions && <th style={cell}>Ações</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={String(row.id ?? index)} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
              {columns.map((key) => (
                <td key={key} style={cell} title={typeof row[key] === 'string' ? String(row[key]) : undefined}>
                  {formatCell(row[key], key === 'sha256' ? 14 : 48)}
                </td>
              ))}
              {actions && <td style={{ ...cell, whiteSpace: 'nowrap' }}>{actions(row)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
