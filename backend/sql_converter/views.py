import json
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from django.http import JsonResponse

from .models import Query, DatabaseConnection
from .serializers import QuerySerializer, DatabaseConnectionSerializer
from .nlp_processor import NLPtoSQL
from .db_introspector import DatabaseIntrospector
from .mermaid_generator import MermaidGenerator
from .orm_generator import ORMGenerator

class QueryViewSet(viewsets.ModelViewSet):
    """ViewSet for handling queries"""
    queryset = Query.objects.all()
    serializer_class = QuerySerializer
    
    def create(self, request, *args, **kwargs):
        """
        Process a natural language query and convert it to SQL
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # Extract the natural language query
        nl_query = serializer.validated_data['natural_language_query']
        
        # Use the NLP processor to convert to SQL
        processor = NLPtoSQL()
        sql_query = processor.process_query(nl_query)
        
        # Save both the input and output
        instance = serializer.save(sql_query=sql_query)
        
        # Return the results
        response_serializer = self.get_serializer(instance)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'])
    def execute(self, request):
        """
        Execute a SQL query against the connected database
        """
        # Get the SQL query from request data
        sql_query = request.data.get('sql_query')
        if not sql_query:
            return Response(
                {"error": "SQL query is required"}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Get the database connection ID
        connection_id = request.data.get('connection_id')
        if not connection_id:
            return Response(
                {"error": "Database connection ID is required"}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            # Get the database connection
            db_connection = DatabaseConnection.objects.get(id=connection_id)
            
            # Execute the query
            introspector = DatabaseIntrospector({
                'host': db_connection.host,
                'port': db_connection.port,
                'username': db_connection.username,
                'password': db_connection.password,
                'database': db_connection.database
            })
            
            results = introspector.execute_query(sql_query)
            
            return Response(results)
            
        except DatabaseConnection.DoesNotExist:
            return Response(
                {"error": "Database connection not found"}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {"error": str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class DatabaseConnectionViewSet(viewsets.ModelViewSet):
    """ViewSet for managing database connections"""
    queryset = DatabaseConnection.objects.all()
    serializer_class = DatabaseConnectionSerializer
    
    @action(detail=True, methods=['get'])
    def test_connection(self, request, pk=None):
        """Test if a database connection is valid"""
        try:
            db_connection = self.get_object()
            
            introspector = DatabaseIntrospector({
                'host': db_connection.host,
                'port': db_connection.port,
                'username': db_connection.username,
                'password': db_connection.password,
                'database': db_connection.database
            })
            
            # Try to connect
            if introspector.connect():
                introspector.disconnect()
                return Response({"success": True, "message": "Connection successful"})
            else:
                return Response(
                    {"success": False, "message": "Failed to connect to database"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
                
        except Exception as e:
            return Response(
                {"success": False, "message": str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['get'])
    def schema(self, request, pk=None):
        """Get the database schema"""
        try:
            db_connection = self.get_object()
            
            introspector = DatabaseIntrospector({
                'host': db_connection.host,
                'port': db_connection.port,
                'username': db_connection.username,
                'password': db_connection.password,
                'database': db_connection.database
            })
            
            schema = introspector.get_database_schema()
            
            return Response(schema)
                
        except Exception as e:
            return Response(
                {"error": str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['get'])
    def er_diagram(self, request, pk=None):
        """Generate an ER diagram in Mermaid syntax"""
        try:
            db_connection = self.get_object()
            
            introspector = DatabaseIntrospector({
                'host': db_connection.host,
                'port': db_connection.port,
                'username': db_connection.username,
                'password': db_connection.password,
                'database': db_connection.database
            })
            
            schema = introspector.get_database_schema()
            
            if "error" in schema:
                return Response(schema, status=status.HTTP_400_BAD_REQUEST)
            
            # Generate Mermaid diagram
            generator = MermaidGenerator(schema)
            diagram = generator.generate_diagram()
            
            return Response({"diagram": diagram})
                
        except Exception as e:
            return Response(
                {"error": str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['get'])
    def orm_models(self, request, pk=None):
        """Generate Django ORM models from database schema"""
        try:
            db_connection = self.get_object()
            
            introspector = DatabaseIntrospector({
                'host': db_connection.host,
                'port': db_connection.port,
                'username': db_connection.username,
                'password': db_connection.password,
                'database': db_connection.database
            })
            
            schema = introspector.get_database_schema()
            
            if "error" in schema:
                return Response(schema, status=status.HTTP_400_BAD_REQUEST)
            
            # Generate ORM models
            generator = ORMGenerator(schema)
            models_code = generator.generate_models()
            
            return Response({"models": models_code})
                
        except Exception as e:
            return Response(
                {"error": str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )