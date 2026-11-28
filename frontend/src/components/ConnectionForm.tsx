import React, { useState } from 'react';
import { DatabaseIcon, ServerIcon, KeyIcon, Database as DatabaseCheck } from 'lucide-react';
import { useAppContext } from '../context/AppContext';
import { apiClient } from '../api/client';
import { DbType } from '../types';

interface ConnectionFormProps {
  onComplete: () => void;
}

export const ConnectionForm: React.FC<ConnectionFormProps> = ({ onComplete }) => {
  const { setConnections, setActiveConnection } = useAppContext();

  const [formData, setFormData] = useState({
    name: '',
    db_type: 'mysql' as DbType,
    host: 'localhost',
    port: 3306,
    database: '',
    username: 'root',
    password: '',
  });

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [connectionStatus, setConnectionStatus] = useState<null | 'testing' | 'success' | 'error'>(null);
  const [statusMessage, setStatusMessage] = useState('');

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: name === 'port' ? parseInt(value, 10) || 0 : value,
    }));
  };

  const testConnection = async () => {
    setConnectionStatus('testing');
    setStatusMessage('');
    try {
      const response = await apiClient.post('/connections/test_preview/', formData);
      if (response.data.success) {
        setConnectionStatus('success');
        setStatusMessage(response.data.message);
      } else {
        setConnectionStatus('error');
        setStatusMessage(response.data.message);
      }
    } catch (error: unknown) {
      const err = error as { response?: { data?: { message?: string } } };
      setConnectionStatus('error');
      setStatusMessage(err.response?.data?.message || 'Failed to test connection');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setStatusMessage('');

    try {
      const response = await apiClient.post('/connections/', formData);
      const connectionsResponse = await apiClient.get('/connections/');
      setConnections(connectionsResponse.data);
      setActiveConnection(response.data);
      onComplete();
    } catch (error: unknown) {
      const err = error as { response?: { data?: { message?: string } } };
      setConnectionStatus('error');
      setStatusMessage(err.response?.data?.message || 'Failed to create connection');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="bg-white rounded-lg">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="name" className="block text-sm font-medium text-gray-700">
              Connection Name
            </label>
            <div className="mt-1 relative rounded-md shadow-sm">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <DatabaseIcon className="h-5 w-5 text-gray-400" />
              </div>
              <input
                type="text"
                name="name"
                id="name"
                className="focus:ring-blue-500 focus:border-blue-500 block w-full pl-10 pr-3 py-2 border border-gray-300 rounded-md"
                placeholder="Analytics DB"
                value={formData.name}
                onChange={handleChange}
                required
              />
            </div>
          </div>

          <div>
            <label htmlFor="db_type" className="block text-sm font-medium text-gray-700">
              Database Engine
            </label>
            <select
              name="db_type"
              id="db_type"
              value={formData.db_type}
              onChange={handleChange}
              className="mt-1 focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
            >
              <option value="mysql">MySQL</option>
              <option value="sqlite">SQLite (Local File)</option>
            </select>
          </div>

          <div className={formData.db_type === 'sqlite' ? 'md:col-span-2' : ''}>
            <label htmlFor="database" className="block text-sm font-medium text-gray-700">
              {formData.db_type === 'sqlite' ? 'SQLite File Path' : 'Database Name'}
            </label>
            <input
              type="text"
              name="database"
              id="database"
              className="mt-1 focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder={formData.db_type === 'sqlite' ? '/path/to/database.sqlite3' : 'my_database'}
              value={formData.database}
              onChange={handleChange}
              required
            />
          </div>

          {formData.db_type === 'mysql' && (
            <>
              <div>
                <label htmlFor="host" className="block text-sm font-medium text-gray-700">
                  Host
                </label>
                <div className="mt-1 relative rounded-md shadow-sm">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                    <ServerIcon className="h-5 w-5 text-gray-400" />
                  </div>
                  <input
                    type="text"
                    name="host"
                    id="host"
                    className="focus:ring-blue-500 focus:border-blue-500 block w-full pl-10 pr-3 py-2 border border-gray-300 rounded-md"
                    placeholder="localhost"
                    value={formData.host}
                    onChange={handleChange}
                    required
                  />
                </div>
              </div>

              <div>
                <label htmlFor="port" className="block text-sm font-medium text-gray-700">
                  Port
                </label>
                <input
                  type="number"
                  name="port"
                  id="port"
                  className="mt-1 focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
                  value={formData.port}
                  onChange={handleChange}
                  required
                />
              </div>

              <div>
                <label htmlFor="username" className="block text-sm font-medium text-gray-700">
                  Username
                </label>
                <input
                  type="text"
                  name="username"
                  id="username"
                  className="mt-1 focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
                  placeholder="root"
                  value={formData.username}
                  onChange={handleChange}
                  required
                />
              </div>

              <div>
                <label htmlFor="password" className="block text-sm font-medium text-gray-700">
                  Password (Encrypted at rest)
                </label>
                <div className="mt-1 relative rounded-md shadow-sm">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                    <KeyIcon className="h-5 w-5 text-gray-400" />
                  </div>
                  <input
                    type="password"
                    name="password"
                    id="password"
                    className="focus:ring-blue-500 focus:border-blue-500 block w-full pl-10 pr-3 py-2 border border-gray-300 rounded-md"
                    value={formData.password}
                    onChange={handleChange}
                  />
                </div>
              </div>
            </>
          )}
        </div>

        {connectionStatus && (
          <div
            className={`mt-2 p-3 rounded-md ${
              connectionStatus === 'testing'
                ? 'bg-blue-50 text-blue-700'
                : connectionStatus === 'success'
                ? 'bg-green-50 text-green-700'
                : 'bg-red-50 text-red-700'
            }`}
          >
            {connectionStatus === 'testing' && <span>Testing connection...</span>}
            {connectionStatus === 'success' && (
              <div className="flex items-center">
                <DatabaseCheck className="mr-2 h-5 w-5 text-green-500" />
                <span>{statusMessage || 'Connection successful!'}</span>
              </div>
            )}
            {connectionStatus === 'error' && (
              <div>
                <p className="font-medium">Connection failed</p>
                <p className="text-sm">{statusMessage}</p>
              </div>
            )}
          </div>
        )}

        <div className="flex justify-end space-x-3">
          <button
            type="button"
            onClick={testConnection}
            className="px-4 py-2 border border-gray-300 shadow-sm text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50"
            disabled={isSubmitting || connectionStatus === 'testing'}
          >
            Test Connection
          </button>

          <button
            type="submit"
            className="px-4 py-2 bg-blue-600 border border-transparent rounded-md shadow-sm text-sm font-medium text-white hover:bg-blue-700"
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Saving...' : 'Save Connection'}
          </button>
        </div>
      </form>
    </div>
  );
};
