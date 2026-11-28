import React, { useMemo, useState } from 'react';
import { Database, XCircle, BarChart3, Table as TableIcon, Download } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

export const ResultsTable: React.FC = () => {
  const { queryResult } = useAppContext();
  const [viewMode, setViewMode] = useState<'table' | 'chart'>('table');

  const chartSpec = useMemo(() => {
    if (!queryResult?.results || !queryResult.columns || queryResult.results.length === 0) {
      return null;
    }
    const cols = queryResult.columns;
    const rows = queryResult.results;
    const numericCols = cols.filter(c => rows.some(r => typeof r[c] === 'number'));
    const labelCols = cols.filter(c => !numericCols.includes(c));
    if (numericCols.length === 0) return null;

    const valueCol = numericCols[0];
    const labelCol = labelCols[0] || cols[0];
    const data = rows.slice(0, 15).map((r, idx) => ({
      label: r[labelCol] != null ? String(r[labelCol]) : `Row ${idx + 1}`,
      value: Number(r[valueCol]) || 0,
    }));
    const maxVal = Math.max(...data.map(d => d.value), 1);
    return { labelCol, valueCol, data, maxVal };
  }, [queryResult]);

  const exportCsv = () => {
    if (!queryResult?.results || !queryResult.columns) return;
    const cols = queryResult.columns;
    const header = cols.join(',');
    const lines = queryResult.results.map(row =>
      cols
        .map(c => {
          const val = row[c] === null || row[c] === undefined ? '' : String(row[c]);
          return `"${val.replace(/"/g, '""')}"`;
        })
        .join(',')
    );
    const blob = new Blob([[header, ...lines].join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'query_results.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  if (!queryResult) {
    return (
      <div className="text-center py-12">
        <Database className="mx-auto h-12 w-12 text-gray-400" />
        <h3 className="mt-2 text-sm font-medium text-gray-900">No results</h3>
        <p className="mt-1 text-sm text-gray-500">Execute a query to see results here.</p>
      </div>
    );
  }

  if (queryResult.error) {
    return (
      <div className="bg-red-50 p-4 rounded-md border border-red-200">
        <div className="flex">
          <div className="flex-shrink-0">
            <XCircle className="h-5 w-5 text-red-400" />
          </div>
          <div className="ml-3">
            <h3 className="text-sm font-medium text-red-800">Error</h3>
            <div className="mt-2 text-sm text-red-700">
              <p>{queryResult.error}</p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (queryResult.message) {
    return (
      <div className="bg-green-50 p-4 rounded-md border border-green-200">
        <p className="text-sm text-green-700">{queryResult.message}</p>
      </div>
    );
  }

  if (!queryResult.results || queryResult.results.length === 0) {
    return (
      <div className="bg-gray-50 p-4 rounded-md">
        <p className="text-sm text-gray-700">No results found for this query.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="flex flex-wrap justify-between items-center gap-2">
        <div className="text-sm text-gray-500">
          {queryResult.row_count} {queryResult.row_count === 1 ? 'row' : 'rows'} returned
        </div>

        <div className="flex items-center gap-2">
          {chartSpec && (
            <div className="inline-flex rounded-md shadow-sm border border-gray-200 overflow-hidden">
              <button
                type="button"
                onClick={() => setViewMode('table')}
                className={`px-3 py-1.5 text-xs font-medium inline-flex items-center gap-1 ${
                  viewMode === 'table' ? 'bg-blue-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                <TableIcon className="h-3.5 w-3.5" />
                Table
              </button>
              <button
                type="button"
                onClick={() => setViewMode('chart')}
                className={`px-3 py-1.5 text-xs font-medium inline-flex items-center gap-1 ${
                  viewMode === 'chart' ? 'bg-blue-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'
                }`}
              >
                <BarChart3 className="h-3.5 w-3.5" />
                Chart
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={exportCsv}
            className="px-3 py-1.5 text-xs font-medium rounded-md border border-gray-200 bg-white text-gray-700 hover:bg-gray-50 inline-flex items-center gap-1"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
        </div>
      </div>

      {viewMode === 'chart' && chartSpec ? (
        <div className="p-4 border border-gray-200 rounded-md bg-gray-50">
          <div className="text-xs font-semibold text-gray-600 uppercase mb-3">
            {chartSpec.valueCol} by {chartSpec.labelCol}
          </div>
          <div className="space-y-2.5">
            {chartSpec.data.map((item, idx) => {
              const pct = Math.max(2, Math.round((item.value / chartSpec.maxVal) * 100));
              return (
                <div key={idx} className="grid grid-cols-12 items-center gap-3 text-xs">
                  <div className="col-span-4 truncate font-medium text-gray-700" title={item.label}>
                    {item.label}
                  </div>
                  <div className="col-span-6 bg-gray-200 rounded-full h-4 overflow-hidden">
                    <div
                      className="bg-blue-600 h-4 rounded-full transition-all"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <div className="col-span-2 text-right font-mono text-gray-800">
                    {item.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="shadow-sm border border-gray-200 rounded-md overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                {queryResult.columns?.map((column, idx) => (
                  <th
                    key={idx}
                    scope="col"
                    className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider"
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {queryResult.results.map((row, rowIdx) => (
                <tr key={rowIdx} className={rowIdx % 2 === 0 ? 'bg-white' : 'bg-gray-50'}>
                  {queryResult.columns?.map((column, colIdx) => (
                    <td key={colIdx} className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                      {row[column] === null ? (
                        <span className="text-gray-400 italic">NULL</span>
                      ) : (
                        String(row[column])
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
