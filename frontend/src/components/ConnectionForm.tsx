import React, { useState } from 'react';
import axios from 'axios';
import { DatabaseIcon, ServerIcon, KeyIcon, Database as DatabaseCheck } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

interface ConnectionFormProps {
  onComplete: () => void;
}

export const ConnectionForm: React.FC<ConnectionFormProps> = ({ onComplete }) => {
  const { setConnections, setActiveConnection } = useAppContext();
  
  const [formData, setFormData] = useState({
    name: '',
    host: 'localhost',
    port: 3306,
    database: '',
    username: 'root',
    password: ''
  });
  
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [connectionStatus, setConnectionStatus] = useState<null | 'testing' | 'success' | 'error'>(null);
  const [errorMessage, setErrorMessage] = useState('');
  
  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: name === 'port' ? parseInt(value) : value
    }));
  };
  
  const testConnection = async () => {
    setConnectionStatus('testing');
    try {
      const response = await axios.post('http://localhost:8000/api/connections/', formData);
      const testResponse = await axios.get(`http://localhost:8000/api/connections/${response.data.id}/test_connection/`);
      
      if (testResponse.data.success) {
        setConnectionStatus('success');
        // Delete the temporary connection used for testing
        await axios.delete(`http://localhost:8000/api/connections/${response.data.id}/`);
      } else {
        setConnectionStatus('error');
        setErrorMessage(testResponse.data.message);
        // Delete the temporary connection used for testing
        await axios.delete(`http://localhost:8000/api/connections/${response.data.id}/`);
      }
    } catch (error: any) {
      setConnectionStatus('error');
      setErrorMessage(error.response?.data?.message || 'Failed to test connection');
    }
  };
  
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    
    try {
      const response = await axios.post('http://localhost:8000/api/connections/', formData);
      // Refresh the connections list
      const connectionsResponse = await axios.get('http://localhost:8000/api/connections/');
      setConnections(connectionsResponse.data);
      // Set as active connection
      setActiveConnection(response.data);
      onComplete();
    } catch (error: any) {
      setErrorMessage(error.response?.data?.message || 'Failed to create connection');
    } finally {
      setIsSubmitting(false);
    }
  };
  
  return (
    <div className="bg-white rounded-lg">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Connection name */}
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
                placeholder="My Database"
                value={formData.name}
                onChange={handleChange}
                required
              />
            </div>
          </div>
          
          {/* Host */}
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
          
          {/* Port */}
          <div>
            <label htmlFor="port" className="block text-sm font-medium text-gray-700">
              Port
            </label>
            <input
              type="number"
              name="port"
              id="port"
              className="focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
              value={formData.port}
              onChange={handleChange}
              required
            />
          </div>
          
          {/* Database name */}
          <div>
            <label htmlFor="database" className="block text-sm font-medium text-gray-700">
              Database Name
            </label>
            <input
              type="text"
              name="database"
              id="database"
              className="focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder="my_database"
              value={formData.database}
              onChange={handleChange}
              required
            />
          </div>
          
          {/* Username */}
          <div>
            <label htmlFor="username" className="block text-sm font-medium text-gray-700">
              Username
            </label>
            <input
              type="text"
              name="username"
              id="username"
              className="focus:ring-blue-500 focus:border-blue-500 block w-full px-3 py-2 border border-gray-300 rounded-md"
              placeholder="root"
              value={formData.username}
              onChange={handleChange}
              required
            />
          </div>
          
          {/* Password */}
          <div>
            <label htmlFor="password" className="block text-sm font-medium text-gray-700">
              Password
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
        </div>
        
        {/* Connection test status */}
        {connectionStatus && (
          <div className={`mt-2 p-3 rounded-md ${
            connectionStatus === 'testing' ? 'bg-blue-50 text-blue-700' :
            connectionStatus === 'success' ? 'bg-green-50 text-green-700' :
            'bg-red-50 text-red-700'
          }`}>
            {connectionStatus === 'testing' && (
              <div className="flex items-center">
                <div className="animate-spin mr-2 h-4 w-4 border-t-2 border-b-2 border-blue-500 rounded-full"></div>
                <span>Testing connection...</span>
              </div>
            )}
            {connectionStatus === 'success' && (
              <div className="flex items-center">
                <DatabaseCheck className="mr-2 h-5 w-5 text-green-500" />
                <span>Connection successful!</span>
              </div>
            )}
            {connectionStatus === 'error' && (
              <div>
                <p className="font-medium">Connection failed</p>
                <p className="text-sm">{errorMessage}</p>
              </div>
            )}
          </div>
        )}
        
        <div className="flex justify-end space-x-3">
          <button
            type="button"
            onClick={testConnection}
            className="px-4 py-2 border border-gray-300 shadow-sm text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
            disabled={isSubmitting || connectionStatus === 'testing'}
          >
            Test Connection
          </button>
          
          <button
            type="submit"
            className="px-4 py-2 bg-blue-600 border border-transparent rounded-md shadow-sm text-sm font-medium text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
            disabled={isSubmitting}
          >
            {isSubmitting ? (
              <div className="flex items-center">
                <div className="animate-spin mr-2 h-4 w-4 border-t-2 border-b-2 border-white rounded-full"></div>
                <span>Saving...</span>
              </div>
            ) : (
              'Save Connection'
            )}
          </button>
        </div>
      </form>
    </div>
  );
};