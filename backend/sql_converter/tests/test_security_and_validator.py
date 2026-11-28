from sql_converter.encryption import decrypt_secret, encrypt_secret
from sql_converter.sql_validator import validate_sql


def test_encryption_round_trip():
    secret = "super-secret-db-pass!123"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert encrypted.startswith("enc::")
    # Re-encrypting already encrypted string is idempotent
    assert encrypt_secret(encrypted) == encrypted
    assert decrypt_secret(encrypted) == secret


def test_encryption_legacy_plaintext_compatibility():
    assert decrypt_secret("legacy_plain") == "legacy_plain"
    assert encrypt_secret("") == ""
    assert decrypt_secret("") == ""


def test_sql_validator_allows_read_only_and_injects_limit():
    res = validate_sql("SELECT name, price FROM products ORDER BY price DESC", db_type="sqlite")
    assert res.is_valid is True
    assert res.is_read_only is True
    assert "LIMIT 100" in res.sanitized_sql.upper()


def test_sql_validator_skips_limit_on_scalar_aggregate():
    res = validate_sql("SELECT COUNT(*) FROM orders", db_type="sqlite")
    assert res.is_valid is True
    assert "LIMIT" not in res.sanitized_sql.upper()


def test_sql_validator_blocks_stacked_queries():
    res = validate_sql("SELECT * FROM users; DROP TABLE users", db_type="sqlite")
    assert res.is_valid is False
    assert res.statement_type == "MULTI_STATEMENT"


def test_sql_validator_blocks_ddl_commands():
    for stmt in ["DROP TABLE customers", "ALTER TABLE products ADD COLUMN x INT", "PRAGMA table_info(orders)"]:
        res = validate_sql(stmt, db_type="sqlite")
        assert res.is_valid is False
        assert res.requires_confirmation is False


def test_sql_validator_blocks_mutations_unless_confirmed():
    blocked = validate_sql("DELETE FROM orders WHERE id = 1", db_type="sqlite", allow_mutations=False)
    assert blocked.is_valid is False
    assert blocked.requires_confirmation is True

    allowed = validate_sql("DELETE FROM orders WHERE id = 1", db_type="sqlite", allow_mutations=True)
    assert allowed.is_valid is True
    assert allowed.is_read_only is False
