from rest_framework import serializers
from .models import Query, DatabaseConnection


class QuerySerializer(serializers.ModelSerializer):
    class Meta:
        model = Query
        fields = [
            "id",
            "connection",
            "natural_language_query",
            "sql_query",
            "explanation",
            "model_used",
            "retrieval_mode",
            "linked_tables",
            "selected_examples",
            "repair_attempts",
            "model_calls",
            "prompt_tokens",
            "latency_ms",
            "is_read_only",
            "error_category",
            "stopping_reason",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "sql_query",
            "explanation",
            "model_used",
            "retrieval_mode",
            "linked_tables",
            "selected_examples",
            "repair_attempts",
            "model_calls",
            "prompt_tokens",
            "latency_ms",
            "is_read_only",
            "error_category",
            "stopping_reason",
            "created_at",
        ]


class DatabaseConnectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DatabaseConnection
        fields = [
            "id",
            "name",
            "db_type",
            "host",
            "port",
            "database",
            "username",
            "password",
            "is_sample",
            "created_at",
        ]
        read_only_fields = ["id", "is_sample", "created_at"]
        extra_kwargs = {
            "password": {"write_only": True, "required": False, "allow_blank": True},
            "host": {"required": False, "allow_blank": True},
            "username": {"required": False, "allow_blank": True},
        }
