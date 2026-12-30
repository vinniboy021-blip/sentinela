import { describe, expect, it } from 'vitest';
import { columnLabel, formatCell, inferColumns } from './table';

describe('inferColumns', () => {
  it('prefers informative scalar columns and drops id and nested values', () => {
    const rows = [
      { id: '1', created_at: '2026-01-01T00:00:00Z', data: { big: 'object' }, title: 'A', status: 'open', extra: 1 },
    ];
    const columns = inferColumns(rows);
    expect(columns[0]).toBe('title');
    expect(columns).toContain('status');
    expect(columns).not.toContain('id');
    expect(columns).not.toContain('data');
  });

  it('hides foreign-key ids but keeps connector_id', () => {
    const columns = inferColumns([{ investigation_id: 'x', source_entity_id: 'y', connector_id: 'github', rule: 'r' }]);
    expect(columns).toEqual(['connector_id', 'rule']);
  });

  it('drops columns that are empty in every row', () => {
    expect(inferColumns([{ title: 'a', cron: null }, { title: 'b', cron: '' }])).toEqual(['title']);
  });

  it('caps the number of columns', () => {
    const row = Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`k${i}`, i]));
    expect(inferColumns([row], 5)).toHaveLength(5);
  });

  it('includes columns that only appear in later rows', () => {
    expect(inferColumns([{ title: 'a' }, { title: 'b', status: 'x' }])).toEqual(['title', 'status']);
  });
});

describe('formatCell', () => {
  it('formats empty values, booleans and long text', () => {
    expect(formatCell(null)).toBe('—');
    expect(formatCell('')).toBe('—');
    expect(formatCell(true)).toBe('Sim');
    expect(formatCell(false)).toBe('Não');
    expect(formatCell('x'.repeat(100), 10)).toBe(`${'x'.repeat(9)}…`);
    expect(formatCell({ a: 1 })).toBe('{"a":1}');
  });

  it('treats timestamps without timezone as UTC', () => {
    const naive = formatCell('2026-12-22T15:45:21.292449');
    expect(naive).toBe(formatCell('2026-12-22T15:45:21.292449Z'));
    expect(naive).not.toContain('T');
  });
});

describe('columnLabel', () => {
  it('translates known keys and humanizes the rest', () => {
    expect(columnLabel('interval_seconds')).toBe('Intervalo (s)');
    expect(columnLabel('some_new_field')).toBe('some new field');
  });
});
