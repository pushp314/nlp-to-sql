import React, { useEffect, useState } from 'react';
import mermaid from 'mermaid';
import {
  Wand2,
  Plus,
  Trash2,
  CheckCircle,
  AlertTriangle,
  Download,
  Clipboard,
  RefreshCw,
} from 'lucide-react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { atomDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { apiClient } from '../api/client';
import { useAppContext } from '../context/AppContext';

interface DraftColumn {
  name: string;
  type: string;
  primary_key: boolean;
  nullable: boolean;
  unique?: boolean;
}

interface DraftTable {
  name: string;
  columns: DraftColumn[];
}

interface DraftRelationship {
  source_table: string;
  source_column: string;
  target_table: string;
  target_column: string;
  on_delete: string;
}

interface SchemaDraft {
  title: string;
  tables: DraftTable[];
  relationships: DraftRelationship[];
}

interface ValidationState {
  is_valid: boolean;
  errors: string[];
  warnings: string[];
}

const PG_TYPES = [
  'SERIAL',
  'INTEGER',
  'BIGINT',
  'VARCHAR(150)',
  'TEXT',
  'DECIMAL(10, 2)',
  'BOOLEAN',
  'DATE',
  'TIMESTAMP',
  'UUID',
  'JSONB',
];

export const SchemaDesigner: React.FC = () => {
  const { selectedModel, ollamaAvailable } = useAppContext();
  const [brief, setBrief] = useState('A library with books, members, and loans');
  const [mode, setMode] = useState<'llm' | 'rule_based'>('rule_based');
  const [draft, setDraft] = useState<SchemaDraft | null>(null);
  const [validation, setValidation] = useState<ValidationState | null>(null);
  const [pgDdl, setPgDdl] = useState('');
  const [mermaidCode, setMermaidCode] = useState('');
  const [engineUsed, setEngineUsed] = useState('');
  const [loading, setLoading] = useState(false);
  const [copiedDdl, setCopiedDdl] = useState(false);

  const generateDraft = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!brief.trim()) return;
    setLoading(true);
    try {
      const res = await apiClient.post('/schema-design/draft/', {
        brief,
        mode,
        model: selectedModel,
      });
      setDraft(res.data.draft);
      setValidation(res.data.validation);
      setPgDdl(res.data.postgresql_ddl);
      setMermaidCode(res.data.mermaid_diagram);
      setEngineUsed(res.data.engine);
    } catch (err) {
      console.error('Schema generation failed:', err);
    } finally {
      setLoading(false);
    }
  };

  const syncValidation = async (updatedDraft: SchemaDraft) => {
    setDraft(updatedDraft);
    try {
      const res = await apiClient.post('/schema-design/validate/', { draft: updatedDraft });
      setValidation(res.data.validation);
      setPgDdl(res.data.postgresql_ddl);
      setMermaidCode(res.data.mermaid_diagram);
    } catch (err) {
      console.error('Validation error:', err);
    }
  };

  useEffect(() => {
    let cancelled = false;
    const render = async () => {
      if (!mermaidCode) return;
      const clean = mermaidCode.replace(/```mermaid|```/g, '').trim();
      try {
        const { svg } = await mermaid.render(`design-erd-${Date.now()}`, clean);
        if (!cancelled) {
          const el = document.getElementById('design-diagram-container');
          if (el) el.innerHTML = svg;
        }
      } catch (err) {
        console.error('Mermaid render failed:', err);
      }
    };
    render();
    return () => {
      cancelled = true;
    };
  }, [mermaidCode]);

  const addTable = () => {
    if (!draft) return;
    const next: SchemaDraft = {
      ...draft,
      tables: [
        ...draft.tables,
        {
          name: `entity_${draft.tables.length + 1}`,
          columns: [
            { name: 'id', type: 'SERIAL', primary_key: true, nullable: false },
            { name: 'name', type: 'VARCHAR(150)', primary_key: false, nullable: false },
          ],
        },
      ],
    };
    syncValidation(next);
  };

  const removeTable = (idx: number) => {
    if (!draft) return;
    const removedName = draft.tables[idx].name;
    const next: SchemaDraft = {
      ...draft,
      tables: draft.tables.filter((_, i) => i !== idx),
      relationships: draft.relationships.filter(
        r => r.source_table !== removedName && r.target_table !== removedName
      ),
    };
    syncValidation(next);
  };

  const updateTableName = (idx: number, name: string) => {
    if (!draft) return;
    const oldName = draft.tables[idx].name;
    const nextTables = draft.tables.map((t, i) => (i === idx ? { ...t, name } : t));
    const nextRels = draft.relationships.map(r => ({
      ...r,
      source_table: r.source_table === oldName ? name : r.source_table,
      target_table: r.target_table === oldName ? name : r.target_table,
    }));
    syncValidation({ ...draft, tables: nextTables, relationships: nextRels });
  };

  const addColumn = (tIdx: number) => {
    if (!draft) return;
    const nextTables = draft.tables.map((t, i) =>
      i === tIdx
        ? {
            ...t,
            columns: [
              ...t.columns,
              {
                name: `col_${t.columns.length + 1}`,
                type: 'TEXT',
                primary_key: false,
                nullable: true,
              },
            ],
          }
        : t
    );
    syncValidation({ ...draft, tables: nextTables });
  };

  const updateColumn = (tIdx: number, cIdx: number, patch: Partial<DraftColumn>) => {
    if (!draft) return;
    const nextTables = draft.tables.map((t, i) =>
      i === tIdx
        ? {
            ...t,
            columns: t.columns.map((c, j) => (j === cIdx ? { ...c, ...patch } : c)),
          }
        : t
    );
    syncValidation({ ...draft, tables: nextTables });
  };

  const removeColumn = (tIdx: number, cIdx: number) => {
    if (!draft) return;
    const nextTables = draft.tables.map((t, i) =>
      i === tIdx ? { ...t, columns: t.columns.filter((_, j) => j !== cIdx) } : t
    );
    syncValidation({ ...draft, tables: nextTables });
  };

  const addRelationship = () => {
    if (!draft || draft.tables.length < 2) return;
    const src = draft.tables[0];
    const tgt = draft.tables[1];
    const next: SchemaDraft = {
      ...draft,
      relationships: [
        ...draft.relationships,
        {
          source_table: src.name,
          source_column: src.columns[0]?.name || 'id',
          target_table: tgt.name,
          target_column: tgt.columns[0]?.name || 'id',
          on_delete: 'CASCADE',
        },
      ],
    };
    syncValidation(next);
  };

  const updateRelationship = (rIdx: number, patch: Partial<DraftRelationship>) => {
    if (!draft) return;
    const next: SchemaDraft = {
      ...draft,
      relationships: draft.relationships.map((r, i) => (i === rIdx ? { ...r, ...patch } : r)),
    };
    syncValidation(next);
  };

  const removeRelationship = (rIdx: number) => {
    if (!draft) return;
    syncValidation({
      ...draft,
      relationships: draft.relationships.filter((_, i) => i !== rIdx),
    });
  };

  const downloadFile = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  };

  const downloadSvg = () => {
    const svgEl = document.querySelector('#design-diagram-container svg');
    if (!svgEl) return;
    const svgData = new XMLSerializer().serializeToString(svgEl);
    downloadFile(svgData, 'designed_schema.svg', 'image/svg+xml');
  };

  return (
    <div className="space-y-6">
      {/* Brief Input */}
      <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-lg font-medium text-gray-900">Design a Schema (Export Only)</h2>
            <p className="text-xs text-gray-500">
              Generate an editable relational draft, validate PK/FK links &amp; PostgreSQL types, and export DDL + Mermaid ERD without touching any live DB.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span className="font-medium text-gray-700">Generator:</span>
            <select
              value={mode}
              onChange={e => setMode(e.target.value as 'llm' | 'rule_based')}
              className="border border-gray-300 rounded px-2 py-1 bg-white"
            >
              <option value="rule_based">Deterministic Brief Parser</option>
              <option value="llm" disabled={!ollamaAvailable}>
                Ollama ({selectedModel}) {!ollamaAvailable ? '(Offline)' : ''}
              </option>
            </select>
          </div>
        </div>

        <form onSubmit={generateDraft} className="space-y-3">
          <textarea
            value={brief}
            onChange={e => setBrief(e.target.value)}
            rows={2}
            className="block w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:ring-blue-500 focus:border-blue-500 text-sm"
            placeholder="Describe your domain (e.g., A library with books, members and loans)"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2 text-xs">
              {[
                'A library with books, members, and loans',
                'A hospital with doctors, patients, and appointments',
                'An online course platform with instructors, courses, students, and enrollments',
              ].map((ex, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => setBrief(ex)}
                  className="px-2 py-1 rounded bg-gray-100 text-gray-700 hover:bg-gray-200"
                >
                  {ex}
                </button>
              ))}
            </div>
            <button
              type="submit"
              disabled={loading || !brief.trim()}
              className="inline-flex items-center px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 disabled:opacity-50"
            >
              <Wand2 className="h-4 w-4 mr-1.5" />
              {loading ? 'Generating...' : 'Generate Draft'}
            </button>
          </div>
        </form>
      </div>

      {draft && (
        <>
          {/* Validation Status Banner */}
          {validation && (
            <div
              className={`p-3 rounded-md border text-sm ${
                validation.is_valid
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-red-50 border-red-200 text-red-800'
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-medium">
                  {validation.is_valid ? (
                    <CheckCircle className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-red-600" />
                  )}
                  <span>
                    {validation.is_valid
                      ? `Schema Validated (${draft.tables.length} tables, ${draft.relationships.length} foreign keys)`
                      : `${validation.errors.length} validation issue(s) found`}
                  </span>
                </div>
                {engineUsed && <span className="text-xs opacity-75">Engine: {engineUsed}</span>}
              </div>
              {validation.errors.length > 0 && (
                <ul className="mt-2 list-disc list-inside text-xs space-y-0.5">
                  {validation.errors.map((err, i) => (
                    <li key={i}>{err}</li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {/* Editable Tables & Columns */}
          <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200 space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-medium text-gray-900">Editable Entities &amp; Columns</h3>
              <button
                type="button"
                onClick={addTable}
                className="inline-flex items-center px-3 py-1.5 bg-blue-50 text-blue-700 text-xs font-medium rounded hover:bg-blue-100"
              >
                <Plus className="h-3.5 w-3.5 mr-1" />
                Add Table
              </button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {draft.tables.map((tbl, tIdx) => (
                <div key={tIdx} className="border border-gray-200 rounded-md p-3 bg-gray-50 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <input
                      type="text"
                      value={tbl.name}
                      onChange={e => updateTableName(tIdx, e.target.value)}
                      className="font-mono text-sm font-semibold px-2 py-1 border border-gray-300 rounded bg-white flex-1"
                    />
                    <button
                      type="button"
                      onClick={() => addColumn(tIdx)}
                      className="text-xs text-blue-600 hover:text-blue-800 px-2 py-1"
                    >
                      + Col
                    </button>
                    <button
                      type="button"
                      onClick={() => removeTable(tIdx)}
                      className="text-red-600 hover:text-red-800 p-1"
                      title="Delete table"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="space-y-1.5">
                    {tbl.columns.map((col, cIdx) => (
                      <div key={cIdx} className="flex items-center gap-1.5 text-xs">
                        <input
                          type="text"
                          value={col.name}
                          onChange={e => updateColumn(tIdx, cIdx, { name: e.target.value })}
                          className="font-mono px-2 py-1 border border-gray-300 rounded bg-white w-32"
                        />
                        <select
                          value={PG_TYPES.includes(col.type) ? col.type : 'TEXT'}
                          onChange={e => updateColumn(tIdx, cIdx, { type: e.target.value })}
                          className="px-1.5 py-1 border border-gray-300 rounded bg-white flex-1"
                        >
                          {PG_TYPES.map(t => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                        <label className="inline-flex items-center gap-0.5 text-[11px]">
                          <input
                            type="checkbox"
                            checked={col.primary_key}
                            onChange={e => updateColumn(tIdx, cIdx, { primary_key: e.target.checked })}
                          />
                          PK
                        </label>
                        <label className="inline-flex items-center gap-0.5 text-[11px]">
                          <input
                            type="checkbox"
                            checked={col.nullable}
                            onChange={e => updateColumn(tIdx, cIdx, { nullable: e.target.checked })}
                          />
                          Null
                        </label>
                        <button
                          type="button"
                          onClick={() => removeColumn(tIdx, cIdx)}
                          className="text-red-500 hover:text-red-700"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Editable Foreign Key Links */}
          <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200 space-y-3">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-medium text-gray-900">Foreign Key Relationships</h3>
              <button
                type="button"
                onClick={addRelationship}
                disabled={draft.tables.length < 2}
                className="inline-flex items-center px-3 py-1.5 bg-blue-50 text-blue-700 text-xs font-medium rounded hover:bg-blue-100 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5 mr-1" />
                Add Link
              </button>
            </div>

            {draft.relationships.length === 0 ? (
              <p className="text-xs text-gray-500">No foreign keys defined.</p>
            ) : (
              <div className="space-y-2">
                {draft.relationships.map((rel, rIdx) => (
                  <div key={rIdx} className="flex flex-wrap items-center gap-2 text-xs bg-gray-50 p-2 rounded border border-gray-200">
                    <input
                      type="text"
                      value={rel.source_table}
                      onChange={e => updateRelationship(rIdx, { source_table: e.target.value })}
                      className="font-mono px-2 py-1 border border-gray-300 rounded bg-white w-28"
                      placeholder="src_table"
                    />
                    <span>.</span>
                    <input
                      type="text"
                      value={rel.source_column}
                      onChange={e => updateRelationship(rIdx, { source_column: e.target.value })}
                      className="font-mono px-2 py-1 border border-gray-300 rounded bg-white w-28"
                      placeholder="src_col"
                    />
                    <span className="font-semibold text-gray-500">-&gt;</span>
                    <input
                      type="text"
                      value={rel.target_table}
                      onChange={e => updateRelationship(rIdx, { target_table: e.target.value })}
                      className="font-mono px-2 py-1 border border-gray-300 rounded bg-white w-28"
                      placeholder="tgt_table"
                    />
                    <span>.</span>
                    <input
                      type="text"
                      value={rel.target_column}
                      onChange={e => updateRelationship(rIdx, { target_column: e.target.value })}
                      className="font-mono px-2 py-1 border border-gray-300 rounded bg-white w-24"
                      placeholder="tgt_col"
                    />
                    <select
                      value={rel.on_delete}
                      onChange={e => updateRelationship(rIdx, { on_delete: e.target.value })}
                      className="px-2 py-1 border border-gray-300 rounded bg-white"
                    >
                      <option value="CASCADE">ON DELETE CASCADE</option>
                      <option value="RESTRICT">ON DELETE RESTRICT</option>
                      <option value="SET NULL">ON DELETE SET NULL</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => removeRelationship(rIdx)}
                      className="text-red-600 hover:text-red-800 ml-auto"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Diagram Preview & PostgreSQL DDL Export */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200 space-y-3">
              <div className="flex justify-between items-center">
                <h3 className="text-base font-medium text-gray-900">ER Diagram Preview</h3>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => syncValidation(draft)}
                    className="px-2.5 py-1 text-xs rounded bg-gray-100 text-gray-700 hover:bg-gray-200 inline-flex items-center gap-1"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Refresh
                  </button>
                  <button
                    type="button"
                    onClick={downloadSvg}
                    className="px-2.5 py-1 text-xs rounded bg-blue-50 text-blue-700 hover:bg-blue-100 inline-flex items-center gap-1"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Export SVG
                  </button>
                </div>
              </div>
              <div id="design-diagram-container" className="overflow-auto flex justify-center p-2 border border-gray-100 rounded min-h-[220px]" />
            </div>

            <div className="bg-white rounded-lg shadow-sm p-4 border border-gray-200 space-y-3">
              <div className="flex justify-between items-center">
                <h3 className="text-base font-medium text-gray-900">PostgreSQL DDL Export</h3>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard.writeText(pgDdl);
                      setCopiedDdl(true);
                      setTimeout(() => setCopiedDdl(false), 2000);
                    }}
                    className="px-2.5 py-1 text-xs rounded bg-gray-100 text-gray-700 hover:bg-gray-200 inline-flex items-center gap-1"
                  >
                    <Clipboard className="h-3.5 w-3.5" />
                    {copiedDdl ? 'Copied' : 'Copy DDL'}
                  </button>
                  <button
                    type="button"
                    onClick={() => downloadFile(pgDdl, 'schema_postgres.sql', 'text/sql')}
                    className="px-2.5 py-1 text-xs rounded bg-emerald-50 text-emerald-700 hover:bg-emerald-100 inline-flex items-center gap-1"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download .sql
                  </button>
                </div>
              </div>
              <div className="rounded-md overflow-hidden max-h-[340px] overflow-y-auto">
                <SyntaxHighlighter
                  language="sql"
                  style={atomDark}
                  customStyle={{ padding: '0.75rem', fontSize: '0.75rem', margin: 0 }}
                >
                  {pgDdl}
                </SyntaxHighlighter>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
