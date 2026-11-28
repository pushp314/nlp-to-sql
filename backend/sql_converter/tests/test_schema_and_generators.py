from sql_converter.db_introspector import DatabaseIntrospector
from sql_converter.mermaid_generator import MermaidGenerator
from sql_converter.orm_generator import ORMGenerator
from sql_converter.sample_db import ensure_sample_database
from sql_converter.schema_linker import SchemaLinker


def test_sample_db_introspection_and_ddl():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})
    schema = introspector.get_database_schema(include_samples=True)

    assert "error" not in schema
    assert {"categories", "customers", "orders", "order_items", "products", "reviews"}.issubset(
        set(schema["tables"].keys())
    )
    assert len(schema["relationships"]) >= 5

    ddl = DatabaseIntrospector.format_schema_as_ddl(schema, include_samples=True)
    assert "CREATE TABLE orders" in ddl
    assert "FOREIGN KEY (customer_id) REFERENCES customers(id)" in ddl
    assert "Sample rows for products" in ddl


def test_explain_and_execute_read_only_sqlite():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})

    assert introspector.explain_query("SELECT name, price FROM products") == {"valid": True}
    bad = introspector.explain_query("SELECT nonexistent_col FROM products")
    assert bad["valid"] is False

    res = introspector.execute_query("SELECT name, price FROM products ORDER BY price DESC LIMIT 3")
    assert "error" not in res
    assert res["row_count"] == 3
    assert res["columns"] == ["name", "price"]


def test_orm_generator_foreign_keys_and_decimal():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})
    schema = introspector.get_database_schema()

    code = ORMGenerator(schema).generate_models()
    assert "class Products(models.Model):" in code
    assert "models.ForeignKey('Categories'" in code
    assert "models.DecimalField(null=False, max_digits=10, decimal_places=2)" in code
    assert "models.CharField(" in code


def test_mermaid_generator_outputs_erd():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})
    schema = introspector.get_database_schema()

    diagram = MermaidGenerator(schema).generate_diagram()
    assert diagram.startswith("```mermaid\nerDiagram")
    assert "PK" in diagram
    assert "FK" in diagram
    assert "customers ||--o{ orders : customer_id" in diagram


def test_schema_linker_expands_fk_neighbors():
    db_path = ensure_sample_database()
    introspector = DatabaseIntrospector({"db_type": "sqlite", "database": str(db_path)})
    schema = introspector.get_database_schema()

    linker = SchemaLinker(top_k=2, expand_fk_hops=1)
    linked, scores = linker.link("Show customer names and their order total amount", schema)
    assert "customers" in linked
    assert "orders" in linked
    assert len(scores) == len(schema["tables"])
