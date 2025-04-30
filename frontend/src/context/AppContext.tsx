import React, { createContext, useContext, useState, ReactNode } from 'react';
import { DatabaseConnection, NLQuery, QueryResult } from '../types';

type Tab = 'query' | 'orm' | 'diagram' | 'manage';

interface AppContextType {
  activeTab: Tab;
  setActiveTab: (tab: Tab) => void;
  connections: DatabaseConnection[];
  setConnections: (connections: DatabaseConnection[]) => void;
  activeConnection: DatabaseConnection | null;
  setActiveConnection: (connection: DatabaseConnection | null) => void;
  queryHistory: NLQuery[];
  setQueryHistory: (history: NLQuery[]) => void;
  currentQuery: string;
  setCurrentQuery: (query: string) => void;
  sqlResult: string;
  setSqlResult: (result: string) => void;
  queryResult: QueryResult | null;
  setQueryResult: (result: QueryResult | null) => void;
  ormCode: string;
  setOrmCode: (code: string) => void;
  erDiagram: string;
  setErDiagram: (diagram: string) => void;
  isLoading: boolean;
  setIsLoading: (loading: boolean) => void;
}

const AppContext = createContext<AppContextType | undefined>(undefined);

export const AppProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [activeTab, setActiveTab] = useState<Tab>('query');
  const [connections, setConnections] = useState<DatabaseConnection[]>([]);
  const [activeConnection, setActiveConnection] = useState<DatabaseConnection | null>(null);
  const [queryHistory, setQueryHistory] = useState<NLQuery[]>([]);
  const [currentQuery, setCurrentQuery] = useState<string>('');
  const [sqlResult, setSqlResult] = useState<string>('');
  const [queryResult, setQueryResult] = useState<QueryResult | null>(null);
  const [ormCode, setOrmCode] = useState<string>('');
  const [erDiagram, setErDiagram] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);

  return (
    <AppContext.Provider
      value={{
        activeTab,
        setActiveTab,
        connections,
        setConnections,
        activeConnection,
        setActiveConnection,
        queryHistory,
        setQueryHistory,
        currentQuery,
        setCurrentQuery,
        sqlResult,
        setSqlResult,
        queryResult,
        setQueryResult,
        ormCode,
        setOrmCode,
        erDiagram,
        setErDiagram,
        isLoading,
        setIsLoading,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export const useAppContext = (): AppContextType => {
  const context = useContext(AppContext);
  if (context === undefined) {
    throw new Error('useAppContext must be used within an AppProvider');
  }
  return context;
};