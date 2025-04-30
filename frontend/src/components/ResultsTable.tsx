import React from 'react';
import { Database, XCircle } from 'lucide-react';
import { useAppContext } from '../context/AppContext';

export const ResultsTable: React.FC = () => {
  const { queryResult } = useAppContext();
  
  if (!queryResult) {
    return (
      <div className="text-center py-12">
        <Database className="mx-auto h-12 w-12 text-gray-400" />
        <h3 className="mt-2 text-sm font-medium text-gray-900">No results</h3>
        <p className="mt-1 text-sm text-gray-500">
          Execute a query to see results here.
        </p>
      </div>
    );
  }
  
  if (queryResult.error) {
    return (
      <div className="bg-red-50 p-4 rounded-md">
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
  
  // For non-SELECT queries that don't return results
  if (queryResult.message) {
    return (
      <div className="bg-green-50 p-4 rounded-md">
        <p className="text-sm text-green-700">{queryResult.message}</p>
      </div>
    );
  }
  
  // No results found
  if (!queryResult.results || queryResult.results.length === 0) {
    return (
      <div className="bg-gray-50 p-4 rounded-md">
        <p className="text-sm text-gray-700">No results found for this query.</p>
      </div>
    );
  }
  
  return (
    <div>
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
                  <td
                    key={colIdx}
                    className="px-6 py-4 whitespace-nowrap text-sm text-gray-500"
                  >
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
      
      <div className="mt-2 text-sm text-gray-500">
        {queryResult.row_count} {queryResult.row_count === 1 ? 'row' : 'rows'} returned
      </div>
    </div>
  );
};