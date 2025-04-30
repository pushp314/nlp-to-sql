import React, { useState } from 'react';
import { Clipboard, CheckCircle, Play } from 'lucide-react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { atomDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { useAppContext } from '../context/AppContext';
import axios from 'axios';

export const SqlOutput: React.FC = () => {
  const { sqlResult, activeConnection, setQueryResult, setIsLoading } = useAppContext();
  const [copied, setCopied] = useState(false);
  
  const copyToClipboard = () => {
    navigator.clipboard.writeText(sqlResult);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  
  const executeQuery = async () => {
    if (!activeConnection) {
      alert('Please connect to a database first');
      return;
    }
    
    setIsLoading(true);
    
    try {
      const response = await axios.post('http://localhost:8000/api/queries/execute/', {
        sql_query: sqlResult,
        connection_id: activeConnection.id
      });
      
      setQueryResult(response.data);
    } catch (error) {
      console.error('Error executing query:', error);
      setQueryResult({
        error: 'Failed to execute query. Please check your syntax.'
      });
    } finally {
      setIsLoading(false);
    }
  };
  
  return (
    <div className="relative">
      <div className="absolute right-2 top-2 flex space-x-2 z-10">
        <button
          onClick={copyToClipboard}
          className="p-1 rounded-md bg-gray-100 text-gray-600 hover:bg-gray-200"
          title="Copy SQL"
        >
          {copied ? (
            <CheckCircle className="h-5 w-5 text-green-500" />
          ) : (
            <Clipboard className="h-5 w-5" />
          )}
        </button>
        
        <button
          onClick={executeQuery}
          className="p-1 rounded-md bg-blue-100 text-blue-600 hover:bg-blue-200"
          title="Execute SQL directly"
          disabled={!activeConnection}
        >
          <Play className="h-5 w-5" />
        </button>
      </div>
      
      <div className="rounded-md overflow-hidden">
        <SyntaxHighlighter
          language="sql"
          style={atomDark}
          customStyle={{
            padding: '1rem',
            borderRadius: '0.375rem',
            fontSize: '0.875rem',
            lineHeight: '1.5'
          }}
        >
          {sqlResult}
        </SyntaxHighlighter>
      </div>
    </div>
  );
};