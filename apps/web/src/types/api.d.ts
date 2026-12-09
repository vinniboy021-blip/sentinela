/**
 * Types gerados automaticamente da OpenAPI spec do backend.
 * Para regenerar: npm run types:generate (requer API rodando em localhost:8000)
 *
 * Gerado via openapi-typescript — não editar manualmente.
 */

// Este arquivo é sobrescrito por `npm run types:generate`.
// Tipos manuais temporários abaixo — serão substituídos na próxima geração.

export interface Investigation {
  id: string;
  title: string;
  objective: string;
  scope: string;
  status: string;
  owner_id: string;
  created_at: string;
  updated_at: string;
}

export interface Entity {
  id: string;
  investigation_id: string;
  type: string;
  canonical_value: string;
  label: string;
  attributes: Record<string, unknown>;
  created_at: string;
}

export interface Observation {
  id: string;
  investigation_id: string;
  connector_id: string;
  entity_id: string | null;
  source_url: string;
  source_name: string;
  acquisition_method: string;
  collected_at: string;
  external_id: string;
  fingerprint: string;
  data: Record<string, unknown>;
}

export interface Alert {
  id: string;
  investigation_id: string;
  monitor_id: string | null;
  observation_id: string | null;
  event_type: string;
  title: string;
  details: Record<string, unknown>;
  dedupe_key: string;
  is_read: boolean;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  role: "admin" | "analyst" | "viewer";
  is_active: boolean;
  created_at: string;
}

export interface PageOut<T> {
  items: T[];
  total: number;
}

export interface DashboardOut {
  investigations: number;
  observations: number;
  alerts: number;
  entities: number;
  jobs_failed: number;
  connectors_healthy: number;
}
