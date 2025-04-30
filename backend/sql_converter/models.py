from django.db import models

class Query(models.Model):
    """Model to store natural language queries and their SQL translations"""
    natural_language_query = models.TextField()
    sql_query = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        
    def __str__(self):
        return self.natural_language_query[:50]

class DatabaseConnection(models.Model):
    """Model to store database connection details"""
    name = models.CharField(max_length=100)
    host = models.CharField(max_length=255)
    port = models.IntegerField(default=3306)
    database = models.CharField(max_length=100)
    username = models.CharField(max_length=100)
    password = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        
    def __str__(self):
        return f"{self.name} - {self.database}"