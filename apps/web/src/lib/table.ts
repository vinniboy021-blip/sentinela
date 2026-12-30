export type Row = Record<string, unknown>;

// Colunas mais informativas primeiro; o restante entra na ordem em que aparece.
const PREFERRED = [
  'title', 'label', 'email', 'name', 'filename', 'canonical_value', 'type', 'kind', 'query',
  'connector_id', 'platform', 'identifier', 'event_type', 'rule', 'score', 'status', 'role',
  'enabled', 'is_active', 'format', 'interval_seconds', 'cron', 'size_bytes', 'created_at',
];

// Chaves estrangeiras (UUIDs) só poluem a tabela; connector_id é legível e útil.
const isHidden = (key: string) => key === 'id' || (key.endsWith('_id') && key !== 'connector_id');

const isScalar = (value: unknown) => value === null || ['string', 'number', 'boolean'].includes(typeof value);

/** Escolhe até `max` colunas escalares; objetos, listas e chaves estrangeiras ficam fora da tabela. */
export function inferColumns(rows: Row[], max = 7): string[] {
  const keys: string[] = [];
  for (const row of rows.slice(0, 25)) {
    for (const key of Object.keys(row)) {
      if (!isHidden(key) && !keys.includes(key) && isScalar(row[key])) keys.push(key);
    }
  }
  const rank = (key: string) => {
    const index = PREFERRED.indexOf(key);
    return index === -1 ? PREFERRED.length : index;
  };
  return [...keys].sort((a, b) => rank(a) - rank(b) || keys.indexOf(a) - keys.indexOf(b)).slice(0, max);
}

export function columnLabel(key: string): string {
  return key.replaceAll('_', ' ');
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}T/;

export function formatCell(value: unknown, limit = 80): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Sim' : 'Não';
  if (typeof value === 'string' && ISO_DATE.test(value)) {
    const date = new Date(value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`);
    if (!Number.isNaN(date.getTime())) return date.toLocaleString('pt-BR');
  }
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value);
  return text.length > limit ? `${text.slice(0, limit - 1)}…` : text;
}
