import React, { createContext, useContext, useState, ReactNode, useCallback } from 'react';
import { DatabaseConnection, LocalModel, NLQuery, QueryResult, RetrievalMode } from '../types';

type Tab = 'query' | 'design' | 'orm' | 'diagram' | 'manage';
export type InferenceMode = 'llm' | 'rule_based';

interface AppContextType {
  activeTab: Tab;
  setActiveTab: (tab: Tab) => void;
  connections: DatabaseConnection[];
  setConnections: (connections: DatabaseConnection[]) => void;
  activeConnection: DatabaseConnection | null;
  setActiveConnection: (connection: DatabaseConnection | null) => void;
  queryHistory: NLQuery[];
  setQueryHistory: React.Dispatch<React.SetStateAction<NLQuery[]>>;
  currentQuery: string;
  setCurrentQuery: (query: string) => void;
  sqlResult: string;
  setSqlResult: (result: string) => void;
  latestQueryMeta: NLQuery | null;
  setLatestQueryMeta: (meta: NLQuery | null) => void;
  queryResult: QueryResult | null;
  setQueryResult: (result: QueryResult | null) => void;
  ormCode: string;
  setOrmCode: (code: string) => void;
  erDiagram: string;
  setErDiagram: (diagram: string) => void;
  isLoading: boolean;
  setIsLoading: (loading: boolean) => void;
  localModels: LocalModel[];
  setLocalModels: (models: LocalModel[]) => void;
  ollamaAvailable: boolean;
  setOllamaAvailable: (available: boolean) => void;
  selectedModel: string;
  setSelectedModel: (model: string) => void;
  inferenceMode: InferenceMode;
  setInferenceMode: (mode: InferenceMode) => void;
  retrievalMode: RetrievalMode;
  setRetrievalMode: (mode: RetrievalMode) => void;
  autoRepair: boolean;
  setAutoRepair: (enabled: boolean) => void;
}

const AppContext = createContext<AppContextType | undefined>(undefined);

export const AppProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [activeTab, setActiveTab] = useState<Tab>('query');
  const [connections, setConnections] = useState<DatabaseConnection[]>([]);
  const [activeConnection, _setActiveConnection] = useState<DatabaseConnection | null>(null);
  const [queryHistory, setQueryHistory] = useState<NLQuery[]>([]);
  const [currentQuery, setCurrentQuery] = useState<string>('');
  const [sqlResult, setSqlResult] = useState<string>('');
  const [latestQueryMeta, setLatestQueryMeta] = useState<NLQuery | null>(null);
  const [queryResult, setQueryResult] = useState<QueryResult | null>(null);
  const [ormCode, setOrmCode] = useState<string>('');
  const [erDiagram, setErDiagram] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);

  const [localModels, setLocalModels] = useState<LocalModel[]>([]);
  const [ollamaAvailable, setOllamaAvailable] = useState<boolean>(false);
  const [selectedModel, setSelectedModel] = useState<string>('qwen2.5-coder:7b');
  const [inferenceMode, setInferenceMode] = useState<InferenceMode>('llm');
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>('hybrid');
  const [autoRepair, setAutoRepair] = useState<boolean>(true);

  const setActiveConnection = useCallback((connection: DatabaseConnection | null) => {
    _setActiveConnection(prev => {
      if (prev?.id !== connection?.id) {
        setOrmCode('');
        setErDiagram('');
        setQueryResult(null);
      }
      return connection;
    });
  }, []);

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
        latestQueryMeta,
        setLatestQueryMeta,
        queryResult,
        setQueryResult,
        ormCode,
        setOrmCode,
        erDiagram,
        setErDiagram,
        isLoading,
        setIsLoading,
        localModels,
        setLocalModels,
        ollamaAvailable,
        setOllamaAvailable,
        selectedModel,
        setSelectedModel,
        inferenceMode,
        setInferenceMode,
        retrievalMode,
        setRetrievalMode,
        autoRepair,
        setAutoRepair,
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
