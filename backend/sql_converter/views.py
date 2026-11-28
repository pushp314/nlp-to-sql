import httpx
from django.core.cache import cache
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from .db_introspector import DatabaseIntrospector
from .demo_index import DEFAULT_TOP_K, DEFAULT_W_GRAPH, DEFAULT_W_STRUCT
from .llm_engine import OllamaClient
from .mermaid_generator import MermaidGenerator
from .models import DatabaseConnection, Query
from .nlp_processor import NLToSQLPipeline, get_default_demo_index
from .orm_generator import ORMGenerator
from .sample_db import ensure_sample_database
from .schema_designer import (
    export_postgresql_ddl,
    export_schema_mermaid,
    generate_schema_draft,
    validate_schema_draft,
)
from .serializers import DatabaseConnectionSerializer, QuerySerializer

SCHEMA_CACHE_TTL = 300


def _schema_cache_key(connection_id: int, include_samples: bool) -> str:
    return f"db_schema:{connection_id}:samples={int(include_samples)}"


def _invalidate_schema_cache(connection_id: int) -> None:
    cache.delete(_schema_cache_key(connection_id, False))
    cache.delete(_schema_cache_key(connection_id, True))


def _get_cached_schema(db_connection: DatabaseConnection, include_samples: bool = True, refresh: bool = False) -> dict:
    key = _schema_cache_key(db_connection.id, include_samples)
    if not refresh:
        cached = cache.get(key)
        if cached is not None:
            return cached

    introspector = DatabaseIntrospector(db_connection.to_introspector_params())
    schema = introspector.get_database_schema(include_samples=include_samples)
    if "error" not in schema:
        cache.set(key, schema, SCHEMA_CACHE_TTL)
    return schema


@api_view(["GET"])
def health_check(request):
    """Service health, local LLM availability, and ADS GNN encoder status."""
    ollama = OllamaClient().list_models()
    demo_index = get_default_demo_index()
    return Response(
        {
            "status": "ok",
            "ollama_available": ollama.get("available", False),
            "installed_models_count": len(ollama.get("models", [])),
            "gnn_encoder_status": demo_index.encoder.status,
            "indexed_train_examples": len(demo_index.records),
        }
    )


@api_view(["GET"])
def list_local_models(request):
    """Return locally installed Ollama models for model selection."""
    return Response(OllamaClient().list_models())


@api_view(["POST"])
def design_schema_draft(request):
    """Generate and validate an editable schema draft + PostgreSQL DDL/Mermaid without applying DDL."""
    brief = (request.data.get("brief") or "").strip()
    if not brief:
        return Response({"error": "A schema brief is required."}, status=status.HTTP_400_BAD_REQUEST)
    mode = request.data.get("mode", "llm")
    model = request.data.get("model")
    result = generate_schema_draft(brief=brief, mode=mode, model=model)
    return Response(result)


@api_view(["POST"])
def validate_schema_design(request):
    """Validate an edited schema draft and return updated PostgreSQL DDL + Mermaid ERD."""
    draft = request.data.get("draft")
    if not isinstance(draft, dict):
        return Response({"error": "Draft payload object is required."}, status=status.HTTP_400_BAD_REQUEST)
    validation = validate_schema_draft(draft)
    norm_draft = validation["normalized_draft"]
    return Response(
        {
            "draft": norm_draft,
            "validation": validation,
            "postgresql_ddl": export_postgresql_ddl(norm_draft),
            "mermaid_diagram": export_schema_mermaid(norm_draft),
        }
    )


class QueryViewSet(viewsets.ModelViewSet):
    """ViewSet for natural language to SQL translation and execution."""

    queryset = Query.objects.all()
    serializer_class = QuerySerializer

    def create(self, request, *args, **kwargs):
        """Translate a natural language query into validated SQL using ADS + local LLM."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        nl_query = serializer.validated_data["natural_language_query"]
        connection_id = request.data.get("connection_id") or request.data.get("connection")
        mode = request.data.get("mode", "llm")
        model_name = request.data.get("model")
        auto_repair = bool(request.data.get("auto_repair", True))
        use_schema_linking = bool(request.data.get("use_schema_linking", True))
        retrieval_mode = request.data.get("retrieval_mode", "hybrid")
        top_k = int(request.data.get("top_k", DEFAULT_TOP_K))
        w_struct = float(request.data.get("w_struct", DEFAULT_W_STRUCT))
        w_graph = float(request.data.get("w_graph", DEFAULT_W_GRAPH))
        include_retrieval_details = bool(request.data.get("include_retrieval_details", False))

        introspector = None
        schema = None
        db_connection = None

        if connection_id:
            try:
                db_connection = DatabaseConnection.objects.get(id=connection_id)
                introspector = DatabaseIntrospector(db_connection.to_introspector_params())
                schema = _get_cached_schema(db_connection, include_samples=True)
                if "error" in schema:
                    return Response({"error": schema["error"]}, status=status.HTTP_400_BAD_REQUEST)
            except DatabaseConnection.DoesNotExist:
                return Response(
                    {"error": "Database connection not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

        pipeline = NLToSQLPipeline(introspector=introspector, schema=schema)
        try:
            result = pipeline.run(
                nl_query=nl_query,
                mode=mode,
                model=model_name,
                use_schema_linking=use_schema_linking,
                auto_repair=auto_repair,
                retrieval_mode=retrieval_mode,
                top_k=top_k,
                w_struct=w_struct,
                w_graph=w_graph,
                verify_execution=True,
            )
        except httpx.HTTPError as exc:
            return Response(
                {
                    "error": f"Local Ollama LLM request failed: {exc}. Ensure Ollama is running (`ollama serve`) or switch to rule_based mode."
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        instance = serializer.save(
            connection=db_connection,
            sql_query=result.sql_query,
            explanation=result.explanation,
            model_used=result.model_used,
            retrieval_mode=result.retrieval_mode,
            linked_tables=result.linked_tables,
            selected_examples=result.selected_examples,
            repair_attempts=result.repair_attempts,
            model_calls=result.model_calls,
            prompt_tokens=result.prompt_tokens,
            latency_ms=result.latency_ms,
            is_read_only=result.validation.is_read_only,
            error_category=result.error_category,
            stopping_reason=result.stopping_reason,
        )

        payload = self.get_serializer(instance).data
        payload["reasoning"] = result.reasoning
        payload["validation"] = result.validation.to_dict()
        payload["attempt_trace"] = result.attempt_trace
        payload["semantic_correctness"] = (
            result.reward_info.semantic_correctness if result.reward_info else "unknown"
        )

        if include_retrieval_details:
            payload["retrieval_details"] = {
                "retrieval_mode": result.retrieval_mode,
                "selected_examples": result.selected_examples,
                "sketch_sql": result.sketch_sql,
                "sketch_fallback_used": result.sketch_fallback_used,
                "sketch_parse_error": result.sketch_parse_error,
                "gnn_encoder_status": result.gnn_encoder_status,
                "model_calls_breakdown": result.model_calls_breakdown,
                "prompt_tokens": result.prompt_tokens,
                "weights": {"w_struct": w_struct, "w_graph": w_graph, "top_k": top_k},
                "reward_info": result.reward_info.to_dict() if result.reward_info else None,
            }

        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def execute(self, request):
        """Validate SQL AST and execute against the selected database."""
        sql_query = request.data.get("sql_query")
        if not sql_query:
            return Response(
                {"error": "SQL query is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        connection_id = request.data.get("connection_id")
        if not connection_id:
            return Response(
                {"error": "Database connection ID is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        allow_mutations = bool(request.data.get("allow_mutations", False))

        try:
            db_connection = DatabaseConnection.objects.get(id=connection_id)
            introspector = DatabaseIntrospector(db_connection.to_introspector_params())
            results = introspector.execute_query(sql_query, allow_mutations=allow_mutations)

            if results.get("validation", {}).get("requires_confirmation"):
                return Response(results, status=status.HTTP_403_FORBIDDEN)

            if "error" in results:
                return Response(results, status=status.HTTP_400_BAD_REQUEST)

            return Response(results)
        except DatabaseConnection.DoesNotExist:
            return Response(
                {"error": "Database connection not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class DatabaseConnectionViewSet(viewsets.ModelViewSet):
    """ViewSet for managing encrypted database connections and schema introspection."""

    queryset = DatabaseConnection.objects.all()
    serializer_class = DatabaseConnectionSerializer

    def perform_update(self, serializer):
        instance = serializer.save()
        _invalidate_schema_cache(instance.id)

    def perform_destroy(self, instance):
        _invalidate_schema_cache(instance.id)
        instance.delete()

    @action(detail=False, methods=["post"])
    def setup_sample(self, request):
        """Create/seed and register the built-in SQLite e-commerce sample database."""
        db_path = ensure_sample_database()
        existing = DatabaseConnection.objects.filter(is_sample=True).first()
        if existing:
            serializer = self.get_serializer(existing)
            return Response(serializer.data)

        conn = DatabaseConnection.objects.create(
            name="Sample E-Commerce DB (SQLite)",
            db_type="sqlite",
            host="",
            port=0,
            database=str(db_path),
            username="",
            password="",
            is_sample=True,
        )
        serializer = self.get_serializer(conn)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def test_preview(self, request):
        """Test connection parameters without persisting temporary records."""
        params = {
            "db_type": request.data.get("db_type", "mysql"),
            "host": request.data.get("host", "localhost"),
            "port": request.data.get("port", 3306),
            "database": request.data.get("database", ""),
            "username": request.data.get("username", ""),
            "password": request.data.get("password", ""),
        }
        introspector = DatabaseIntrospector(params)
        if introspector.connect():
            tables = introspector.get_tables()
            introspector.disconnect()
            return Response(
                {
                    "success": True,
                    "message": f"Connection successful ({len(tables)} tables discovered).",
                }
            )
        return Response(
            {"success": False, "message": "Failed to connect to database with provided credentials."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    @action(detail=True, methods=["get"])
    def test_connection(self, request, pk=None):
        """Test if a saved database connection is valid."""
        try:
            db_connection = self.get_object()
            introspector = DatabaseIntrospector(db_connection.to_introspector_params())
            if introspector.connect():
                introspector.disconnect()
                return Response({"success": True, "message": "Connection successful"})
            return Response(
                {"success": False, "message": "Failed to connect to database"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:
            return Response(
                {"success": False, "message": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @action(detail=True, methods=["get"])
    def schema(self, request, pk=None):
        """Get cached or refreshed database schema."""
        try:
            db_connection = self.get_object()
            refresh = request.query_params.get("refresh", "false").lower() == "true"
            schema = _get_cached_schema(db_connection, include_samples=False, refresh=refresh)
            if "error" in schema:
                return Response(schema, status=status.HTTP_400_BAD_REQUEST)
            return Response(schema)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["get"])
    def er_diagram(self, request, pk=None):
        """Generate an ER diagram in Mermaid syntax."""
        try:
            db_connection = self.get_object()
            schema = _get_cached_schema(db_connection, include_samples=False)
            if "error" in schema:
                return Response(schema, status=status.HTTP_400_BAD_REQUEST)
            diagram = MermaidGenerator(schema).generate_diagram()
            return Response({"diagram": diagram})
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=["get"])
    def orm_models(self, request, pk=None):
        """Generate Django ORM models from database schema."""
        try:
            db_connection = self.get_object()
            schema = _get_cached_schema(db_connection, include_samples=False)
            if "error" in schema:
                return Response(schema, status=status.HTTP_400_BAD_REQUEST)
            models_code = ORMGenerator(schema).generate_models()
            return Response({"models": models_code})
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
