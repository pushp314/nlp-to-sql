import React from 'react';
import { Clock, RefreshCw } from 'lucide-react';
import { useAppContext } from '../context/AppContext';
import { formatDistanceToNow } from '../utils/dateUtils';
import { NLQuery } from '../types';

export const QueryHistory: React.FC = () => {
  const { queryHistory, setCurrentQuery, setSqlResult, setLatestQueryMeta } = useAppContext();

  const handleUseQuery = (query: NLQuery) => {
    setCurrentQuery(query.natural_language_query);
    setSqlResult(query.sql_query);
    setLatestQueryMeta(query);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  if (queryHistory.length === 0) {
    return (
      <div className="text-center py-6">
        <Clock className="mx-auto h-10 w-10 text-gray-400" />
        <h3 className="mt-2 text-sm font-medium text-gray-900">No query history</h3>
        <p className="mt-1 text-sm text-gray-500">Your executed queries will appear here.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {queryHistory.slice(0, 15).map((query, index) => (
        <div
          key={query.id || index}
          className="bg-gray-50 p-4 rounded-md hover:bg-gray-100 transition-colors border border-gray-200"
        >
          <div className="flex justify-between items-start gap-2">
            <div>
              <p className="text-sm font-medium text-gray-900">{query.natural_language_query}</p>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-gray-500">
                <span>{formatDistanceToNow(new Date(query.created_at))} ago</span>
                {query.model_used && (
                  <span className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-medium">
                    {query.model_used}
                  </span>
                )}
                {typeof query.latency_ms === 'number' && query.latency_ms > 0 && (
                  <span>{query.latency_ms} ms</span>
                )}
              </div>
            </div>
            <button
              onClick={() => handleUseQuery(query)}
              className="p-1 text-blue-600 hover:text-blue-800"
              title="Load this query"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
          <div className="mt-2">
            <pre className="text-xs text-gray-600 bg-gray-100 p-2 rounded overflow-x-auto">
              {query.sql_query}
            </pre>
          </div>
        </div>
      ))}
    </div>
  );
};
