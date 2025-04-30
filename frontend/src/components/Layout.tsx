import React, { ReactNode } from 'react';
import { DatabaseIcon, MessagesSquare, Code2, GanttChart, Table2 } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

interface LayoutProps {
  children: ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const { activeTab, setActiveTab } = useAppContext();

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      {/* Header */}
      <header className="bg-white shadow-sm border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 flex justify-between items-center">
          <div className="flex items-center space-x-2">
            <DatabaseIcon className="h-8 w-8 text-blue-500" />
            <h1 className="text-xl font-bold text-gray-900">NLP to SQL</h1>
          </div>
          <nav className="flex space-x-4">
            <button 
              className={`px-3 py-2 rounded-md text-sm font-medium ${
                activeTab === 'query' 
                  ? 'bg-blue-100 text-blue-700' 
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
              }`}
              onClick={() => setActiveTab('query')}
            >
              <div className="flex items-center space-x-1">
                <MessagesSquare className="h-4 w-4" />
                <span>Query</span>
              </div>
            </button>
            
            <button 
              className={`px-3 py-2 rounded-md text-sm font-medium ${
                activeTab === 'manage' 
                  ? 'bg-blue-100 text-blue-700' 
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
              }`}
              onClick={() => setActiveTab('manage')}
            >
              <div className="flex items-center space-x-1">
                <Table2 className="h-4 w-4" />
                <span>Manage</span>
              </div>
            </button>
            
            <button 
              className={`px-3 py-2 rounded-md text-sm font-medium ${
                activeTab === 'orm' 
                  ? 'bg-blue-100 text-blue-700' 
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
              }`}
              onClick={() => setActiveTab('orm')}
            >
              <div className="flex items-center space-x-1">
                <Code2 className="h-4 w-4" />
                <span>ORM</span>
              </div>
            </button>
            
            <button 
              className={`px-3 py-2 rounded-md text-sm font-medium ${
                activeTab === 'diagram' 
                  ? 'bg-blue-100 text-blue-700' 
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
              }`}
              onClick={() => setActiveTab('diagram')}
            >
              <div className="flex items-center space-x-1">
                <GanttChart className="h-4 w-4" />
                <span>Diagram</span>
              </div>
            </button>
          </nav>
        </div>
      </header>
      
      {/* Main content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {children}
      </main>
      
      {/* Footer */}
      <footer className="bg-white border-t border-gray-200 py-4">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <p className="text-center text-sm text-gray-500">
            NLP to SQL Converter &copy; {new Date().getFullYear()}
          </p>
        </div>
      </footer>
    </div>
  );
};