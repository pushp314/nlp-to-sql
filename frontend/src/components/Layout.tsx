import React, { ReactNode } from 'react';
import { DatabaseIcon, MessagesSquare, Code2, GanttChart, Table2, PenTool } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

interface LayoutProps {
  children: ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const { activeTab, setActiveTab } = useAppContext();

  const navBtn = (tab: 'query' | 'design' | 'manage' | 'orm' | 'diagram', label: string, Icon: React.FC<{ className?: string }>) => (
    <button
      className={`px-3 py-2 rounded-md text-sm font-medium ${
        activeTab === tab
          ? 'bg-blue-100 text-blue-700'
          : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
      }`}
      onClick={() => setActiveTab(tab)}
    >
      <div className="flex items-center space-x-1">
        <Icon className="h-4 w-4" />
        <span>{label}</span>
      </div>
    </button>
  );

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <header className="bg-white shadow-sm border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 flex flex-wrap justify-between items-center gap-3">
          <div className="flex items-center space-x-2">
            <DatabaseIcon className="h-8 w-8 text-blue-500" />
            <h1 className="text-xl font-bold text-gray-900">NLP to SQL &amp; ADS</h1>
          </div>
          <nav className="flex flex-wrap gap-2">
            {navBtn('query', 'Query DB', MessagesSquare)}
            {navBtn('design', 'Design a schema', PenTool)}
            {navBtn('manage', 'Manage', Table2)}
            {navBtn('orm', 'ORM', Code2)}
            {navBtn('diagram', 'Diagram', GanttChart)}
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {children}
      </main>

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
