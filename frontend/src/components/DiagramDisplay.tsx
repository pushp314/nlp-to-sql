import React, { useEffect, useState } from 'react';
import { useAppContext } from '../context/AppContext';
import { apiClient } from '../api/client';
import mermaid from 'mermaid';
import { Clipboard, CheckCircle, DownloadIcon } from 'lucide-react';

mermaid.initialize({
  startOnLoad: false,
  theme: 'default',
  securityLevel: 'loose',
  er: {
    diagramPadding: 20,
  },
});

export const DiagramDisplay: React.FC = () => {
  const { activeConnection, erDiagram, setErDiagram, isLoading, setIsLoading } = useAppContext();
  const [copied, setCopied] = useState(false);
  const [diagramRendered, setDiagramRendered] = useState(false);

  useEffect(() => {
    if (activeConnection && !erDiagram) {
      fetchErDiagram();
    }
  }, [activeConnection, erDiagram]);

  useEffect(() => {
    let cancelled = false;
    const renderDiagram = async () => {
      if (!erDiagram) return;
      const mermaidCode = erDiagram.replace(/```mermaid|```/g, '').trim();
      try {
        const { svg } = await mermaid.render(`mermaid-diagram-${Date.now()}`, mermaidCode);
        if (!cancelled) {
          const diagramContainer = document.getElementById('diagram-container');
          if (diagramContainer) {
            diagramContainer.innerHTML = svg;
            setDiagramRendered(true);
          }
        }
      } catch (error) {
        console.error('Error rendering diagram:', error);
      }
    };
    renderDiagram();
    return () => {
      cancelled = true;
    };
  }, [erDiagram]);

  const fetchErDiagram = async () => {
    if (!activeConnection) return;

    setIsLoading(true);
    try {
      const response = await apiClient.get(`/connections/${activeConnection.id}/er_diagram/`);
      setErDiagram(response.data.diagram);
    } catch (error) {
      console.error('Error fetching ER diagram:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const copyToClipboard = () => {
    navigator.clipboard.writeText(erDiagram);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const downloadSvg = () => {
    const svgEl = document.querySelector('#diagram-container svg');
    if (!svgEl) return;

    const svgData = new XMLSerializer().serializeToString(svgEl);
    const svgBlob = new Blob([svgData], { type: 'image/svg+xml' });
    const url = URL.createObjectURL(svgBlob);

    const link = document.createElement('a');
    link.href = url;
    link.download = `${activeConnection?.name || 'database'}_diagram.svg`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  if (isLoading) {
    return (
      <div className="flex justify-center items-center p-12">
        <div className="animate-spin rounded-full h-10 w-10 border-t-2 border-b-2 border-blue-500"></div>
      </div>
    );
  }

  if (!erDiagram) {
    return (
      <div className="text-center py-8">
        <p className="text-gray-500">No ER diagram available. Click the button below to generate it.</p>
        <button
          onClick={fetchErDiagram}
          className="mt-4 px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors"
        >
          Generate ER Diagram
        </button>
      </div>
    );
  }

  return (
    <div>
      <div className="flex justify-end space-x-2 mb-4">
        <button
          onClick={copyToClipboard}
          className="px-3 py-1 flex items-center space-x-1 rounded-md bg-gray-100 text-gray-600 hover:bg-gray-200 text-sm"
          title="Copy Mermaid Code"
        >
          {copied ? (
            <CheckCircle className="h-4 w-4 text-green-500" />
          ) : (
            <Clipboard className="h-4 w-4" />
          )}
          <span>Copy Code</span>
        </button>

        {diagramRendered && (
          <button
            onClick={downloadSvg}
            className="px-3 py-1 flex items-center space-x-1 rounded-md bg-blue-100 text-blue-600 hover:bg-blue-200 text-sm"
            title="Download SVG"
          >
            <DownloadIcon className="h-4 w-4" />
            <span>Download SVG</span>
          </button>
        )}
      </div>

      <div className="bg-white p-4 rounded-md shadow-sm border border-gray-200 overflow-auto">
        <div id="diagram-container" className="flex justify-center"></div>
      </div>

      <div className="mt-6">
        <h3 className="text-sm font-medium text-gray-900">Mermaid Code</h3>
        <pre className="mt-2 p-4 bg-gray-50 rounded-md text-sm text-gray-700 overflow-auto">
          {erDiagram}
        </pre>
      </div>
    </div>
  );
};
