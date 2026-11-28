import React, { useState, useEffect } from 'react';
import { useAppContext } from '../context/AppContext';
import { apiClient } from '../api/client';
import { ConnectionForm } from './ConnectionForm';
import { NaturalLanguageInput } from './NaturalLanguageInput';
import { SqlOutput } from './SqlOutput';
import { ResultsTable } from './ResultsTable';
import { OrmDisplay } from './OrmDisplay';
import { DiagramDisplay } from './DiagramDisplay';
import { QueryHistory } from './QueryHistory';
import { DatabaseSelector } from './DatabaseSelector';
import { DatabaseManager } from './DatabaseManager';
import { SchemaDesigner } from './SchemaDesigner';

export const QueryInterface: React.FC = () => {
  const {
    activeTab,
    activeConnection,
    setConnections,
    setQueryHistory,
    setLocalModels,
    setOllamaAvailable,
    setSelectedModel,
    sqlResult,
    isLoading,
  } = useAppContext();

  const [showConnectionForm, setShowConnectionForm] = useState(false);

  useEffect(() => {
    const fetchInitialData = async () => {
      try {
        const [connRes, modelsRes, historyRes] = await Promise.all([
          apiClient.get('/connections/'),
          apiClient.get('/models/'),
          apiClient.get('/queries/'),
        ]);
        setConnections(connRes.data);
        setQueryHistory(historyRes.data);
        setOllamaAvailable(Boolean(modelsRes.data.available));
        const models = modelsRes.data.models || [];
        setLocalModels(models);
        if (models.length > 0) {
          setSelectedModel(models[0].name);
        }
      } catch (error) {
        console.error('Error initializing workspace:', error);
      }
    };

    fetchInitialData();
  }, [setConnections, setQueryHistory, setLocalModels, setOllamaAvailable, setSelectedModel]);

  return (
    <div className="space-y-6">
      {activeTab !== 'design' && (
        <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
          <div className="flex justify-between items-center mb-4">
            <h2 className="text-lg font-medium text-gray-900">Database Connection</h2>
            <button
              onClick={() => setShowConnectionForm(!showConnectionForm)}
              className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors text-sm font-medium"
            >
              {showConnectionForm ? 'Cancel' : 'Add Connection'}
            </button>
          </div>

          {showConnectionForm ? (
            <ConnectionForm onComplete={() => setShowConnectionForm(false)} />
          ) : (
            <DatabaseSelector />
          )}
        </div>
      )}

      {activeTab === 'query' && (
        <div className="space-y-6">
          <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
            <h2 className="text-lg font-medium text-gray-900 mb-4">Natural Language Query</h2>
            <NaturalLanguageInput />
          </div>

          {sqlResult && (
            <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
              <h2 className="text-lg font-medium text-gray-900 mb-4">Generated SQL Query</h2>
              <SqlOutput />
            </div>
          )}

          <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
            <h2 className="text-lg font-medium text-gray-900 mb-4">Results</h2>
            {isLoading ? (
              <div className="flex justify-center items-center p-8">
                <div className="animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-blue-500"></div>
              </div>
            ) : (
              <ResultsTable />
            )}
          </div>

          <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
            <h2 className="text-lg font-medium text-gray-900 mb-4">Query History</h2>
            <QueryHistory />
          </div>
        </div>
      )}

      {activeTab === 'design' && <SchemaDesigner />}

      {activeTab === 'manage' && (
        <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
          <h2 className="text-lg font-medium text-gray-900 mb-4">Database Manager</h2>
          <DatabaseManager />
        </div>
      )}

      {activeTab === 'orm' && (
        <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
          <h2 className="text-lg font-medium text-gray-900 mb-4">Generated Django ORM Models</h2>
          {activeConnection ? (
            <OrmDisplay />
          ) : (
            <p className="text-gray-500">Connect to a database to generate ORM models.</p>
          )}
        </div>
      )}

      {activeTab === 'diagram' && (
        <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
          <h2 className="text-lg font-medium text-gray-900 mb-4">ER Diagram</h2>
          {activeConnection ? (
            <DiagramDisplay />
          ) : (
            <p className="text-gray-500">Connect to a database to generate an ER diagram.</p>
          )}
        </div>
      )}
    </div>
  );
};
