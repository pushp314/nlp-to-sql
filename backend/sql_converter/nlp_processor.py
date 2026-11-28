import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import nltk
from nltk.tag import pos_tag
from nltk.tokenize import word_tokenize

from .db_introspector import DatabaseIntrospector
from .llm_engine import DEFAULT_OLLAMA_MODEL, OllamaClient
from .schema_linker import SchemaLinker
from .sql_validator import SQLValidationResult, validate_sql

# Ensure NLTK resources exist (downloaded during setup)
try:
    nltk.data.find("tokenizers/punkt_tab")
except LookupError:
    nltk.download("punkt_tab", quiet=True)

try:
    nltk.data.find("taggers/averaged_perceptron_tagger_eng")
except LookupError:
    nltk.download("averaged_perceptron_tagger_eng", quiet=True)


class NLPtoSQL:
    """
    Deterministic Rule-Based / NLTK baseline for converting natural language to SQL.
    Preserved for ablation comparison against the Local LLM + Schema-Linked RAG pipeline.
    """

    def __init__(self, database_schema=None):
        self.database_schema = database_schema or {}
        tables_obj = self.database_schema.get("tables", [])
        self.tables = list(tables_obj.keys()) if isinstance(tables_obj, dict) else list(tables_obj)
        self.relationships = self.database_schema.get("relationships", [])

    def process_query(self, natural_language_query: str) -> str:
        nl_query = natural_language_query.lower()
        tokens = word_tokenize(nl_query)
        pos_tags = pos_tag(tokens)

        if re.search(r"count|how many", nl_query):
            return self._generate_count_query(nl_query, tokens, pos_tags)
        elif re.search(r"show|list|get|display|select|find|what", nl_query):
            return self._generate_select_query(nl_query, tokens, pos_tags)
        elif re.search(r"add|insert|create", nl_query):
            return self._generate_insert_query(nl_query, tokens, pos_tags)
        elif re.search(r"update|change|modify", nl_query):
            return self._generate_update_query(nl_query, tokens, pos_tags)
        elif re.search(r"delete|remove", nl_query):
            return self._generate_delete_query(nl_query, tokens, pos_tags)
        else:
            table_name = self.tables[0] if self.tables else "table_name"
            return f"SELECT * FROM {table_name} LIMIT 10"

    def _generate_select_query(self, nl_query, tokens, pos_tags):
        table_candidates = self._identify_table_names(nl_query)
        if not table_candidates and self.tables:
            table_candidates = [self.tables[0]]
        table_name = table_candidates[0] if table_candidates else "table_name"
        columns = self._identify_columns(nl_query, table_name)
        column_str = ", ".join(columns) if columns else "*"
        conditions = self._identify_conditions(nl_query)
        where_clause = f" WHERE {conditions}" if conditions else ""
        limit = self._identify_limit(nl_query)
        limit_clause = f" LIMIT {limit}" if limit else " LIMIT 10"
        return f"SELECT {column_str} FROM {table_name}{where_clause}{limit_clause}"

    def _generate_count_query(self, nl_query, tokens, pos_tags):
        table_candidates = self._identify_table_names(nl_query)
        table_name = table_candidates[0] if table_candidates else (self.tables[0] if self.tables else "table_name")
        conditions = self._identify_conditions(nl_query)
        where_clause = f" WHERE {conditions}" if conditions else ""
        return f"SELECT COUNT(*) FROM {table_name}{where_clause}"

    def _generate_insert_query(self, nl_query, tokens, pos_tags):
        return "INSERT INTO table_name (column1, column2) VALUES (value1, value2)"

    def _generate_update_query(self, nl_query, tokens, pos_tags):
        return "UPDATE table_name SET column1 = value1 WHERE condition"

    def _generate_delete_query(self, nl_query, tokens, pos_tags):
        table_candidates = self._identify_table_names(nl_query)
        table_name = table_candidates[0] if table_candidates else "table_name"
        conditions = self._identify_conditions(nl_query)
        where_clause = f" WHERE {conditions}" if conditions else ""
        return f"DELETE FROM {table_name}{where_clause}"

    def _identify_table_names(self, nl_query):
        table_candidates = []
        for table in self.tables:
            singular = table[:-1] if table.endswith("s") else table
            if table.lower() in nl_query.lower() or singular.lower() in nl_query.lower():
                table_candidates.append(table)
        return table_candidates

    def _identify_columns(self, nl_query, table_name):
        tables_obj = self.database_schema.get("tables", {})
        if not isinstance(tables_obj, dict) or table_name not in tables_obj:
            return []
        cols = []
        for col in tables_obj[table_name].get("columns", []):
            name = col.get("Field", "")
            if name and name.lower() in nl_query.lower():
                cols.append(name)
        return cols

    def _identify_conditions(self, nl_query):
        if "where" in nl_query:
            parts = nl_query.split("where", 1)
            if len(parts) > 1:
                return parts[1].strip()
        return ""

    def _identify_limit(self, nl_query):
        limit_pattern = r"(limit|top|first|only)\s+(\d+)"
        match = re.search(limit_pattern, nl_query, re.IGNORECASE)
        if match:
            return match.group(2)
        return None


@dataclass
class PipelineResult:
    """Result payload from the schema-aware NL-to-SQL pipeline."""
    sql_query: str
    explanation: str
    reasoning: str
    model_used: str
    linked_tables: List[str]
    repair_attempts: int
    latency_ms: int
    validation: SQLValidationResult
    attempt_trace: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sql_query": self.sql_query,
            "explanation": self.explanation,
            "reasoning": self.reasoning,
            "model_used": self.model_used,
            "linked_tables": self.linked_tables,
            "repair_attempts": self.repair_attempts,
            "latency_ms": self.latency_ms,
            "validation": self.validation.to_dict(),
            "attempt_trace": self.attempt_trace,
        }


class NLToSQLPipeline:
    """
    Production Schema-Aware NL-to-SQL Pipeline:
      1. Schema Linking (TF-IDF + 1-hop FK graph expansion)
      2. DDL + Sample Row Prompt Synthesis
      3. Local LLM Inference (Ollama) or Rule-Based Baseline
      4. AST Validation (sqlglot) + Execution-Guided EXPLAIN Self-Correction
    """

    def __init__(
        self,
        introspector: Optional[DatabaseIntrospector] = None,
        schema: Optional[Dict[str, Any]] = None,
        llm_client: Optional[OllamaClient] = None,
        linker: Optional[SchemaLinker] = None,
    ):
        self.introspector = introspector
        self.schema = schema
        self.llm_client = llm_client or OllamaClient()
        self.linker = linker or SchemaLinker(top_k=4, expand_fk_hops=1)

    def run(
        self,
        nl_query: str,
        mode: str = "llm",
        model: Optional[str] = None,
        use_schema_linking: bool = True,
        auto_repair: bool = True,
        max_retries: int = 2,
        include_samples: bool = True,
        allow_mutations: bool = False,
    ) -> PipelineResult:
        started = time.perf_counter()

        schema = self.schema
        if schema is None and self.introspector is not None:
            schema = self.introspector.get_database_schema(include_samples=include_samples)
        schema = schema or {"db_type": "sqlite", "tables": {}, "relationships": []}
        db_type = schema.get("db_type", "mysql")

        # Step 1: Schema Linking
        all_tables = list(schema.get("tables", {}).keys())
        if use_schema_linking and all_tables:
            linked_tables, _ = self.linker.link(nl_query, schema)
        else:
            linked_tables = all_tables

        # Step 2: Rule-Based Baseline mode
        if mode == "rule_based":
            baseline = NLPtoSQL(schema)
            sql = baseline.process_query(nl_query)
            validation = validate_sql(sql, db_type=db_type, allow_mutations=allow_mutations)
            latency_ms = int((time.perf_counter() - started) * 1000)
            return PipelineResult(
                sql_query=validation.sanitized_sql or sql,
                explanation="Generated using deterministic NLTK/Regex rule-based baseline.",
                reasoning="",
                model_used="rule_based",
                linked_tables=linked_tables,
                repair_attempts=0,
                latency_ms=latency_ms,
                validation=validation,
                attempt_trace=[{"attempt": 0, "sql": sql, "valid": validation.is_valid, "error": validation.error}],
            )

        # Step 3: Build DDL prompt context
        ddl_context = DatabaseIntrospector.format_schema_as_ddl(
            schema,
            tables_subset=linked_tables if linked_tables else None,
            include_samples=include_samples,
        )

        chosen_model = model or DEFAULT_OLLAMA_MODEL
        attempt_trace: List[Dict[str, Any]] = []
        repair_attempts = 0

        # Initial generation
        llm_out = self.llm_client.generate_sql(
            nl_query=nl_query,
            ddl_context=ddl_context,
            dialect=db_type,
            model=chosen_model,
        )
        candidate_sql = llm_out["sql"]
        explanation = llm_out.get("explanation", "")
        reasoning = llm_out.get("reasoning", "")

        validation = validate_sql(candidate_sql, db_type=db_type, allow_mutations=allow_mutations)
        explain_error = None

        if validation.is_valid and self.introspector is not None:
            explain_res = self.introspector.explain_query(validation.sanitized_sql)
            if not explain_res.get("valid"):
                explain_error = explain_res.get("error")

        attempt_trace.append(
            {
                "attempt": 0,
                "sql": candidate_sql,
                "ast_valid": validation.is_valid,
                "error": validation.error or explain_error,
            }
        )

        # Step 4: Execution-Guided Self-Correction loop
        while auto_repair and repair_attempts < max_retries and (not validation.is_valid or explain_error):
            repair_attempts += 1
            err_feedback = validation.error or explain_error or "Unknown SQL error"
            repaired_out = self.llm_client.repair_sql(
                nl_query=nl_query,
                failed_sql=candidate_sql,
                error_message=err_feedback,
                ddl_context=ddl_context,
                dialect=db_type,
                model=chosen_model,
            )
            candidate_sql = repaired_out["sql"]
            if repaired_out.get("explanation"):
                explanation = repaired_out["explanation"]
            if repaired_out.get("reasoning"):
                reasoning = repaired_out["reasoning"]

            validation = validate_sql(candidate_sql, db_type=db_type, allow_mutations=allow_mutations)
            explain_error = None
            if validation.is_valid and self.introspector is not None:
                explain_res = self.introspector.explain_query(validation.sanitized_sql)
                if not explain_res.get("valid"):
                    explain_error = explain_res.get("error")

            attempt_trace.append(
                {
                    "attempt": repair_attempts,
                    "sql": candidate_sql,
                    "ast_valid": validation.is_valid,
                    "error": validation.error or explain_error,
                }
            )

        final_sql = validation.sanitized_sql if validation.is_valid else candidate_sql
        latency_ms = int((time.perf_counter() - started) * 1000)

        return PipelineResult(
            sql_query=final_sql,
            explanation=explanation,
            reasoning=reasoning,
            model_used=chosen_model,
            linked_tables=linked_tables,
            repair_attempts=repair_attempts,
            latency_ms=latency_ms,
            validation=validation,
            attempt_trace=attempt_trace,
        )
