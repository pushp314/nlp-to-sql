import React, { useState } from 'react';
import { Send, Lightbulb, Cpu, ShieldCheck, Wand2, BookOpen } from 'lucide-react';
import { useAppContext } from '../context/AppContext';
import { apiClient } from '../api/client';
import { RetrievalMode } from '../types';

export const NaturalLanguageInput: React.FC = () => {
  const {
    activeConnection,
    currentQuery,
    setCurrentQuery,
    setSqlResult,
    setLatestQueryMeta,
    setQueryResult,
    setQueryHistory,
    setIsLoading,
    localModels,
    ollamaAvailable,
    selectedModel,
    setSelectedModel,
    inferenceMode,
    setInferenceMode,
    retrievalMode,
    setRetrievalMode,
    autoRepair,
    setAutoRepair,
  } = useAppContext();

  const [examplesOpen, setExamplesOpen] = useState(false);
  const [autoExecute, setAutoExecute] = useState(true);

  const examples = [
    'Show the top 5 products by total revenue across delivered orders',
    'Calculate total spending per customer in Germany ordered from highest to lowest',
    'Count distinct customers who have placed an order',
    'List customers who have placed more than one order along with their order count',
    'Show all products with stock quantity below 20 and their category name',
  ];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentQuery.trim()) return;

    if (!activeConnection) {
      alert('Please connect to a database first');
      return;
    }

    setIsLoading(true);
    setQueryResult(null);

    try {
      const queryResponse = await apiClient.post('/queries/', {
        natural_language_query: currentQuery,
        connection_id: activeConnection.id,
        mode: inferenceMode,
        model: selectedModel,
        retrieval_mode: inferenceMode === 'rule_based' ? 'zero_shot' : retrievalMode,
        auto_repair: autoRepair,
        use_schema_linking: true,
        include_retrieval_details: true,
      });

      const meta = queryResponse.data;
      setSqlResult(meta.sql_query);
      setLatestQueryMeta(meta);
      setQueryHistory(prev => [meta, ...prev]);

      if (autoExecute && meta.validation?.is_valid && meta.validation?.is_read_only) {
        try {
          const executeResponse = await apiClient.post('/queries/execute/', {
            sql_query: meta.sql_query,
            connection_id: activeConnection.id,
            allow_mutations: false,
          });
          setQueryResult(executeResponse.data);
        } catch (execErr: unknown) {
          const err = execErr as { response?: { data?: { error?: string; validation?: never } } };
          setQueryResult({
            error: err.response?.data?.error || 'Failed to execute generated SQL.',
            validation: err.response?.data?.validation,
          });
        }
      } else if (meta.validation && !meta.validation.is_valid) {
        setQueryResult({
          error: meta.validation.error || 'Generated SQL failed safety validation.',
          validation: meta.validation,
        });
      }
    } catch (error: unknown) {
      const err = error as { response?: { data?: { error?: string } } };
      console.error('Error processing query:', error);
      setQueryResult({
        error:
          err.response?.data?.error ||
          'Failed to translate query. Check backend and local Ollama service.',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const selectExample = (example: string) => {
    setCurrentQuery(example);
    setExamplesOpen(false);
  };

  return (
    <div>
      {/* Local LLM & ADS Retrieval Controls */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3 bg-gray-50 p-3 rounded-md border border-gray-200">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5 text-sm">
            <Cpu className="h-4 w-4 text-blue-600" />
            <span className="font-medium text-gray-700">Engine:</span>
            <select
              value={inferenceMode === 'rule_based' ? 'rule_based' : selectedModel}
              onChange={e => {
                const val = e.target.value;
                if (val === 'rule_based') {
                  setInferenceMode('rule_based');
                } else {
                  setInferenceMode('llm');
                  setSelectedModel(val);
                }
              }}
              className="text-sm border border-gray-300 rounded px-2 py-1 bg-white focus:ring-blue-500 focus:border-blue-500"
            >
              {ollamaAvailable && localModels.length > 0 ? (
                localModels.map(m => (
                  <option key={m.name} value={m.name}>
                    Ollama: {m.name} ({m.parameter_size || `${m.size_gb}GB`})
                  </option>
                ))
              ) : (
                <option value="qwen2.5-coder:7b">Ollama: qwen2.5-coder:7b (offline?)</option>
              )}
              <option value="rule_based">Baseline: Rule-Based (NLTK/Regex)</option>
            </select>
          </div>

          {inferenceMode === 'llm' && (
            <div className="flex items-center gap-1.5 text-sm">
              <BookOpen className="h-4 w-4 text-indigo-600" />
              <span className="font-medium text-gray-700">ADS Retrieval:</span>
              <select
                value={retrievalMode}
                onChange={e => setRetrievalMode(e.target.value as RetrievalMode)}
                className="text-sm border border-gray-300 rounded px-2 py-1 bg-white focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="hybrid">Hybrid (AST + GNN)</option>
                <option value="structure_only">Structure Only (AST pq-gram)</option>
                <option value="graph_only">Graph Only (Contrastive GNN)</option>
                <option value="random">Random Demonstrations</option>
                <option value="zero_shot">Zero-Shot (No Demos)</option>
              </select>
            </div>
          )}

          <span
            className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${
              ollamaAvailable ? 'bg-green-100 text-green-800' : 'bg-amber-100 text-amber-800'
            }`}
          >
            {ollamaAvailable ? 'Local Ollama Ready' : 'Ollama Offline'}
          </span>
        </div>

        <div className="flex items-center gap-4 text-xs text-gray-700">
          <label className="inline-flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={autoRepair}
              onChange={e => setAutoRepair(e.target.checked)}
              className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
            />
            <Wand2 className="h-3.5 w-3.5 text-purple-600" />
            <span>Bounded Repair</span>
          </label>

          <label className="inline-flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={autoExecute}
              onChange={e => setAutoExecute(e.target.checked)}
              className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
            />
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            <span>Auto-Run Read-Only</span>
          </label>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="relative">
          <textarea
            value={currentQuery}
            onChange={e => setCurrentQuery(e.target.value)}
            className="block w-full px-4 py-3 pr-10 border border-gray-300 rounded-md shadow-sm focus:ring-blue-500 focus:border-blue-500"
            placeholder="Ask a question about your database in plain English..."
            rows={3}
            disabled={!activeConnection}
          />

          <div className="absolute right-2 top-2">
            <button
              type="button"
              onClick={() => setExamplesOpen(!examplesOpen)}
              className="text-gray-400 hover:text-gray-600"
              title="Query Examples"
            >
              <Lightbulb className="h-5 w-5" />
            </button>

            {examplesOpen && (
              <div className="absolute right-0 mt-1 w-80 bg-white border border-gray-200 rounded-md shadow-lg z-20">
                <div className="py-1">
                  <div className="px-4 py-2 text-xs text-gray-500 uppercase font-semibold border-b border-gray-100">
                    Example Analytical Queries
                  </div>
                  {examples.map((example, index) => (
                    <button
                      key={index}
                      type="button"
                      className="block w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
                      onClick={() => selectExample(example)}
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            className="inline-flex items-center px-4 py-2 border border-transparent text-sm font-medium rounded-md shadow-sm text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 disabled:opacity-50 disabled:cursor-not-allowed"
            disabled={!activeConnection || !currentQuery.trim()}
          >
            <Send className="h-4 w-4 mr-2" />
            {autoExecute ? 'Translate & Execute' : 'Translate to SQL'}
          </button>
        </div>
      </form>

      {!activeConnection && (
        <div className="mt-3 text-sm text-gray-500 bg-gray-50 p-3 rounded-md">
          Connect a database or click <strong>Load Sample E-Commerce DB</strong> above to start querying.
        </div>
      )}
    </div>
  );
};
