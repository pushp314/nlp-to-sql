import mysql.connector
from mysql.connector import Error

class DatabaseIntrospector:
    """Class to introspect a MySQL database schema"""
    
    def __init__(self, connection_params):
        self.connection_params = connection_params
        self.connection = None
    
    def connect(self):
        """Establish connection to the MySQL database"""
        try:
            self.connection = mysql.connector.connect(
                host=self.connection_params['host'],
                port=self.connection_params['port'],
                user=self.connection_params['username'],
                password=self.connection_params['password'],
                database=self.connection_params['database']
            )
            return True
        except Error as e:
            print(f"Error connecting to MySQL database: {e}")
            return False
    
    def disconnect(self):
        """Close the database connection"""
        if self.connection and self.connection.is_connected():
            self.connection.close()
    
    def get_tables(self):
        """Get list of tables in the database"""
        if not self.connection:
            return []
            
        cursor = self.connection.cursor()
        cursor.execute("SHOW TABLES")
        tables = [table[0] for table in cursor.fetchall()]
        cursor.close()
        return tables
    
    def get_table_columns(self, table_name):
        """Get columns for a specific table"""
        if not self.connection:
            return []
            
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(f"DESCRIBE `{table_name}`")
        columns = cursor.fetchall()
        cursor.close()
        return columns
    
    def get_primary_keys(self, table_name):
        """Get primary keys for a specific table"""
        if not self.connection:
            return []
            
        cursor = self.connection.cursor()
        cursor.execute(f"""
            SELECT COLUMN_NAME
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s
            AND TABLE_NAME = %s
            AND CONSTRAINT_NAME = 'PRIMARY'
        """, (self.connection_params['database'], table_name))
        primary_keys = [pk[0] for pk in cursor.fetchall()]
        cursor.close()
        return primary_keys
    
    def get_foreign_keys(self):
        """Get foreign key relationships between tables"""
        if not self.connection:
            return []
            
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT 
                TABLE_NAME as source_table,
                COLUMN_NAME as source_column,
                REFERENCED_TABLE_NAME as target_table,
                REFERENCED_COLUMN_NAME as target_column
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s
            AND REFERENCED_TABLE_NAME IS NOT NULL
        """, (self.connection_params['database'],))
        foreign_keys = cursor.fetchall()
        cursor.close()
        return foreign_keys
    
    def get_database_schema(self):
        """Get complete database schema including tables, columns, and relationships"""
        if not self.connect():
            return {"error": "Failed to connect to database"}
        
        schema = {
            "tables": {},
            "relationships": []
        }
        
        # Get tables
        tables = self.get_tables()
        
        # Get columns and primary keys for each table
        for table in tables:
            columns = self.get_table_columns(table)
            primary_keys = self.get_primary_keys(table)
            
            schema["tables"][table] = {
                "columns": columns,
                "primary_keys": primary_keys
            }
        
        # Get foreign key relationships
        foreign_keys = self.get_foreign_keys()
        for fk in foreign_keys:
            relationship = {
                "source_table": fk["source_table"],
                "source_column": fk["source_column"],
                "target_table": fk["target_table"],
                "target_column": fk["target_column"]
            }
            schema["relationships"].append(relationship)
        
        self.disconnect()
        return schema
    
    def execute_query(self, sql_query):
        """Execute a SQL query and return the results"""
        if not self.connect():
            return {"error": "Failed to connect to database"}
        
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute(sql_query)
            
            # If SELECT query, return results
            if sql_query.strip().upper().startswith("SELECT"):
                results = cursor.fetchall()
                column_names = [column[0] for column in cursor.description]
                
                self.disconnect()
                return {
                    "results": results,
                    "columns": column_names,
                    "row_count": len(results)
                }
            # For non-SELECT queries (INSERT, UPDATE, DELETE)
            else:
                self.connection.commit()
                affected_rows = cursor.rowcount
                
                self.disconnect()
                return {
                    "affected_rows": affected_rows,
                    "message": f"Query executed successfully. {affected_rows} rows affected."
                }
                
        except Error as e:
            self.disconnect()
            return {"error": str(e)}