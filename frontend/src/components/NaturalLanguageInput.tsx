import React, { useState } from 'react';
import axios from 'axios';
import { Send, Lightbulb } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

export const NaturalLanguageInput: React.FC = () => {
  const { 
    activeConnection, 
    currentQuery, 
    setCurrentQuery, 
    setSqlResult, 
    setQueryResult,
    setQueryHistory,
    setIsLoading 
  } = useAppContext();
  
  const [examplesOpen, setExamplesOpen] = useState(false);
  
  const examples = [
    "Show all users",
    "Find all products with price greater than 100",
    "Count the number of orders placed last month",
    "What are the top 5 most expensive products?",
    "List all customers who made a purchase in the last 30 days"
  ];
  
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentQuery.trim()) return;
    
    if (!activeConnection) {
      alert('Please connect to a database first');
      return;
    }
    
    setIsLoading(true);
    
    try {
      // Convert natural language to SQL
      const queryResponse = await axios.post('http://localhost:8000/api/queries/', {
        natural_language_query: currentQuery
      });
      
      const sqlQuery = queryResponse.data.sql_query;
      setSqlResult(sqlQuery);
      
      // Execute the SQL query
      const executeResponse = await axios.post('http://localhost:8000/api/queries/execute/', {
        sql_query: sqlQuery,
        connection_id: activeConnection.id
      });
      
      setQueryResult(executeResponse.data);
      
      // Update query history
      setQueryHistory(prev => [queryResponse.data, ...prev]);
      
    } catch (error) {
      console.error('Error processing query:', error);
      setQueryResult({
        error: 'Failed to process query. Please try again.'
      });
    } finally {
      setIsLoading(false);
    }
  };
  
  const selectExample = (example: string) => {
    setCurrentQuery(example);
    setExamplesOpen(false);
  };
  
  return (
    <div>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="relative">
          <textarea
            value={currentQuery}
            onChange={e => setCurrentQuery(e.target.value)}
            className="block w-full px-4 py-3 border border-gray-300 rounded-md shadow-sm focus:ring-blue-500 focus:border-blue-500"
            placeholder="Enter your query in natural language... (e.g., 'Show all users')"
            rows={3}
            disabled={!activeConnection}
          ></textarea>
          
          <div className="absolute right-2 top-2">
            <button
              type="button"
              onClick={() => setExamplesOpen(!examplesOpen)}
              className="text-gray-400 hover:text-gray-600"
              title="Query Examples"
            >
              <Lightbulb className="h-5 w-5" />
            </button>
            
            {examplesOpen && (
              <div className="absolute right-0 mt-1 w-64 bg-white border border-gray-200 rounded-md shadow-lg z-10">
                <div className="py-1">
                  <div className="px-4 py-2 text-sm text-gray-700 font-medium border-b border-gray-100">
                    Example Queries
                  </div>
                  {examples.map((example, index) => (
                    <button
                      key={index}
                      type="button"
                      className="block w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
                      onClick={() => selectExample(example)}
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
        
        <div className="flex justify-end">
          <button
            type="submit"
            className="inline-flex items-center px-4 py-2 border border-transparent text-sm font-medium rounded-md shadow-sm text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 disabled:opacity-50 disabled:cursor-not-allowed"
            disabled={!activeConnection || !currentQuery.trim()}
          >
            <Send className="h-4 w-4 mr-2" />
            Execute Query
          </button>
        </div>
      </form>
      
      {!activeConnection && (
        <div className="mt-3 text-sm text-gray-500 bg-gray-50 p-3 rounded-md">
          Please connect to a database to execute queries.
        </div>
      )}
    </div>
  );
};