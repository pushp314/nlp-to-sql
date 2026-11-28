from django.db import models
from .encryption import decrypt_secret, encrypt_secret


class DatabaseConnection(models.Model):
    """Model to store encrypted database connection details."""

    DB_TYPE_CHOICES = [
        ("sqlite", "SQLite"),
        ("mysql", "MySQL"),
    ]

    name = models.CharField(max_length=100)
    db_type = models.CharField(max_length=20, choices=DB_TYPE_CHOICES, default="mysql")
    host = models.CharField(max_length=255, blank=True, default="localhost")
    port = models.IntegerField(default=3306)
    database = models.CharField(max_length=255)
    username = models.CharField(max_length=100, blank=True, default="")
    password = models.CharField(max_length=512, blank=True, default="")
    is_sample = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.password:
            self.password = encrypt_secret(self.password)
        super().save(*args, **kwargs)

    def get_decrypted_password(self) -> str:
        return decrypt_secret(self.password)

    def to_introspector_params(self) -> dict:
        return {
            "db_type": self.db_type,
            "host": self.host,
            "port": self.port,
            "database": self.database,
            "username": self.username,
            "password": self.get_decrypted_password(),
        }

    def __str__(self):
        return f"{self.name} ({self.db_type}) - {self.database}"


class Query(models.Model):
    """Model to store natural language queries, generated SQL, and ADS telemetry."""

    connection = models.ForeignKey(
        DatabaseConnection,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="queries",
    )
    natural_language_query = models.TextField()
    sql_query = models.TextField()
    explanation = models.TextField(blank=True, default="")
    model_used = models.CharField(max_length=120, blank=True, default="rule_based")
    retrieval_mode = models.CharField(max_length=40, blank=True, default="hybrid")
    linked_tables = models.JSONField(default=list, blank=True)
    selected_examples = models.JSONField(default=list, blank=True)
    repair_attempts = models.IntegerField(default=0)
    model_calls = models.IntegerField(default=0)
    prompt_tokens = models.IntegerField(default=0)
    latency_ms = models.IntegerField(default=0)
    is_read_only = models.BooleanField(default=True)
    error_category = models.CharField(max_length=40, blank=True, default="none")
    stopping_reason = models.CharField(max_length=60, blank=True, default="valid_execution")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.natural_language_query[:50]
