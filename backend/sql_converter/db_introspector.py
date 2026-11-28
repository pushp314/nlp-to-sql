import datetime
import decimal
import sqlite3
from typing import Any, Dict, List, Optional
import mysql.connector
from mysql.connector import Error as MySQLError

from .sql_validator import validate_sql


def _serialize_value(val: Any) -> Any:
    """Convert database driver values into JSON-serializable primitives."""
    if isinstance(val, decimal.Decimal):
        return float(val)
    if isinstance(val, (datetime.datetime, datetime.date, datetime.time)):
        return val.isoformat()
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val


def _quote_ident(ident: str, db_type: str) -> str:
    safe = ident.replace("`", "").replace('"', "")
    if db_type == "sqlite":
        return f'"{safe}"'
    return f"`{safe}`"


class DatabaseIntrospector:
    """Unified schema introspector and query executor for SQLite and MySQL."""

    def __init__(self, connection_params: Dict[str, Any]):
        self.connection_params = connection_params
        self.db_type = (connection_params.get("db_type") or "mysql").lower()
        self.connection = None

    def connect(self) -> bool:
        """Establish connection to the target database."""
        try:
            if self.db_type == "sqlite":
                db_path = self.connection_params.get("database", "")
                if not db_path:
                    return False
                self.connection = sqlite3.connect(db_path, timeout=10)
                self.connection.row_factory = sqlite3.Row
                self.connection.execute("PRAGMA foreign_keys = ON;")
                return True

            self.connection = mysql.connector.connect(
                host=self.connection_params.get("host", "localhost"),
                port=self.connection_params.get("port", 3306),
                user=self.connection_params.get("username", ""),
                password=self.connection_params.get("password", ""),
                database=self.connection_params.get("database", ""),
                connection_timeout=10,
            )
            return True
        except (MySQLError, sqlite3.Error) as exc:
            print(f"Error connecting to {self.db_type} database: {exc}")
            self.connection = None
            return False

    def disconnect(self) -> None:
        """Close the database connection safely."""
        if not self.connection:
            return
        try:
            if self.db_type == "sqlite":
                self.connection.close()
            elif self.connection.is_connected():
                self.connection.close()
        finally:
            self.connection = None

    def get_tables(self) -> List[str]:
        """Get list of user tables in the database."""
        if not self.connection:
            return []

        cursor = self.connection.cursor()
        if self.db_type == "sqlite":
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            )
        else:
            cursor.execute("SHOW TABLES")
        tables = [row[0] for row in cursor.fetchall()]
        cursor.close()
        return tables

    def get_table_columns(self, table_name: str) -> List[Dict[str, Any]]:
        """Get normalized column metadata matching DESCRIBE format."""
        if not self.connection:
            return []

        quoted = _quote_ident(table_name, self.db_type)
        if self.db_type == "sqlite":
            cursor = self.connection.cursor()
            cursor.execute(f"PRAGMA table_info({quoted})")
            rows = cursor.fetchall()
            cursor.close()
            columns = []
            for row in rows:
                # PRAGMA table_info: cid, name, type, notnull, dflt_value, pk
                columns.append(
                    {
                        "Field": row[1],
                        "Type": row[2] or "TEXT",
                        "Null": "NO" if row[3] else "YES",
                        "Key": "PRI" if row[5] else "",
                        "Default": row[4],
                        "Extra": "auto_increment" if row[5] and "INT" in (row[2] or "").upper() else "",
                    }
                )
            return columns

        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(f"DESCRIBE {quoted}")
        columns = cursor.fetchall()
        cursor.close()
        return columns

    def get_primary_keys(self, table_name: str) -> List[str]:
        """Get primary key columns for a specific table."""
        if not self.connection:
            return []

        if self.db_type == "sqlite":
            quoted = _quote_ident(table_name, self.db_type)
            cursor = self.connection.cursor()
            cursor.execute(f"PRAGMA table_info({quoted})")
            pks = [row[1] for row in cursor.fetchall() if row[5] > 0]
            cursor.close()
            return pks

        cursor = self.connection.cursor()
        cursor.execute(
            """
            SELECT COLUMN_NAME
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s
            AND TABLE_NAME = %s
            AND CONSTRAINT_NAME = 'PRIMARY'
            """,
            (self.connection_params["database"], table_name),
        )
        primary_keys = [pk[0] for pk in cursor.fetchall()]
        cursor.close()
        return primary_keys

    def get_foreign_keys(self) -> List[Dict[str, str]]:
        """Get foreign key relationships across all tables."""
        if not self.connection:
            return []

        if self.db_type == "sqlite":
            foreign_keys: List[Dict[str, str]] = []
            for table in self.get_tables():
                quoted = _quote_ident(table, self.db_type)
                cursor = self.connection.cursor()
                cursor.execute(f"PRAGMA foreign_key_list({quoted})")
                for row in cursor.fetchall():
                    # id, seq, table, from, to, on_update, on_delete, match
                    foreign_keys.append(
                        {
                            "source_table": table,
                            "source_column": row[3],
                            "target_table": row[2],
                            "target_column": row[4] or "id",
                        }
                    )
                cursor.close()
            return foreign_keys

        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                TABLE_NAME as source_table,
                COLUMN_NAME as source_column,
                REFERENCED_TABLE_NAME as target_table,
                REFERENCED_COLUMN_NAME as target_column
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s
            AND REFERENCED_TABLE_NAME IS NOT NULL
            """,
            (self.connection_params["database"],),
        )
        foreign_keys = cursor.fetchall()
        cursor.close()
        return foreign_keys

    def get_sample_rows(self, table_name: str, limit: int = 3) -> List[Dict[str, Any]]:
        """Fetch a small sample of rows to ground LLM value formatting."""
        if not self.connection:
            return []
        quoted = _quote_ident(table_name, self.db_type)
        try:
            if self.db_type == "sqlite":
                cursor = self.connection.cursor()
                cursor.execute(f"SELECT * FROM {quoted} LIMIT ?", (limit,))
                rows = [
                    {k: _serialize_value(row[k]) for k in row.keys()}
                    for row in cursor.fetchall()
                ]
                cursor.close()
                return rows

            cursor = self.connection.cursor(dictionary=True)
            cursor.execute(f"SELECT * FROM {quoted} LIMIT %s", (limit,))
            rows = [
                {k: _serialize_value(v) for k, v in row.items()}
                for row in cursor.fetchall()
            ]
            cursor.close()
            return rows
        except (MySQLError, sqlite3.Error):
            return []

    def get_database_schema(self, include_samples: bool = False) -> Dict[str, Any]:
        """Get complete database schema including tables, columns, FKs, and optional sample rows."""
        if not self.connect():
            return {"error": f"Failed to connect to {self.db_type} database"}

        try:
            schema: Dict[str, Any] = {
                "db_type": self.db_type,
                "tables": {},
                "relationships": [],
            }

            for table in self.get_tables():
                columns = self.get_table_columns(table)
                primary_keys = self.get_primary_keys(table)
                entry: Dict[str, Any] = {
                    "columns": columns,
                    "primary_keys": primary_keys,
                }
                if include_samples:
                    entry["sample_rows"] = self.get_sample_rows(table, limit=3)
                schema["tables"][table] = entry

            schema["relationships"] = self.get_foreign_keys()
            return schema
        finally:
            self.disconnect()

    @staticmethod
    def format_schema_as_ddl(
        schema: Dict[str, Any],
        tables_subset: Optional[List[str]] = None,
        include_samples: bool = True,
    ) -> str:
        """Render schema (or a linked subset) as clean SQL DDL + sample rows for LLM prompts."""
        tables = schema.get("tables", {})
        relationships = schema.get("relationships", [])
        target_tables = tables_subset if tables_subset else list(tables.keys())

        fk_by_table: Dict[str, List[Dict[str, str]]] = {}
        for rel in relationships:
            src = rel.get("source_table")
            if src in target_tables and rel.get("target_table") in target_tables:
                fk_by_table.setdefault(src, []).append(rel)

        blocks: List[str] = []
        for table_name in target_tables:
            table_data = tables.get(table_name)
            if not table_data:
                continue

            col_lines = []
            pks = set(table_data.get("primary_keys", []))
            for col in table_data.get("columns", []):
                nullable = "NULL" if col.get("Null") == "YES" else "NOT NULL"
                pk_tag = " PRIMARY KEY" if col["Field"] in pks else ""
                col_lines.append(f"  {col['Field']} {col.get('Type', 'TEXT')} {nullable}{pk_tag}")

            for fk in fk_by_table.get(table_name, []):
                col_lines.append(
                    f"  FOREIGN KEY ({fk['source_column']}) REFERENCES {fk['target_table']}({fk['target_column']})"
                )

            ddl = f"CREATE TABLE {table_name} (\n" + ",\n".join(col_lines) + "\n);"

            samples = table_data.get("sample_rows", []) if include_samples else []
            if samples:
                sample_lines = [f"-- Sample rows for {table_name}:"]
                for row in samples[:2]:
                    sample_lines.append(f"--   {row}")
                ddl += "\n" + "\n".join(sample_lines)

            blocks.append(ddl)

        return "\n\n".join(blocks)

    def explain_query(self, sql_query: str) -> Dict[str, Any]:
        """Dry-run SQL via EXPLAIN to catch missing tables/columns without executing writes."""
        if not self.connect():
            return {"valid": False, "error": f"Failed to connect to {self.db_type} database"}

        try:
            cursor = self.connection.cursor()
            if self.db_type == "sqlite":
                cursor.execute(f"EXPLAIN QUERY PLAN {sql_query}")
            else:
                cursor.execute(f"EXPLAIN {sql_query}")
            cursor.fetchall()
            cursor.close()
            return {"valid": True}
        except (MySQLError, sqlite3.Error) as exc:
            return {"valid": False, "error": str(exc)}
        finally:
            self.disconnect()

    def execute_query(self, sql_query: str, allow_mutations: bool = False) -> Dict[str, Any]:
        """Validate SQL AST and execute safely against the connected database."""
        validation = validate_sql(
            sql_query=sql_query,
            db_type=self.db_type,
            allow_mutations=allow_mutations,
        )
        if not validation.is_valid:
            return {
                "error": validation.error,
                "validation": validation.to_dict(),
            }

        safe_sql = validation.sanitized_sql

        if not self.connect():
            return {"error": f"Failed to connect to {self.db_type} database"}

        try:
            if self.db_type == "sqlite":
                cursor = self.connection.cursor()
                cursor.execute(safe_sql)

                if validation.is_read_only:
                    raw_rows = cursor.fetchall()
                    column_names = [desc[0] for desc in (cursor.description or [])]
                    results = [
                        {col: _serialize_value(row[idx]) for idx, col in enumerate(column_names)}
                        for row in raw_rows
                    ]
                    cursor.close()
                    return {
                        "results": results,
                        "columns": column_names,
                        "row_count": len(results),
                        "executed_sql": safe_sql,
                        "validation": validation.to_dict(),
                    }

                self.connection.commit()
                affected_rows = cursor.rowcount
                cursor.close()
                return {
                    "affected_rows": affected_rows,
                    "message": f"Query executed successfully. {affected_rows} rows affected.",
                    "executed_sql": safe_sql,
                    "validation": validation.to_dict(),
                }

            cursor = self.connection.cursor(dictionary=True)
            cursor.execute(safe_sql)
            if validation.is_read_only:
                raw_rows = cursor.fetchall()
                column_names = [col[0] for col in (cursor.description or [])]
                results = [
                    {k: _serialize_value(v) for k, v in row.items()}
                    for row in raw_rows
                ]
                cursor.close()
                return {
                    "results": results,
                    "columns": column_names,
                    "row_count": len(results),
                    "executed_sql": safe_sql,
                    "validation": validation.to_dict(),
                }

            self.connection.commit()
            affected_rows = cursor.rowcount
            cursor.close()
            return {
                "affected_rows": affected_rows,
                "message": f"Query executed successfully. {affected_rows} rows affected.",
                "executed_sql": safe_sql,
                "validation": validation.to_dict(),
            }

        except (MySQLError, sqlite3.Error) as exc:
            return {
                "error": str(exc),
                "executed_sql": safe_sql,
                "validation": validation.to_dict(),
            }
        finally:
            self.disconnect()
