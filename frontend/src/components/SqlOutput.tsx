import React, { useState } from 'react';
import {
  Clipboard,
  CheckCircle,
  Play,
  Edit3,
  ShieldCheck,
  AlertTriangle,
  Clock,
  Cpu,
  Layers,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { atomDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { useAppContext } from '../context/AppContext';
import { apiClient } from '../api/client';

export const SqlOutput: React.FC = () => {
  const {
    sqlResult,
    setSqlResult,
    latestQueryMeta,
    activeConnection,
    setQueryResult,
    setIsLoading,
  } = useAppContext();

  const [copied, setCopied] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [showTrace, setShowTrace] = useState(false);

  const copyToClipboard = () => {
    navigator.clipboard.writeText(sqlResult);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const executeQuery = async (allowMutations = false) => {
    if (!activeConnection) {
      alert('Please connect to a database first');
      return;
    }

    setIsLoading(true);
    try {
      const response = await apiClient.post('/queries/execute/', {
        sql_query: sqlResult,
        connection_id: activeConnection.id,
        allow_mutations: allowMutations,
      });
      setQueryResult(response.data);
    } catch (error: any) {
      const errData = error.response?.data;
      if (error.response?.status === 403 && errData?.validation?.requires_confirmation) {
        const confirmed = window.confirm(
          `Safety Guard Warning:\n${errData.error}\n\nDo you explicitly want to execute this mutating query?`
        );
        if (confirmed) {
          await executeQuery(true);
          return;
        }
      }
      setQueryResult({
        error: errData?.error || 'Failed to execute query. Please check syntax.',
        validation: errData?.validation,
      });
    } finally {
      setIsLoading(false);
    }
  };

  const isReadOnly = latestQueryMeta?.validation?.is_read_only ?? latestQueryMeta?.is_read_only ?? true;

  return (
    <div className="space-y-3">
      {/* Telemetry & Safety Badges */}
      {latestQueryMeta && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span
            className={`inline-flex items-center gap-1 px-2 py-1 rounded font-medium ${
              isReadOnly ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
            }`}
          >
            {isReadOnly ? <ShieldCheck className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
            {isReadOnly ? 'AST Read-Only Verified' : 'Mutation Guard'}
          </span>

          {latestQueryMeta.model_used && (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-blue-50 text-blue-700 font-medium">
              <Cpu className="h-3.5 w-3.5" />
              {latestQueryMeta.model_used}
            </span>
          )}

          {typeof latestQueryMeta.latency_ms === 'number' && (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-gray-100 text-gray-700">
              <Clock className="h-3.5 w-3.5" />
              {latestQueryMeta.latency_ms} ms
            </span>
          )}

          {typeof latestQueryMeta.repair_attempts === 'number' && latestQueryMeta.repair_attempts > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-purple-100 text-purple-800 font-medium">
              Self-repaired ({latestQueryMeta.repair_attempts}x)
            </span>
          )}

          {latestQueryMeta.linked_tables && latestQueryMeta.linked_tables.length > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-indigo-50 text-indigo-700">
              <Layers className="h-3.5 w-3.5" />
              Tables: {latestQueryMeta.linked_tables.join(', ')}
            </span>
          )}
        </div>
      )}

      {/* SQL Viewer / Editor */}
      <div className="relative">
        <div className="absolute right-2 top-2 flex space-x-2 z-10">
          <button
            type="button"
            onClick={() => setIsEditing(!isEditing)}
            className={`p-1.5 rounded-md ${
              isEditing ? 'bg-amber-100 text-amber-700' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
            }`}
            title={isEditing ? 'Switch to Highlighted View' : 'Edit SQL before executing'}
          >
            <Edit3 className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={copyToClipboard}
            className="p-1.5 rounded-md bg-gray-100 text-gray-600 hover:bg-gray-200"
            title="Copy SQL"
          >
            {copied ? (
              <CheckCircle className="h-4 w-4 text-green-500" />
            ) : (
              <Clipboard className="h-4 w-4" />
            )}
          </button>

          <button
            type="button"
            onClick={() => executeQuery(false)}
            className="px-2.5 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 inline-flex items-center gap-1 text-xs font-medium"
            title="Run SQL"
            disabled={!activeConnection}
          >
            <Play className="h-3.5 w-3.5" />
            Run
          </button>
        </div>

        {isEditing ? (
          <textarea
            value={sqlResult}
            onChange={e => setSqlResult(e.target.value)}
            rows={5}
            className="w-full font-mono text-sm p-4 pr-36 rounded-md bg-gray-900 text-green-300 border border-gray-700 focus:ring-blue-500 focus:border-blue-500"
          />
        ) : (
          <div className="rounded-md overflow-hidden">
            <SyntaxHighlighter
              language="sql"
              style={atomDark}
              customStyle={{
                padding: '1rem',
                paddingRight: '9rem',
                borderRadius: '0.375rem',
                fontSize: '0.875rem',
                lineHeight: '1.5',
                margin: 0,
              }}
            >
              {sqlResult}
            </SyntaxHighlighter>
          </div>
        )}
      </div>

      {/* Explanation & Reasoning / Repair Trace */}
      {latestQueryMeta?.explanation && (
        <div className="bg-blue-50 border border-blue-100 rounded-md p-3 text-sm text-blue-900">
          <span className="font-semibold">Explanation: </span>
          {latestQueryMeta.explanation}
        </div>
      )}

      {(latestQueryMeta?.reasoning || (latestQueryMeta?.attempt_trace && latestQueryMeta.attempt_trace.length > 1)) && (
        <div>
          <button
            type="button"
            onClick={() => setShowTrace(!showTrace)}
            className="inline-flex items-center gap-1 text-xs font-medium text-gray-600 hover:text-gray-900"
          >
            {showTrace ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            {showTrace ? 'Hide Reasoning & Repair Trace' : 'View Reasoning & Repair Trace'}
          </button>

          {showTrace && (
            <div className="mt-2 space-y-2 bg-gray-50 border border-gray-200 rounded-md p-3 text-xs text-gray-700">
              {latestQueryMeta?.reasoning && (
                <div>
                  <p className="font-semibold text-gray-900 mb-1">Model Reasoning:</p>
                  <pre className="whitespace-pre-wrap font-mono bg-white p-2 rounded border border-gray-200">
                    {latestQueryMeta.reasoning}
                  </pre>
                </div>
              )}
              {latestQueryMeta?.attempt_trace && latestQueryMeta.attempt_trace.length > 0 && (
                <div>
                  <p className="font-semibold text-gray-900 mb-1">AST & EXPLAIN Trace:</p>
                  <ul className="space-y-1">
                    {latestQueryMeta.attempt_trace.map((step, i) => (
                      <li key={i} className="bg-white p-2 rounded border border-gray-200">
                        <span className="font-semibold">Attempt {step.attempt}:</span>{' '}
                        {step.error ? (
                          <span className="text-red-600">{step.error}</span>
                        ) : (
                          <span className="text-emerald-700">Validated via AST & EXPLAIN</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
