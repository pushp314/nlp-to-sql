import re
import nltk
from nltk.tokenize import word_tokenize
from nltk.tag import pos_tag

# Download necessary NLTK data
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt_tab')
    
try:
    nltk.data.find('taggers/averaged_perceptron_tagger')
except LookupError:
    nltk.download('averaged_perceptron_tagger')

class NLPtoSQL:
    """
    A class to convert natural language queries to SQL
    This is a simplified version and would need more sophisticated NLP in production
    """
    
    def __init__(self, database_schema=None):
        self.database_schema = database_schema or {}
        self.tables = self.database_schema.get('tables', [])
        self.relationships = self.database_schema.get('relationships', [])
    
    def process_query(self, natural_language_query):
        """Convert natural language query to SQL"""
        # This is a simple implementation
        # In a real system, you'd use more sophisticated NLP techniques
        
        nl_query = natural_language_query.lower()
        tokens = word_tokenize(nl_query)
        pos_tags = pos_tag(tokens)
        
        # Simple pattern recognition
        if re.search(r'show|list|get|display|select', nl_query):
            return self._generate_select_query(nl_query, tokens, pos_tags)
        elif re.search(r'count|how many', nl_query):
            return self._generate_count_query(nl_query, tokens, pos_tags)
        elif re.search(r'add|insert|create', nl_query):
            return self._generate_insert_query(nl_query, tokens, pos_tags)
        elif re.search(r'update|change|modify', nl_query):
            return self._generate_update_query(nl_query, tokens, pos_tags)
        elif re.search(r'delete|remove', nl_query):
            return self._generate_delete_query(nl_query, tokens, pos_tags)
        else:
            # Default to a simple SELECT
            return "SELECT * FROM table_name LIMIT 10"
    
    def _generate_select_query(self, nl_query, tokens, pos_tags):
        """Generate a SELECT query"""
        # Identify potential table names
        table_candidates = self._identify_table_names(nl_query)
        if not table_candidates and self.tables:
            # Use the first table in the schema if none detected
            table_candidates = [self.tables[0]]
        
        table_name = table_candidates[0] if table_candidates else "table_name"
        
        # Check for specific columns
        columns = self._identify_columns(nl_query, table_name)
        column_str = ", ".join(columns) if columns else "*"
        
        # Check for conditions
        conditions = self._identify_conditions(nl_query)
        where_clause = f" WHERE {conditions}" if conditions else ""
        
        # Check for limits
        limit = self._identify_limit(nl_query)
        limit_clause = f" LIMIT {limit}" if limit else " LIMIT 10"
        
        return f"SELECT {column_str} FROM {table_name}{where_clause}{limit_clause}"
    
    def _generate_count_query(self, nl_query, tokens, pos_tags):
        """Generate a COUNT query"""
        table_candidates = self._identify_table_names(nl_query)
        table_name = table_candidates[0] if table_candidates else "table_name"
        
        conditions = self._identify_conditions(nl_query)
        where_clause = f" WHERE {conditions}" if conditions else ""
        
        return f"SELECT COUNT(*) FROM {table_name}{where_clause}"
    
    def _generate_insert_query(self, nl_query, tokens, pos_tags):
        """Generate an INSERT query"""
        # This would require more sophisticated NLP to extract values
        return "INSERT INTO table_name (column1, column2) VALUES (value1, value2)"
    
    def _generate_update_query(self, nl_query, tokens, pos_tags):
        """Generate an UPDATE query"""
        # This would require more sophisticated NLP to extract values
        return "UPDATE table_name SET column1 = value1 WHERE condition"
    
    def _generate_delete_query(self, nl_query, tokens, pos_tags):
        """Generate a DELETE query"""
        table_candidates = self._identify_table_names(nl_query)
        table_name = table_candidates[0] if table_candidates else "table_name"
        
        conditions = self._identify_conditions(nl_query)
        where_clause = f" WHERE {conditions}" if conditions else ""
        
        return f"DELETE FROM {table_name}{where_clause}"
    
    def _identify_table_names(self, nl_query):
        """Extract potential table names from the query"""
        # For a real implementation, you'd use the database schema
        table_candidates = []
        
        # Use the tables from the schema if available
        for table in self.tables:
            if table.lower() in nl_query.lower():
                table_candidates.append(table)
        
        return table_candidates
    
    def _identify_columns(self, nl_query, table_name):
        """Extract column names from the query"""
        # This is a simplified approach
        columns = []
        
        # In a real implementation, you'd:
        # 1. Use the database schema to get actual columns
        # 2. Use NLP to detect which columns are being requested
        
        return columns
    
    def _identify_conditions(self, nl_query):
        """Extract conditions from the query"""
        # Simple pattern matching for conditions
        if "where" in nl_query:
            parts = nl_query.split("where", 1)
            if len(parts) > 1:
                return parts[1].strip()
        
        # In a real implementation, use more sophisticated NLP
        return ""
    
    def _identify_limit(self, nl_query):
        """Extract limit information from the query"""
        limit_pattern = r'(limit|top|first|only)\s+(\d+)'
        match = re.search(limit_pattern, nl_query, re.IGNORECASE)
        if match:
            return match.group(2)
        return None