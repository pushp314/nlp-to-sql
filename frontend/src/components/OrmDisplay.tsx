import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { useAppContext } from '../context/AppContext';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { atomDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { Clipboard, CheckCircle } from 'lucide-react';

export const OrmDisplay: React.FC = () => {
  const { activeConnection, ormCode, setOrmCode, isLoading, setIsLoading } = useAppContext();
  const [copied, setCopied] = useState(false);
  
  useEffect(() => {
    if (activeConnection && !ormCode) {
      fetchOrmModels();
    }
  }, [activeConnection, ormCode]);
  
  const fetchOrmModels = async () => {
    if (!activeConnection) return;
    
    setIsLoading(true);
    
    try {
      const response = await axios.get(`http://localhost:8000/api/connections/${activeConnection.id}/orm_models/`);
      setOrmCode(response.data.models);
    } catch (error) {
      console.error('Error fetching ORM models:', error);
    } finally {
      setIsLoading(false);
    }
  };
  
  const copyToClipboard = () => {
    navigator.clipboard.writeText(ormCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  
  if (isLoading) {
    return (
      <div className="flex justify-center items-center p-12">
        <div className="animate-spin rounded-full h-10 w-10 border-t-2 border-b-2 border-blue-500"></div>
      </div>
    );
  }
  
  if (!ormCode) {
    return (
      <div className="text-center py-8">
        <p className="text-gray-500">No ORM models available. Click the button below to generate them.</p>
        <button
          onClick={fetchOrmModels}
          className="mt-4 px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors"
        >
          Generate ORM Models
        </button>
      </div>
    );
  }
  
  return (
    <div className="relative">
      <div className="absolute right-2 top-2 z-10">
        <button
          onClick={copyToClipboard}
          className="p-1 rounded-md bg-gray-100 text-gray-600 hover:bg-gray-200"
          title="Copy ORM Code"
        >
          {copied ? (
            <CheckCircle className="h-5 w-5 text-green-500" />
          ) : (
            <Clipboard className="h-5 w-5" />
          )}
        </button>
      </div>
      
      <div className="rounded-md overflow-hidden">
        <SyntaxHighlighter
          language="python"
          style={atomDark}
          customStyle={{
            padding: '1rem',
            borderRadius: '0.375rem',
            fontSize: '0.875rem',
            lineHeight: '1.5'
          }}
          showLineNumbers
        >
          {ormCode}
        </SyntaxHighlighter>
      </div>
      
      <div className="mt-4">
        <h3 className="text-sm font-medium text-gray-900">Usage Instructions</h3>
        <p className="mt-1 text-sm text-gray-600">
          These models can be directly used in your Django application. Copy the code to a <code>models.py</code> file 
          in your Django app, and don't forget to run migrations after adding them.
        </p>
      </div>
    </div>
  );
};