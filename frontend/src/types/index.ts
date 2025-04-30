export interface DatabaseConnection {
  id: number;
  name: string;
  host: string;
  port: number;
  database: string;
  username: string;
  password?: string;
  created_at: string;
}

export interface NLQuery {
  id: number;
  natural_language_query: string;
  sql_query: string;
  created_at: string;
}

export interface QueryResult {
  results?: any[];
  columns?: string[];
  row_count?: number;
  affected_rows?: number;
  message?: string;
  error?: string;
}

export interface DatabaseSchema {
  tables: {
    [tableName: string]: {
      columns: any[];
      primary_keys: string[];
    }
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