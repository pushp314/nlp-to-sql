import re


class ORMGenerator:
    """Class to generate Django ORM models from database schema."""

    def __init__(self, schema):
        self.schema = schema
        self.tables = schema.get("tables", {})
        self.relationships = schema.get("relationships", [])

    def generate_models(self):
        """Generate Django model definitions for all tables."""
        models_code = []

        for table_name, table_data in self.tables.items():
            model_code = self.generate_model(table_name, table_data)
            models_code.append(model_code)

        imports = "from django.db import models\n\n"
        return imports + "\n\n".join(models_code)

    @staticmethod
    def _to_pascal_case(table_name: str) -> str:
        return "".join(word.title() for word in table_name.split("_") if word)

    def _get_fk_map(self, table_name: str) -> dict:
        """Map source_column -> (target_table, target_column) for foreign keys."""
        fk_map = {}
        for rel in self.relationships:
            if rel.get("source_table") == table_name:
                fk_map[rel["source_column"]] = (
                    rel["target_table"],
                    rel.get("target_column", "id"),
                )
        return fk_map

    def generate_model(self, table_name, table_data):
        """Generate a Django model for a specific table."""
        columns = table_data.get("columns", [])
        primary_keys = table_data.get("primary_keys", [])
        fk_map = self._get_fk_map(table_name)

        model_name = self._to_pascal_case(table_name)
        model_lines = [
            f"class {model_name}(models.Model):",
            f'    """Model for {table_name} table."""',
        ]

        for column in columns:
            field_line = self._generate_field(column, primary_keys, fk_map)
            model_lines.append(f"    {field_line}")

        model_lines.append("")
        model_lines.append("    class Meta:")
        model_lines.append(f"        db_table = '{table_name}'")
        model_lines.append("")

        str_field = None
        for column in columns:
            col_type = (column.get("Type") or "").lower()
            if (
                column["Field"] not in primary_keys
                and column["Field"] not in fk_map
                and col_type.startswith(("varchar", "char", "text"))
            ):
                str_field = column["Field"]
                break

        if not str_field and columns:
            str_field = columns[0]["Field"]
        if not str_field:
            str_field = "id"

        model_lines.append("    def __str__(self):")
        model_lines.append(f"        return str(self.{str_field})")

        return "\n".join(model_lines)

    def _generate_field(self, column, primary_keys, fk_map):
        """Generate a Django model field for a column."""
        field_name = column["Field"]
        field_type = column.get("Type") or "text"
        null = column.get("Null") == "YES"
        default = column.get("Default")

        # Handle foreign key relationships
        if field_name in fk_map:
            target_table, _ = fk_map[field_name]
            target_model = self._to_pascal_case(target_table)
            attr_name = field_name[:-3] if field_name.endswith("_id") else field_name
            options = [f"'{target_model}'", "on_delete=models.CASCADE", f"db_column='{field_name}'"]
            if null:
                options.extend(["null=True", "blank=True"])
            return f"{attr_name} = models.ForeignKey({', '.join(options)})"

        django_field_type = self._get_django_field_type(field_type)
        options = []

        if field_name in primary_keys:
            if column.get("Extra") == "auto_increment" or "int" in field_type.lower():
                return f"{field_name} = models.AutoField(primary_key=True)"
            options.append("primary_key=True")

        if null:
            options.append("null=True")
            options.append("blank=True")
        else:
            options.append("null=False")

        if default is not None and str(default).upper() != "NULL":
            cleaned_default = str(default).strip("'\"")
            if django_field_type in ("CharField", "TextField"):
                options.append(f"default='{cleaned_default}'")
            elif django_field_type == "BooleanField":
                options.append(f"default={cleaned_default in ('1', 'true', 'True')}")
            else:
                options.append(f"default={cleaned_default}")

        if django_field_type == "CharField":
            max_length = 255
            length_match = re.search(r"\((\d+)\)", field_type)
            if length_match:
                max_length = length_match.group(1)
            options.append(f"max_length={max_length}")

        if django_field_type == "DecimalField":
            dec_match = re.search(r"\((\d+)\s*,\s*(\d+)\)", field_type)
            max_digits = dec_match.group(1) if dec_match else "10"
            decimal_places = dec_match.group(2) if dec_match else "2"
            options.append(f"max_digits={max_digits}")
            options.append(f"decimal_places={decimal_places}")

        options_str = ", ".join(options)
        return f"{field_name} = models.{django_field_type}({options_str})"

    def _get_django_field_type(self, mysql_type):
        """Map SQL data types to Django model field types."""
        sql_type = (mysql_type or "").lower()

        if "tinyint(1)" in sql_type or "boolean" in sql_type or "bool" in sql_type:
            return "BooleanField"
        elif "smallint" in sql_type:
            return "SmallIntegerField"
        elif any(t in sql_type for t in ("int", "bigint", "integer")):
            return "BigIntegerField"
        elif "varchar" in sql_type or "char" in sql_type:
            return "CharField"
        elif "text" in sql_type:
            return "TextField"
        elif "datetime" in sql_type or "timestamp" in sql_type:
            return "DateTimeField"
        elif "date" in sql_type:
            return "DateField"
        elif "time" in sql_type:
            return "TimeField"
        elif "decimal" in sql_type or "numeric" in sql_type:
            return "DecimalField"
        elif "float" in sql_type or "double" in sql_type or "real" in sql_type:
            return "FloatField"
        elif "blob" in sql_type or "binary" in sql_type:
            return "BinaryField"

        return "TextField"
