import React, { useEffect, useState } from 'react';
import { Database, Trash2, ChevronDown, Sparkles } from 'lucide-react';
import { useAppContext } from '../context/AppContext';
import { apiClient } from '../api/client';

export const DatabaseSelector: React.FC = () => {
  const { connections, setConnections, activeConnection, setActiveConnection } = useAppContext();
  const [loadingSample, setLoadingSample] = useState(false);

  useEffect(() => {
    if (connections.length > 0 && !activeConnection) {
      setActiveConnection(connections[0]);
    }
  }, [connections, activeConnection, setActiveConnection]);

  const handleConnectionChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const connectionId = parseInt(e.target.value, 10);
    const selected = connections.find(conn => conn.id === connectionId) || null;
    setActiveConnection(selected);
  };

  const handleLoadSampleDb = async () => {
    setLoadingSample(true);
    try {
      const response = await apiClient.post('/connections/setup_sample/');
      const sampleConn = response.data;
      const listResponse = await apiClient.get('/connections/');
      setConnections(listResponse.data);
      setActiveConnection(sampleConn);
    } catch (error) {
      console.error('Error loading sample database:', error);
    } finally {
      setLoadingSample(false);
    }
  };

  const handleDeleteConnection = async (id: number) => {
    if (window.confirm('Are you sure you want to delete this connection?')) {
      try {
        await apiClient.delete(`/connections/${id}/`);
        const updatedConnections = connections.filter(conn => conn.id !== id);
        setConnections(updatedConnections);
        if (activeConnection?.id === id) {
          setActiveConnection(updatedConnections.length > 0 ? updatedConnections[0] : null);
        }
      } catch (error) {
        console.error('Error deleting connection:', error);
      }
    }
  };

  if (connections.length === 0) {
    return (
      <div className="text-center py-4">
        <Database className="mx-auto h-12 w-12 text-gray-400" />
        <h3 className="mt-2 text-sm font-medium text-gray-900">No connections</h3>
        <p className="mt-1 text-sm text-gray-500">
          Add a MySQL/SQLite connection or launch the built-in sample database to start immediately.
        </p>
        <button
          type="button"
          onClick={handleLoadSampleDb}
          disabled={loadingSample}
          className="mt-4 inline-flex items-center px-4 py-2 bg-emerald-600 text-white text-sm font-medium rounded-md hover:bg-emerald-700 disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4 mr-2" />
          {loadingSample ? 'Initializing Sample DB...' : 'Load Sample E-Commerce DB (SQLite)'}
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-end gap-3">
        <div className="flex-1">
          <label htmlFor="connection-select" className="block text-sm font-medium text-gray-700 mb-1">
            Active Connection
          </label>
          <div className="relative">
            <select
              id="connection-select"
              value={activeConnection?.id || ''}
              onChange={handleConnectionChange}
              className="block w-full pl-3 pr-10 py-2 text-base border border-gray-300 focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm rounded-md"
            >
              {connections.map(conn => (
                <option key={conn.id} value={conn.id}>
                  [{conn.db_type.toUpperCase()}] {conn.name} (
                  {conn.db_type === 'sqlite' ? conn.database.split('/').pop() : `${conn.host}:${conn.port}/${conn.database}`})
                </option>
              ))}
            </select>
            <div className="absolute inset-y-0 right-0 flex items-center px-2 pointer-events-none">
              <ChevronDown className="h-4 w-4 text-gray-400" />
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={handleLoadSampleDb}
          disabled={loadingSample}
          className="inline-flex items-center px-3 py-2 border border-emerald-600 text-emerald-700 bg-emerald-50 hover:bg-emerald-100 text-sm font-medium rounded-md disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4 mr-1.5" />
          {loadingSample ? 'Loading...' : 'Sample DB'}
        </button>
      </div>

      {activeConnection && (
        <div className="bg-gray-50 p-4 rounded-md border border-gray-200">
          <div className="flex justify-between items-center mb-2">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-medium text-gray-900">{activeConnection.name}</h3>
              <span className="px-2 py-0.5 text-xs font-semibold rounded bg-blue-100 text-blue-800 uppercase">
                {activeConnection.db_type}
              </span>
            </div>
            <button
              onClick={() => handleDeleteConnection(activeConnection.id)}
              className="text-red-600 hover:text-red-800"
              title="Delete connection"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
          {activeConnection.db_type === 'sqlite' ? (
            <div className="text-sm text-gray-600 truncate">
              <span className="font-medium">SQLite Path:</span> {activeConnection.database}
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2 text-sm text-gray-600">
              <div>
                <span className="font-medium">Host:</span> {activeConnection.host}
              </div>
              <div>
                <span className="font-medium">Port:</span> {activeConnection.port}
              </div>
              <div>
                <span className="font-medium">Database:</span> {activeConnection.database}
              </div>
              <div>
                <span className="font-medium">Username:</span> {activeConnection.username}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
