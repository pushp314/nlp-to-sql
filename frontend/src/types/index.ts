export type DbType = 'sqlite' | 'mysql';

export type RetrievalMode =
  | 'hybrid'
  | 'structure_only'
  | 'graph_only'
  | 'random'
  | 'zero_shot';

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
  error_category?: string;
  error: string | null;
}

export interface RetrievedDemo {
  example_id: string;
  source_split: string;
  db_id: string;
  question: string;
  sql: string;
  struct_score: number;
  graph_score: number;
  hybrid_score: number;
  selection_reason: string;
}

export interface RetrievalDetails {
  retrieval_mode: RetrievalMode | string;
  selected_examples: RetrievedDemo[];
  sketch_sql: string;
  sketch_fallback_used: boolean;
  sketch_parse_error: string | null;
  gnn_encoder_status: string;
  model_calls_breakdown: {
    sketch: number;
    generation: number;
    repair: number;
  };
  prompt_tokens: number;
  weights: {
    w_struct: number;
    w_graph: number;
    top_k: number;
  };
  reward_info?: {
    alpha: number;
    beta: number;
    threshold: number;
    execution_accuracy: number | null;
    normalized_cost: number;
    reward: number | null;
    semantic_correctness: string;
  } | null;
}

export interface NLQuery {
  id: number;
  connection?: number | null;
  natural_language_query: string;
  sql_query: string;
  explanation?: string;
  reasoning?: string;
  model_used?: string;
  retrieval_mode?: string;
  linked_tables?: string[];
  selected_examples?: RetrievedDemo[];
  repair_attempts?: number;
  model_calls?: number;
  prompt_tokens?: number;
  latency_ms?: number;
  is_read_only?: boolean;
  error_category?: string;
  stopping_reason?: string;
  semantic_correctness?: string;
  validation?: SQLValidation;
  attempt_trace?: AttemptTrace[];
  retrieval_details?: RetrievalDetails;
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
  results?: Record<string, unknown>[];
  columns?: string[];
  row_count?: number;
  affected_rows?: number;
  message?: string;
  executed_sql?: string;
  error_category?: string;
  validation?: SQLValidation;
  error?: string;
}

export interface SchemaColumn {
  Field: string;
  Type: string;
  Null?: string;
  Key?: string;
  Default?: string | null;
  Extra?: string;
}

export interface DatabaseSchema {
  db_type?: DbType;
  tables: {
    [tableName: string]: {
      columns: SchemaColumn[];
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
