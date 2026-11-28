export type DbType = 'sqlite' | 'mysql';

export interface DatabaseConnection {
  id: number;
  name: string;
  db_type: DbType;
  host: string;
  port: number;
  database: string;
  username: string;
  password?: string;
  is_sample?: boolean;
  created_at: string;
}

export interface SQLValidation {
  is_valid: boolean;
  is_read_only: boolean;
  requires_confirmation: boolean;
  statement_type: string;
  sanitized_sql: string;
  warnings: string[];
  error: string | null;
}

export interface AttemptTrace {
  attempt: number;
  sql: string;
  ast_valid: boolean;
  error: string | null;
}

export interface NLQuery {
  id: number;
  connection?: number | null;
  natural_language_query: string;
  sql_query: string;
  explanation?: string;
  reasoning?: string;
  model_used?: string;
  linked_tables?: string[];
  repair_attempts?: number;
  latency_ms?: number;
  is_read_only?: boolean;
  validation?: SQLValidation;
  attempt_trace?: AttemptTrace[];
  created_at: string;
}

export interface LocalModel {
  name: string;
  parameter_size: string;
  quantization: string;
  family: string;
  size_gb: number;
}

export interface QueryResult {
  results?: Record<string, any>[];
  columns?: string[];
  row_count?: number;
  affected_rows?: number;
  message?: string;
  executed_sql?: string;
  validation?: SQLValidation;
  error?: string;
}

export interface DatabaseSchema {
  db_type?: DbType;
  tables: {
    [tableName: string]: {
      columns: any[];
      primary_keys: string[];
    };
  };
  relationships: Relationship[];
  error?: string;
}

export interface Relationship {
  source_table: string;
  source_column: string;
  target_table: string;
  target_column: string;
}
