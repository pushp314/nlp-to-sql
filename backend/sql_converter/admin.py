from django.contrib import admin
from .models import Query, DatabaseConnection

@admin.register(Query)
class QueryAdmin(admin.ModelAdmin):
    list_display = ('natural_language_query', 'created_at')
    search_fields = ('natural_language_query', 'sql_query')
    list_filter = ('created_at',)

@admin.register(DatabaseConnection)
class DatabaseConnectionAdmin(admin.ModelAdmin):
    list_display = ('name', 'host', 'database', 'username', 'created_at')
    search_fields = ('name', 'host', 'database')
    list_filter = ('created_at',)