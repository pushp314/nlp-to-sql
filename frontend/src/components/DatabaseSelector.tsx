import React, { useEffect } from 'react';
import axios from 'axios';
import { Database, Trash2, ChevronDown } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

export const DatabaseSelector: React.FC = () => {
  const { connections, setConnections, activeConnection, setActiveConnection } = useAppContext();

  useEffect(() => {
    // Set the first connection as active if none is selected
    if (connections.length > 0 && !activeConnection) {
      setActiveConnection(connections[0]);
    }
  }, [connections, activeConnection, setActiveConnection]);

  const handleConnectionChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const connectionId = parseInt(e.target.value);
    const selected = connections.find(conn => conn.id === connectionId) || null;
    setActiveConnection(selected);
  };

  const handleDeleteConnection = async (id: number) => {
    if (window.confirm('Are you sure you want to delete this connection?')) {
      try {
        await axios.delete(`http://localhost:8000/api/connections/${id}/`);
        // Update the connections list
        const updatedConnections = connections.filter(conn => conn.id !== id);
        setConnections(updatedConnections);
        // If the active connection was deleted, set the first available one as active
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
          Start by adding a new database connection.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="relative">
        <label htmlFor="connection-select" className="block text-sm font-medium text-gray-700 mb-1">
          Active Connection
        </label>
        <div className="relative">
          <select
            id="connection-select"
            value={activeConnection?.id || ''}
            onChange={handleConnectionChange}
            className="block w-full pl-3 pr-10 py-2 text-base border-gray-300 focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm rounded-md"
          >
            {connections.map(conn => (
              <option key={conn.id} value={conn.id}>
                {conn.name} ({conn.host}:{conn.port}/{conn.database})
              </option>
            ))}
          </select>
          <div className="absolute inset-y-0 right-0 flex items-center px-2 pointer-events-none">
            <ChevronDown className="h-4 w-4 text-gray-400" />
          </div>
        </div>
      </div>

      {activeConnection && (
        <div className="bg-gray-50 p-4 rounded-md">
          <div className="flex justify-between items-center mb-2">
            <h3 className="text-sm font-medium text-gray-900">{activeConnection.name}</h3>
            <button
              onClick={() => handleDeleteConnection(activeConnection.id)}
              className="text-red-600 hover:text-red-800"
              title="Delete connection"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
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
        </div>
      )}
    </div>
  );
};