class MermaidGenerator:
    """Class to generate Mermaid ER diagram from database schema."""

    def __init__(self, schema):
        self.schema = schema
        self.tables = schema.get("tables", {})
        self.relationships = schema.get("relationships", [])

    def generate_diagram(self):
        """Generate Mermaid ERD syntax for the entire database schema."""
        lines = ["```mermaid", "erDiagram"]

        for table_name, table_data in self.tables.items():
            lines.extend(self._generate_entity(table_name, table_data))

        for relationship in self.relationships:
            rel_line = self._generate_relationship(relationship)
            if rel_line:
                lines.append(rel_line)

        lines.append("```")
        return "\n".join(lines)

    def _generate_entity(self, table_name, table_data):
        """Generate Mermaid entity definition for a table."""
        columns = table_data.get("columns", [])
        primary_keys = set(table_data.get("primary_keys", []))
        fk_columns = {
            r.get("source_column")
            for r in self.relationships
            if r.get("source_table") == table_name
        }

        lines = [f"    {table_name} {{"]
        for column in columns:
            field_name = column["Field"]
            field_type = self._simplify_type(column.get("Type", "string"))

            markers = []
            if field_name in primary_keys:
                markers.append("PK")
            if field_name in fk_columns:
                markers.append("FK")
            marker_str = f" {','.join(markers)}" if markers else ""

            lines.append(f"        {field_type} {field_name}{marker_str}")

        lines.append("    }")
        return lines

    def _generate_relationship(self, relationship):
        """Generate Mermaid relationship line with source column label."""
        source_table = relationship.get("source_table")
        target_table = relationship.get("target_table")
        source_column = relationship.get("source_column", "refers_to")

        if not source_table or not target_table:
            return None

        return f"    {target_table} ||--o{{ {source_table} : {source_column}"

    def _simplify_type(self, sql_type):
        """Convert SQL types to simplified types for Mermaid ERD."""
        t_lower = (sql_type or "").lower()

        if "tinyint(1)" in t_lower or "boolean" in t_lower or "bool" in t_lower:
            return "boolean"
        elif any(t in t_lower for t in ("int", "tinyint", "smallint", "bigint")):
            return "int"
        elif any(t in t_lower for t in ("varchar", "char", "text")):
            return "string"
        elif any(t in t_lower for t in ("decimal", "numeric", "float", "double", "real")):
            return "float"
        elif "datetime" in t_lower or "timestamp" in t_lower:
            return "datetime"
        elif "date" in t_lower:
            return "date"
        elif "time" in t_lower:
            return "time"
        return "string"
