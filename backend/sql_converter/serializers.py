from rest_framework import serializers
from .models import Query, DatabaseConnection

class QuerySerializer(serializers.ModelSerializer):
    class Meta:
        model = Query
        fields = ['id', 'natural_language_query', 'sql_query', 'created_at']
        read_only_fields = ['id', 'sql_query', 'created_at']

class DatabaseConnectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DatabaseConnection
        fields = ['id', 'name', 'host', 'port', 'database', 'username', 'password', 'created_at']
        read_only_fields = ['id', 'created_at']
        extra_kwargs = {
            'password': {'write_only': True}
        }