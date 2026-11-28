import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

import nltk
from nltk.tag import pos_tag
from nltk.tokenize import word_tokenize

from .db_introspector import DatabaseIntrospector
from .demo_index import (
    DEFAULT_TOP_K,
    DEFAULT_W_GRAPH,
    DEFAULT_W_STRUCT,
    DemonstrationIndex,
    RetrievedDemo,
    estimate_tokens,
)
from .llm_engine import DEFAULT_OLLAMA_MODEL, OllamaClient
from .reward import (
    DEFAULT_ALPHA,
    DEFAULT_BETA,
    DEFAULT_MAX_MODEL_CALLS,
    DEFAULT_MAX_PROMPT_TOKENS,
    DEFAULT_REWARD_THRESHOLD,
    RewardBreakdown,
    classify_sql_error,
    compute_reward,
)
from .schema_linker import SchemaLinker
from .sql_ast_pqgram import analyze_sql_ast
from .sql_validator import SQLValidationResult, validate_sql

# Ensure NLTK resources exist
try:
    nltk.data.find("tokenizers/punkt_tab")
except LookupError:
    nltk.download("punkt_tab", quiet=True)

try:
    nltk.data.find("taggers/averaged_perceptron_tagger_eng")
except LookupError:
    nltk.download("averaged_perceptron_tagger_eng", quiet=True)


_SHARED_DEMO_INDEX: Optional[DemonstrationIndex] = None


def get_default_demo_index() -> DemonstrationIndex:
    """Lazily load and cache the default redistributable training demonstration index."""
    global _SHARED_DEMO_INDEX
    if _SHARED_DEMO_INDEX is None:
        _SHARED_DEMO_INDEX = DemonstrationIndex.from_fixture()
    return _SHARED_DEMO_INDEX


class NLPtoSQL:
    """
    Deterministic Rule-Based / NLTK baseline for converting natural language to SQL.
    Used both for ablation comparison and as the documented fallback when a
    preliminary LLM SQL sketch fails AST parsing.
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
        elif re.search(r"show|list|get|display|select|find|what|return", nl_query):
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
    """Result payload from the ADS + Schema-Aware NL-to-SQL Pipeline."""

    sql_query: str
    explanation: str
    reasoning: str
    model_used: str
    linked_tables: List[str]
    repair_attempts: int
    latency_ms: int
    validation: SQLValidationResult
    attempt_trace: List[Dict[str, Any]] = field(default_factory=list)
    retrieval_mode: str = "hybrid"
    selected_examples: List[Dict[str, Any]] = field(default_factory=list)
    sketch_sql: str = ""
    sketch_fallback_used: bool = False
    sketch_parse_error: Optional[str] = None
    gnn_encoder_status: str = ""
    model_calls: int = 0
    model_calls_breakdown: Dict[str, int] = field(default_factory=dict)
    prompt_tokens: int = 0
    error_category: str = "none"
    stopping_reason: str = "valid_execution"
    reward_info: Optional[RewardBreakdown] = None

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
            "retrieval_mode": self.retrieval_mode,
            "selected_examples": self.selected_examples,
            "sketch_sql": self.sketch_sql,
            "sketch_fallback_used": self.sketch_fallback_used,
            "sketch_parse_error": self.sketch_parse_error,
            "gnn_encoder_status": self.gnn_encoder_status,
            "model_calls": self.model_calls,
            "model_calls_breakdown": self.model_calls_breakdown,
            "prompt_tokens": self.prompt_tokens,
            "error_category": self.error_category,
            "stopping_reason": self.stopping_reason,
            "reward_info": self.reward_info.to_dict() if self.reward_info else None,
        }


class NLToSQLPipeline:
    """
    Adaptive Demonstration Selection (ADS) + Bounded Feedback Pipeline:
      1. Schema Linking (TF-IDF + 1-hop FK graph expansion)
      2. Preliminary SQL Sketch (for structure/graph/hybrid retrieval) + AST Fallback
      3. Leak-Free Worked Demonstration Retrieval (pq-gram AST + Contrastive GNN)
      4. Context-Budgeted Prompt Construction & Local LLM Generation (Ollama)
      5. AST Validation (sqlglot) + Observable EXPLAIN/Execution Feedback Loop
    """

    def __init__(
        self,
        introspector: Optional[DatabaseIntrospector] = None,
        schema: Optional[Dict[str, Any]] = None,
        llm_client: Optional[OllamaClient] = None,
        linker: Optional[SchemaLinker] = None,
        demo_index: Optional[DemonstrationIndex] = None,
    ):
        self.introspector = introspector
        self.schema = schema
        self.llm_client = llm_client or OllamaClient()
        self.linker = linker or SchemaLinker(top_k=4, expand_fk_hops=1)
        self.demo_index = demo_index

    def _run_diagnostics(
        self,
        sql: str,
        db_type: str,
        allow_mutations: bool,
        verify_execution: bool = False,
    ) -> tuple[SQLValidationResult, Optional[str], str]:
        """Run AST validation + EXPLAIN dry-run (and optional read-only execution)."""
        validation = validate_sql(sql, db_type=db_type, allow_mutations=allow_mutations)
        if not validation.is_valid:
            return validation, validation.error, classify_sql_error(validation.error)

        if self.introspector is not None:
            explain_res = self.introspector.explain_query(validation.sanitized_sql)
            if not explain_res.get("valid"):
                err = explain_res.get("error") or "EXPLAIN validation failed"
                return validation, err, explain_res.get("error_category", classify_sql_error(err))

            if verify_execution and validation.is_read_only:
                exec_res = self.introspector.execute_query(validation.sanitized_sql, allow_mutations=False)
                if "error" in exec_res:
                    err = exec_res["error"]
                    return validation, err, exec_res.get("error_category", classify_sql_error(err))

        return validation, None, "none"

    def run(
        self,
        nl_query: str,
        mode: str = "llm",
        model: Optional[str] = None,
        use_schema_linking: bool = True,
        auto_repair: bool = True,
        max_retries: int = 2,
        max_model_calls: int = DEFAULT_MAX_MODEL_CALLS,
        include_samples: bool = True,
        allow_mutations: bool = False,
        retrieval_mode: str = "hybrid",
        top_k: int = DEFAULT_TOP_K,
        w_struct: float = DEFAULT_W_STRUCT,
        w_graph: float = DEFAULT_W_GRAPH,
        seed: int = 42,
        max_context_tokens: int = 3500,
        exclude_db_ids: Optional[Set[str]] = None,
        exclude_questions: Optional[Set[str]] = None,
        verify_execution: bool = False,
        oracle_evaluator: Optional[Callable[[str], float]] = None,
        alpha: float = DEFAULT_ALPHA,
        beta: float = DEFAULT_BETA,
        reward_threshold: float = DEFAULT_REWARD_THRESHOLD,
    ) -> PipelineResult:
        """
        Execute the full NL-to-SQL pipeline.
        Note: `oracle_evaluator` MUST remain None in live use and headline
        evaluation; pass it only for labelled oracle diagnostic experiments.
        """
        started = time.perf_counter()

        schema = self.schema
        if schema is None and self.introspector is not None:
            schema = self.introspector.get_database_schema(include_samples=include_samples)
        schema = schema or {"db_type": "sqlite", "tables": {}, "relationships": []}
        db_type = schema.get("db_type", "mysql")

        # Stage 1: Schema-table linking (kept strictly separate from demonstration retrieval)
        all_tables = list(schema.get("tables", {}).keys())
        if use_schema_linking and all_tables:
            linked_tables, _ = self.linker.link(nl_query, schema)
        else:
            linked_tables = all_tables

        # Deterministic Rule-Based Baseline
        if mode == "rule_based":
            baseline = NLPtoSQL(schema)
            sql = baseline.process_query(nl_query)
            validation, diag_err, err_cat = self._run_diagnostics(
                sql, db_type=db_type, allow_mutations=allow_mutations, verify_execution=verify_execution
            )
            final_sql = validation.sanitized_sql or sql
            latency_ms = int((time.perf_counter() - started) * 1000)
            reward_info = compute_reward(None, model_calls=0, prompt_tokens=0, alpha=alpha, beta=beta, threshold=reward_threshold)
            return PipelineResult(
                sql_query=final_sql,
                explanation="Generated using deterministic NLTK/Regex rule-based baseline.",
                reasoning="",
                model_used="rule_based",
                linked_tables=linked_tables,
                repair_attempts=0,
                latency_ms=latency_ms,
                validation=validation,
                attempt_trace=[{"attempt": 0, "sql": sql, "ast_valid": validation.is_valid, "error": diag_err}],
                retrieval_mode="none",
                selected_examples=[],
                model_calls=0,
                model_calls_breakdown={"sketch": 0, "generation": 0, "repair": 0},
                prompt_tokens=0,
                error_category=err_cat,
                stopping_reason="valid_execution" if err_cat == "none" else "baseline_completed",
                reward_info=reward_info,
            )

        ddl_context = DatabaseIntrospector.format_schema_as_ddl(
            schema,
            tables_subset=linked_tables if linked_tables else None,
            include_samples=include_samples,
        )

        chosen_model = model or DEFAULT_OLLAMA_MODEL
        sketch_calls = 0
        generation_calls = 0
        repair_calls = 0
        total_prompt_tokens = 0

        # Stage 2: Worked-example demonstration retrieval
        demo_index = self.demo_index
        if demo_index is None and retrieval_mode not in ("zero_shot", "none"):
            demo_index = get_default_demo_index()

        sketch_sql = ""
        sketch_fallback_used = False
        sketch_parse_error: Optional[str] = None
        selected_demos: List[RetrievedDemo] = []

        needs_sketch = retrieval_mode in ("structure_only", "graph_only", "hybrid") and demo_index is not None

        if needs_sketch and (sketch_calls + generation_calls + repair_calls) < max_model_calls:
            sketch_out = self.llm_client.generate_sql(
                nl_query=nl_query,
                ddl_context=ddl_context,
                dialect=db_type,
                model=chosen_model,
            )
            sketch_calls += 1
            total_prompt_tokens += int(sketch_out.get("prompt_tokens", estimate_tokens(ddl_context + nl_query)))
            sketch_sql = sketch_out.get("sql", "")

            sketch_ast = analyze_sql_ast(sketch_sql, dialect=db_type)
            if not sketch_ast.parse_ok:
                sketch_fallback_used = True
                sketch_parse_error = sketch_ast.error
                sketch_sql = NLPtoSQL(schema).process_query(nl_query)

        if demo_index is not None and retrieval_mode not in ("zero_shot", "none"):
            # Compute remaining context budget after target DDL + question + system overhead
            schema_and_q_tokens = estimate_tokens(ddl_context) + estimate_tokens(nl_query) + 180
            demo_budget = max(200, max_context_tokens - schema_and_q_tokens)
            selected_demos = demo_index.retrieve(
                sketch_sql=sketch_sql,
                retrieval_mode=retrieval_mode,
                top_k=top_k,
                w_struct=w_struct,
                w_graph=w_graph,
                seed=seed,
                exclude_db_ids=exclude_db_ids,
                exclude_questions=exclude_questions,
                target_schema=schema,
                dialect=db_type,
                max_demo_tokens=demo_budget,
            )

        # Stage 3: Final SQL generation with retrieved demonstrations (or zero-shot)
        attempt_trace: List[Dict[str, Any]] = []
        if (sketch_calls + generation_calls + repair_calls) < max_model_calls:
            gen_kwargs: Dict[str, Any] = {
                "nl_query": nl_query,
                "ddl_context": ddl_context,
                "dialect": db_type,
                "model": chosen_model,
            }
            if selected_demos:
                gen_kwargs["demonstrations"] = selected_demos
            llm_out = self.llm_client.generate_sql(**gen_kwargs)
            generation_calls += 1
            total_prompt_tokens += int(llm_out.get("prompt_tokens", estimate_tokens(ddl_context + nl_query)))
            candidate_sql = llm_out["sql"]
            explanation = llm_out.get("explanation", "")
            reasoning = llm_out.get("reasoning", "")
        else:
            candidate_sql = sketch_sql
            explanation = "Returned preliminary sketch because model call budget was exhausted."
            reasoning = ""

        validation, diag_err, err_cat = self._run_diagnostics(
            candidate_sql, db_type=db_type, allow_mutations=allow_mutations, verify_execution=verify_execution
        )

        # Optional Oracle Diagnostic Check (strictly isolated from live/headline eval)
        oracle_ex: Optional[float] = None
        if oracle_evaluator is not None and err_cat == "none":
            oracle_ex = float(oracle_evaluator(validation.sanitized_sql))
            if oracle_ex < 1.0:
                err_cat = "semantic_wrong_answer"
                diag_err = "Oracle diagnostic: query executed cleanly but returned wrong answer."

        attempt_trace.append(
            {
                "attempt": 0,
                "sql": candidate_sql,
                "ast_valid": validation.is_valid,
                "error_category": err_cat,
                "error": diag_err,
            }
        )

        # Stage 4: Bounded feedback loop
        stopping_reason = "valid_execution"
        if not validation.is_valid and not validation.requires_confirmation and err_cat == "parse_error":
            # Keep trying repair if syntax parse error; stop immediately only if forbidden DDL/mutation policy block
            if "Forbidden SQL operation" in (validation.error or "") or "Multiple stacked SQL" in (validation.error or ""):
                stopping_reason = "ast_blocked"

        def _needs_repair() -> bool:
            if stopping_reason == "ast_blocked":
                return False
            if diag_err is not None:
                return True
            if oracle_evaluator is not None and oracle_ex is not None:
                total_calls_now = sketch_calls + generation_calls + repair_calls
                r_now = compute_reward(
                    oracle_ex, total_calls_now, total_prompt_tokens,
                    alpha=alpha, beta=beta, threshold=reward_threshold, max_model_calls=max_model_calls,
                )
                return not bool(r_now.meets_threshold)
            return False

        while auto_repair and _needs_repair():
            total_calls = sketch_calls + generation_calls + repair_calls
            if repair_calls >= max_retries:
                stopping_reason = "max_retries_reached"
                break
            if total_calls >= max_model_calls:
                stopping_reason = "max_calls_reached"
                break

            repair_calls += 1
            feedback_msg = f"[{err_cat}] {diag_err or 'Result failed reward threshold check.'}"
            repair_kwargs: Dict[str, Any] = {
                "nl_query": nl_query,
                "failed_sql": candidate_sql,
                "error_message": feedback_msg,
                "ddl_context": ddl_context,
                "dialect": db_type,
                "model": chosen_model,
            }
            if selected_demos:
                repair_kwargs["demonstrations"] = selected_demos
            repaired_out = self.llm_client.repair_sql(**repair_kwargs)
            total_prompt_tokens += int(repaired_out.get("prompt_tokens", estimate_tokens(ddl_context + nl_query)))
            candidate_sql = repaired_out["sql"]
            if repaired_out.get("explanation"):
                explanation = repaired_out["explanation"]
            if repaired_out.get("reasoning"):
                reasoning = repaired_out["reasoning"]

            validation, diag_err, err_cat = self._run_diagnostics(
                candidate_sql, db_type=db_type, allow_mutations=allow_mutations, verify_execution=verify_execution
            )

            oracle_ex = None
            if oracle_evaluator is not None and err_cat == "none":
                oracle_ex = float(oracle_evaluator(validation.sanitized_sql))
                if oracle_ex < 1.0:
                    err_cat = "semantic_wrong_answer"
                    diag_err = "Oracle diagnostic: query executed cleanly but returned wrong answer."

            attempt_trace.append(
                {
                    "attempt": repair_calls,
                    "sql": candidate_sql,
                    "ast_valid": validation.is_valid,
                    "error_category": err_cat,
                    "error": diag_err,
                }
            )
        else:
            if stopping_reason != "ast_blocked" and diag_err is not None and not auto_repair:
                stopping_reason = "repair_disabled"

        if stopping_reason == "valid_execution" and diag_err is not None:
            if repair_calls >= max_retries:
                stopping_reason = "max_retries_reached"
            elif (sketch_calls + generation_calls + repair_calls) >= max_model_calls:
                stopping_reason = "max_calls_reached"

        total_calls = sketch_calls + generation_calls + repair_calls
        final_sql = validation.sanitized_sql if validation.is_valid else candidate_sql
        latency_ms = int((time.perf_counter() - started) * 1000)
        reward_info = compute_reward(
            oracle_ex,
            model_calls=total_calls,
            prompt_tokens=total_prompt_tokens,
            alpha=alpha,
            beta=beta,
            threshold=reward_threshold,
            max_model_calls=max_model_calls,
        )

        return PipelineResult(
            sql_query=final_sql,
            explanation=explanation,
            reasoning=reasoning,
            model_used=chosen_model,
            linked_tables=linked_tables,
            repair_attempts=repair_calls,
            latency_ms=latency_ms,
            validation=validation,
            attempt_trace=attempt_trace,
            retrieval_mode=retrieval_mode,
            selected_examples=[d.to_dict() for d in selected_demos],
            sketch_sql=sketch_sql,
            sketch_fallback_used=sketch_fallback_used,
            sketch_parse_error=sketch_parse_error,
            gnn_encoder_status=demo_index.encoder.status if demo_index else "not_used",
            model_calls=total_calls,
            model_calls_breakdown={
                "sketch": sketch_calls,
                "generation": generation_calls,
                "repair": repair_calls,
            },
            prompt_tokens=total_prompt_tokens,
            error_category=err_cat,
            stopping_reason=stopping_reason,
            reward_info=reward_info,
        )

