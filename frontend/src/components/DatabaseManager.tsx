import React, { useState } from 'react';
import { Table2, Plus, Trash2, Edit, Database, PlayCircle } from 'lucide-react';
import { useAppContext } from '../context/AppContext';
import axios from 'axios';

export const DatabaseManager: React.FC = () => {
  const { activeConnection, setQueryResult, setIsLoading } = useAppContext();
  const [selectedTable, setSelectedTable] = useState('');
  const [tables, setTables] = useState<string[]>([]);
  const [columns, setColumns] = useState<any[]>([]);
  const [operation, setOperation] = useState<'select'|'insert'|'update'|'delete'>('select');
  const [formData, setFormData] = useState<Record<string, any>>({});
  const [whereConditions, setWhereConditions] = useState<{column: string, operator: string, value: string}[]>([]);
  
  // Fetch tables when connection changes
  React.useEffect(() => {
    if (activeConnection) {
      fetchTables();
    }
  }, [activeConnection]);

  // Fetch tables from the database
  const fetchTables = async () => {
    try {
      const response = await axios.get(`http://localhost:8000/api/connections/${activeConnection?.id}/schema/`);
      const tableNames = Object.keys(response.data.tables);
      setTables(tableNames);
    } catch (error) {
      console.error('Error fetching tables:', error);
    }
  };

  // Fetch columns when table is selected
  const fetchColumns = async (tableName: string) => {
    try {
      const response = await axios.get(`http://localhost:8000/api/connections/${activeConnection?.id}/schema/`);
      const tableColumns = response.data.tables[tableName].columns;
      setColumns(tableColumns);
      setSelectedTable(tableName);
      // Reset form data
      setFormData({});
      setWhereConditions([]);
    } catch (error) {
      console.error('Error fetching columns:', error);
    }
  };

  // Generate SQL based on form inputs
  const generateSQL = () => {
    switch (operation) {
      case 'select':
        return generateSelectSQL();
      case 'insert':
        return generateInsertSQL();
      case 'update':
        return generateUpdateSQL();
      case 'delete':
        return generateDeleteSQL();
      default:
        return '';
    }
  };

  const generateSelectSQL = () => {
    const selectedColumns = Object.keys(formData).filter(key => formData[key]).join(', ') || '*';
    let sql = `SELECT ${selectedColumns} FROM ${selectedTable}`;
    
    if (whereConditions.length > 0) {
      const conditions = whereConditions
        .filter(c => c.column && c.operator && c.value)
        .map(c => `${c.column} ${c.operator} '${c.value}'`)
        .join(' AND ');
      if (conditions) {
        sql += ` WHERE ${conditions}`;
      }
    }
    
    return sql;
  };

  const generateInsertSQL = () => {
    const filledColumns = Object.entries(formData)
      .filter(([_, value]) => value !== '')
      .map(([key, _]) => key);
    
    const values = filledColumns
      .map(col => `'${formData[col]}'`)
      .join(', ');
    
    return `INSERT INTO ${selectedTable} (${filledColumns.join(', ')}) VALUES (${values})`;
  };

  const generateUpdateSQL = () => {
    const updates = Object.entries(formData)
      .filter(([_, value]) => value !== '')
      .map(([key, value]) => `${key} = '${value}'`)
      .join(', ');
    
    let sql = `UPDATE ${selectedTable} SET ${updates}`;
    
    if (whereConditions.length > 0) {
      const conditions = whereConditions
        .filter(c => c.column && c.operator && c.value)
        .map(c => `${c.column} ${c.operator} '${c.value}'`)
        .join(' AND ');
      if (conditions) {
        sql += ` WHERE ${conditions}`;
      }
    }
    
    return sql;
  };

  const generateDeleteSQL = () => {
    let sql = `DELETE FROM ${selectedTable}`;
    
    if (whereConditions.length > 0) {
      const conditions = whereConditions
        .filter(c => c.column && c.operator && c.value)
        .map(c => `${c.column} ${c.operator} '${c.value}'`)
        .join(' AND ');
      if (conditions) {
        sql += ` WHERE ${conditions}`;
      }
    }
    
    return sql;
  };

  const executeQuery = async () => {
    if (!activeConnection) return;
    
    setIsLoading(true);
    const sql = generateSQL();
    
    try {
      const response = await axios.post('http://localhost:8000/api/queries/execute/', {
        sql_query: sql,
        connection_id: activeConnection.id
      });
      
      setQueryResult(response.data);
    } catch (error) {
      console.error('Error executing query:', error);
      setQueryResult({
        error: 'Failed to execute query. Please check your inputs.'
      });
    } finally {
      setIsLoading(false);
    }
  };

  const addWhereCondition = () => {
    setWhereConditions([...whereConditions, { column: '', operator: '=', value: '' }]);
  };

  const removeWhereCondition = (index: number) => {
    setWhereConditions(whereConditions.filter((_, i) => i !== index));
  };

  const updateWhereCondition = (index: number, field: string, value: string) => {
    const newConditions = [...whereConditions];
    newConditions[index] = { ...newConditions[index], [field]: value };
    setWhereConditions(newConditions);
  };

  if (!activeConnection) {
    return (
      <div className="text-center py-8">
        <Database className="mx-auto h-12 w-12 text-gray-400" />
        <h3 className="mt-2 text-sm font-medium text-gray-900">No Connection</h3>
        <p className="mt-1 text-sm text-gray-500">
          Please connect to a database first.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Table Selection */}
      <div className="bg-white p-4 rounded-lg shadow-sm border border-gray-200">
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Select Table
        </label>
        <select
          className="block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500"
          value={selectedTable}
          onChange={(e) => fetchColumns(e.target.value)}
        >
          <option value="">Choose a table</option>
          {tables.map(table => (
            <option key={table} value={table}>{table}</option>
          ))}
        </select>
      </div>

      {selectedTable && (
        <>
          {/* Operation Selection */}
          <div className="bg-white p-4 rounded-lg shadow-sm border border-gray-200">
            <div className="flex space-x-4">
              {['select', 'insert', 'update', 'delete'].map(op => (
                <button
                  key={op}
                  onClick={() => setOperation(op as any)}
                  className={`px-4 py-2 rounded-md text-sm font-medium ${
                    operation === op
                      ? 'bg-blue-100 text-blue-700'
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                >
                  {op.charAt(0).toUpperCase() + op.slice(1)}
                </button>
              ))}
            </div>
          </div>

          {/* Column Selection/Input Form */}
          <div className="bg-white p-4 rounded-lg shadow-sm border border-gray-200">
            <h3 className="text-lg font-medium text-gray-900 mb-4">
              {operation.charAt(0).toUpperCase() + operation.slice(1)} Data
            </h3>

            <div className="space-y-4">
              {columns.map(column => (
                <div key={column.Field} className="flex items-center space-x-4">
                  {operation === 'select' ? (
                    <label className="flex items-center space-x-2">
                      <input
                        type="checkbox"
                        checked={formData[column.Field] || false}
                        onChange={(e) => setFormData({
                          ...formData,
                          [column.Field]: e.target.checked
                        })}
                        className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                      />
                      <span className="text-sm text-gray-700">{column.Field}</span>
                    </label>
                  ) : (
                    <div className="flex-1">
                      <label className="block text-sm font-medium text-gray-700 mb-1">
                        {column.Field}
                      </label>
                      <input
                        type="text"
                        value={formData[column.Field] || ''}
                        onChange={(e) => setFormData({
                          ...formData,
                          [column.Field]: e.target.value
                        })}
                        className="block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500"
                        placeholder={`Enter ${column.Field}`}
                      />
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Where Conditions */}
          {operation !== 'insert' && (
            <div className="bg-white p-4 rounded-lg shadow-sm border border-gray-200">
              <div className="flex justify-between items-center mb-4">
                <h3 className="text-lg font-medium text-gray-900">Where Conditions</h3>
                <button
                  onClick={addWhereCondition}
                  className="flex items-center space-x-1 text-blue-600 hover:text-blue-700"
                >
                  <Plus className="h-4 w-4" />
                  <span>Add Condition</span>
                </button>
              </div>

              <div className="space-y-4">
                {whereConditions.map((condition, index) => (
                  <div key={index} className="flex items-center space-x-4">
                    <select
                      value={condition.column}
                      onChange={(e) => updateWhereCondition(index, 'column', e.target.value)}
                      className="rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500"
                    >
                      <option value="">Select Column</option>
                      {columns.map(col => (
                        <option key={col.Field} value={col.Field}>{col.Field}</option>
                      ))}
                    </select>

                    <select
                      value={condition.operator}
                      onChange={(e) => updateWhereCondition(index, 'operator', e.target.value)}
                      className="rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500"
                    >
                      <option value="=">=</option>
                      <option value="!=">!=</option>
                      <option value=">">&gt;</option>
                      <option value=">=">&gt;=</option>
                      <option value="<">&lt;</option>
                      <option value="<=">&lt;=</option>
                      <option value="LIKE">LIKE</option>
                    </select>

                    <input
                      type="text"
                      value={condition.value}
                      onChange={(e) => updateWhereCondition(index, 'value', e.target.value)}
                      className="flex-1 rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500"
                      placeholder="Value"
                    />

                    <button
                      onClick={() => removeWhereCondition(index)}
                      className="text-red-600 hover:text-red-700"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Execute Button */}
          <div className="flex justify-end">
            <button
              onClick={executeQuery}
              className="flex items-center space-x-2 px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
            >
              <PlayCircle className="h-5 w-5" />
              <span>Execute Query</span>
            </button>
          </div>
        </>
      )}
    </div>
  );
};