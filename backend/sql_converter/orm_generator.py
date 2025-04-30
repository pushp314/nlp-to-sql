class ORMGenerator:
    """Class to generate Django ORM models from database schema"""
    
    def __init__(self, schema):
        self.schema = schema
        self.tables = schema.get("tables", {})
        self.relationships = schema.get("relationships", [])
    
    def generate_models(self):
        """Generate Django model definitions for all tables"""
        models_code = []
        
        for table_name, table_data in self.tables.items():
            model_code = self.generate_model(table_name, table_data)
            models_code.append(model_code)
        
        # Add imports at the beginning
        imports = "from django.db import models\n\n"
        
        return imports + "\n\n".join(models_code)
    
    def generate_model(self, table_name, table_data):
        """Generate a Django model for a specific table"""
        columns = table_data.get("columns", [])
        primary_keys = table_data.get("primary_keys", [])
        
        # Convert table name to PascalCase for class name
        model_name = ''.join(word.title() for word in table_name.split('_'))
        
        # Start model definition
        model_lines = [f"class {model_name}(models.Model):"]
        model_lines.append(f'    """Model for {table_name} table"""')
        
        # Add fields
        for column in columns:
            field_line = self._generate_field(column, primary_keys)
            model_lines.append(f"    {field_line}")
        
        # Add Meta class
        model_lines.append("")
        model_lines.append("    class Meta:")
        model_lines.append(f"        db_table = '{table_name}'")
        
        # Add __str__ method
        model_lines.append("")
        
        # Use the first non-primary text field for __str__ if available
        str_field = None
        for column in columns:
            if (column['Field'] not in primary_keys and
                column['Type'].startswith(('varchar', 'char', 'text'))):
                str_field = column['Field']
                break
        
        # Default to first field or id if no text field is found
        if not str_field and columns:
            str_field = columns[0]['Field']
        if not str_field:
            str_field = 'id'
            
        model_lines.append("    def __str__(self):")
        model_lines.append(f"        return str(self.{str_field})")
        
        return "\n".join(model_lines)
    
    def _generate_field(self, column, primary_keys):
        """Generate a Django model field for a column"""
        field_name = column['Field']
        field_type = column['Type']
        null = column['Null'] == 'YES'
        default = column['Default']
        
        # Determine Django field type based on MySQL column type
        django_field_type = self._get_django_field_type(field_type)
        
        # Field options
        options = []
        
        # Primary key
        if field_name in primary_keys:
            options.append("primary_key=True")
        
        # Null/blank
        if null:
            options.append("null=True")
            options.append("blank=True")
        else:
            options.append("null=False")
            
        # Default value (if not NULL)
        if default is not None and default != "NULL":
            if django_field_type in ('CharField', 'TextField'):
                options.append(f"default='{default}'")
            else:
                options.append(f"default={default}")
        
        # Auto-generated
        if column.get('Extra') == 'auto_increment':
            options.append("auto_created=True")
        
        # For CharField, add max_length
        if django_field_type == 'CharField':
            # Extract length from varchar(255) or similar
            max_length = 255  # Default
            length_match = re.search(r'\((\d+)\)', field_type)
            if length_match:
                max_length = length_match.group(1)
            options.append(f"max_length={max_length}")
        
        # Build the field definition
        options_str = ", ".join(options)
        if options_str:
            return f"{field_name} = models.{django_field_type}({options_str})"
        else:
            return f"{field_name} = models.{django_field_type}()"
    
    def _get_django_field_type(self, mysql_type):
        """Map MySQL data types to Django model field types"""
        mysql_type = mysql_type.lower()
        
        # Integer types
        if any(t in mysql_type for t in ('int', 'bigint')):
            return 'BigIntegerField'
        elif 'smallint' in mysql_type:
            return 'SmallIntegerField'
        elif 'tinyint(1)' in mysql_type:  # Boolean
            return 'BooleanField'
        
        # Text types
        elif 'varchar' in mysql_type or 'char' in mysql_type:
            return 'CharField'
        elif 'text' in mysql_type:
            return 'TextField'
        
        # Date/Time types
        elif 'date' in mysql_type and 'datetime' not in mysql_type:
            return 'DateField'
        elif 'datetime' in mysql_type or 'timestamp' in mysql_type:
            return 'DateTimeField'
        elif 'time' in mysql_type:
            return 'TimeField'
        
        # Number types
        elif 'decimal' in mysql_type or 'numeric' in mysql_type:
            return 'DecimalField'
        elif 'float' in mysql_type:
            return 'FloatField'
        
        # Binary data
        elif 'blob' in mysql_type or 'binary' in mysql_type:
            return 'BinaryField'
        
        # Default to TextField for unknown types
        return 'TextField'