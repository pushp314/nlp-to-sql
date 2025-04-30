class MermaidGenerator:
    """Class to generate Mermaid ER diagram from database schema"""
    
    def __init__(self, schema):
        self.schema = schema
        self.tables = schema.get("tables", {})
        self.relationships = schema.get("relationships", [])
    
    def generate_diagram(self):
        """Generate Mermaid ERD syntax for the entire database schema"""
        lines = ["```mermaid", "erDiagram"]
        
        # Add entity definitions
        for table_name, table_data in self.tables.items():
            entity_lines = self._generate_entity(table_name, table_data)
            lines.extend(entity_lines)
        
        # Add relationships
        for relationship in self.relationships:
            rel_line = self._generate_relationship(relationship)
            if rel_line:
                lines.append(rel_line)
        
        lines.append("```")
        return "\n    ".join(lines)
    
    def _generate_entity(self, table_name, table_data):
        """Generate Mermaid entity definition for a table"""
        columns = table_data.get("columns", [])
        primary_keys = table_data.get("primary_keys", [])
        
        # Entity header
        lines = [f"    {table_name} {{"]
        
        # Add attributes
        for column in columns:
            field_name = column['Field']
            field_type = self._simplify_type(column['Type'])
            
            # Mark primary keys with PK
            pk_marker = " PK" if field_name in primary_keys else ""
            
            # Add attribute line
            lines.append(f"        {field_type} {field_name}{pk_marker}")
        
        lines.append("    }")
        return lines
    
    def _generate_relationship(self, relationship):
        """Generate Mermaid relationship line"""
        source_table = relationship.get("source_table")
        target_table = relationship.get("target_table")
        
        if not source_table or not target_table:
            return None
        
        # In Mermaid, relationship syntax is:
        # EntityA }|--|| EntityB : relationship_label
        # We'll use "many-to-one" as default relationship type
        return f"    {source_table} }}|--|| {target_table} : refers_to"
    
    def _simplify_type(self, mysql_type):
        """Convert MySQL types to simplified types for the diagram"""
        mysql_type = mysql_type.lower()
        
        if any(t in mysql_type for t in ('int', 'tinyint', 'smallint', 'bigint')):
            return "int"
        elif any(t in mysql_type for t in ('varchar', 'char', 'text')):
            return "string"
        elif any(t in mysql_type for t in ('decimal', 'numeric', 'float', 'double')):
            return "float"
        elif 'datetime' in mysql_type or 'timestamp' in mysql_type:
            return "datetime"
        elif 'date' in mysql_type:
            return "date"
        elif 'time' in mysql_type:
            return "time"
        elif 'boolean' in mysql_type or mysql_type == 'tinyint(1)':
            return "boolean"
        else:
            return "string"