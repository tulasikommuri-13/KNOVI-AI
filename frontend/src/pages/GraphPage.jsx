import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
  MarkerType,
  Handle,
  Position,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Plus,
  Search,
  GitMerge,
  Trash2,
  Edit3,
  Link2,
  FileText,
  X,
  Loader2,
  Route,
  RefreshCw,
  Layers,
  ClipboardCheck,
} from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import { CATEGORY_OPTIONS, RELATIONSHIP_OPTIONS } from '../utils/formatters';
import DocumentSourceModal from '../components/DocumentSourceModal';
import FlashcardsModal from '../components/FlashcardsModal';
import QuizModal from '../components/QuizModal';

function KnowledgeNode({ data, selected }) {
  const isUser = data.origin === 'user_created';
  const highlighted = data.highlighted;
  return (
    <div
      className={`px-3.5 py-2.5 rounded-xl min-w-[130px] max-w-[200px] border transition-all bg-[#131822] ${
        selected || highlighted
          ? 'border-[#D4B475] shadow-[0_0_24px_rgba(212,180,117,0.35)] scale-[1.03]'
          : 'border-white/15 hover:border-white/35'
      }`}
    >
      <Handle type="target" position={Position.Top} className="!bg-[#D4B475] !w-2 !h-2 !border-0" />
      <div className="flex items-center gap-2">
        <span
          className="w-2.5 h-2.5 rounded-full shrink-0"
          style={{ backgroundColor: data.color || '#D4B475' }}
        />
        <span className="text-xs font-semibold text-[#F5F2EB] truncate">{data.name}</span>
      </div>
      <div className="flex items-center justify-between gap-2 mt-1 text-[10px] text-[#A6ADB8]">
        <span className="truncate">{data.category}</span>
        <span className={isUser ? 'text-[#D4B475]' : 'text-[#58B6B2]'}>
          {isUser ? 'User' : `${data.document_count || 1}d`}
        </span>
      </div>
      <Handle type="source" position={Position.Bottom} className="!bg-[#58B6B2] !w-2 !h-2 !border-0" />
    </div>
  );
}

const nodeTypes = { knovi: KnowledgeNode };

function computeLayout(rawNodes, mode = 'radial', pathNodeSet = new Set()) {
  const count = rawNodes.length;
  return rawNodes.map((n, i) => {
    let x = 0;
    let y = 0;
    if (mode === 'grid') {
      const cols = Math.max(4, Math.ceil(Math.sqrt(count)));
      x = (i % cols) * 230;
      y = Math.floor(i / cols) * 120;
    } else if (mode === 'grouped') {
      const cats = Array.from(new Set(rawNodes.map((r) => r.category)));
      const ci = cats.indexOf(n.category);
      const angle = (ci / Math.max(1, cats.length)) * Math.PI * 2;
      const cx = Math.cos(angle) * 380;
      const cy = Math.sin(angle) * 290;
      const jitterAngle = (i * 2.39996) % (Math.PI * 2);
      const jr = 45 + (i % 5) * 40;
      x = cx + Math.cos(jitterAngle) * jr;
      y = cy + Math.sin(jitterAngle) * jr;
    } else {
      // Spiral / radial layout centered on most-connected node
      if (i === 0) {
        x = 0;
        y = 0;
      } else {
        const ring = Math.ceil(Math.sqrt(i));
        const r = 160 + ring * 135;
        const angle = i * 2.39996;
        x = Math.cos(angle) * r;
        y = Math.sin(angle) * r * 0.78;
      }
    }
    return {
      id: n.id,
      type: 'knovi',
      position: { x, y },
      data: { ...n, highlighted: pathNodeSet.has(n.id) },
    };
  });
}

export default function GraphPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [docs, setDocs] = useState([]);
  const [selectedDocIds, setSelectedDocIds] = useState(() => {
    const multiple = searchParams.get('docIds');
    const single = searchParams.get('docId');
    return multiple
      ? multiple.split(',').map((id) => id.trim()).filter(Boolean)
      : single ? [single] : [];
  });
  const [studyModal, setStudyModal] = useState(null);

  const [rawGraph, setRawGraph] = useState({ nodes: [], edges: [], stats: {} });
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [loading, setLoading] = useState(true);
  const [layout, setLayout] = useState('radial');
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [originFilter, setOriginFilter] = useState('');
  const [selectedDetails, setSelectedDetails] = useState(null);
  const [sourceModal, setSourceModal] = useState(null);
  const [notice, setNotice] = useState('');

  // Path explorer
  const [pathStart, setPathStart] = useState('');
  const [pathEnd, setPathEnd] = useState('');
  const [pathNodes, setPathNodes] = useState(new Set());
  const [pathEdges, setPathEdges] = useState(new Set());

  // Modals for manual editing
  const [nodeModal, setNodeModal] = useState(null); // { mode: 'create'|'edit', data }
  const [relModal, setRelModal] = useState(false);
  const [mergeModal, setMergeModal] = useState(false);
  const [formState, setFormState] = useState({});

  // Load the user's documents for the graph scope picker.
  useEffect(() => {
    let active = true;
    const loadDocuments = async () => {
      try {
        const res = await api.get('/documents');
        if (!active) return;
        const availableDocs = res.data.documents || [];
        setDocs(availableDocs);

        setSelectedDocIds((current) =>
          current.filter((id) => availableDocs.some((doc) => doc.id === id))
        );
      } catch (err) {
        if (active) {
          setNotice(extractErrorMessage(err, 'Could not load documents.'));
        }
      }
    };
    loadDocuments();
    return () => { active = false; };
  }, []);

  // Keep selected document IDs in the URL so Documents -> Graph navigation works.
  useEffect(() => {
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous);
      next.delete('docId');
      if (selectedDocIds.length) {
        next.set('docIds', selectedDocIds.join(','));
      } else {
        next.delete('docIds');
      }
      return next;
    }, { replace: true });
  }, [selectedDocIds, setSearchParams]);

  const toggleDocument = (id) => {
    setSelectedDocIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id]
    );
  };

  const allDocumentsSelected =
    docs.length > 0 && selectedDocIds.length === docs.length;

  const toggleAllDocuments = () => {
    setSelectedDocIds(allDocumentsSelected ? [] : docs.map((doc) => doc.id));
  };

  const loadGraph = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (categoryFilter) params.category = categoryFilter;
      if (originFilter) params.origin = originFilter;
      if (search.trim()) params.search = search.trim();
      if (selectedDocIds.length) params.document_ids = selectedDocIds.join(',');
      const res = await api.get('/graph', { params });
      setRawGraph(res.data);
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Failed to load knowledge graph.'));
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, originFilter, search, selectedDocIds]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  useEffect(() => {
    const flowNodes = computeLayout(rawGraph.nodes || [], layout, pathNodes);
    const flowEdges = (rawGraph.edges || []).map((e) => {
      const isHi = pathEdges.has(e.id);
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label,
        animated: isHi,
        style: {
          stroke: isHi ? '#D4B475' : e.origin === 'user_created' ? '#58B6B2' : 'rgba(245,242,235,0.28)',
          strokeWidth: isHi ? 2.6 : 1.3,
        },
        labelStyle: { fill: isHi ? '#D4B475' : '#A6ADB8', fontSize: 10 },
        labelBgStyle: { fill: '#0A0D12', fillOpacity: 0.85 },
        markerEnd: { type: MarkerType.ArrowClosed, color: isHi ? '#D4B475' : '#58B6B2' },
      };
    });
    setNodes(flowNodes);
    setEdges(flowEdges);
  }, [rawGraph, layout, pathNodes, pathEdges, setNodes, setEdges]);

  const selectNode = async (_, node) => {
    try {
      const res = await api.get(`/graph/nodes/${node.id}`);
      setSelectedDetails(res.data);
      // Highlight immediate neighbors
      const nSet = new Set([node.id, ...(res.data.connected_entities || []).map((c) => c.id)]);
      const eSet = new Set([
        ...(res.data.incoming_relationships || []).map((r) => r.id),
        ...(res.data.outgoing_relationships || []).map((r) => r.id),
      ]);
      setPathNodes(nSet);
      setPathEdges(eSet);
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Failed to inspect node.'));
    }
  };

  const runPathFinder = async () => {
    if (!pathStart || !pathEnd) return;
    try {
      const res = await api.get('/graph/path', {
        params: { source_id: pathStart, target_id: pathEnd },
      });
      if (res.data.found) {
        setPathNodes(new Set(res.data.node_ids));
        setPathEdges(new Set(res.data.edge_ids));
        setNotice(`Path found across ${res.data.node_ids.length} entities.`);
      } else {
        setPathNodes(new Set());
        setPathEdges(new Set());
        setNotice('No connecting path exists between those two entities.');
      }
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Path search failed.'));
    }
  };

  const saveNodeModal = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        name: formState.name,
        category: formState.category || 'Keyword',
        description: formState.description || '',
        tags: (formState.tags || '')
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      };
      if (nodeModal.mode === 'create') {
        await api.post('/graph/nodes', payload);
        setNotice(`Created entity "${payload.name}".`);
      } else {
        await api.put(`/graph/nodes/${nodeModal.data.id}`, payload);
        setNotice(`Updated entity "${payload.name}".`);
        const detail = await api.get(`/graph/nodes/${nodeModal.data.id}`);
        setSelectedDetails(detail.data);
      }
      setNodeModal(null);
      await loadGraph();
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Could not save entity.'));
    }
  };

  const deleteSelectedNode = async () => {
    const node = selectedDetails?.node;
    if (!node || !window.confirm(`Delete entity "${node.name}" and its relationships?`)) return;
    try {
      await api.delete(`/graph/nodes/${node.id}`);
      setSelectedDetails(null);
      setPathNodes(new Set());
      setPathEdges(new Set());
      setNotice(`Deleted entity "${node.name}".`);
      await loadGraph();
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Could not delete entity.'));
    }
  };

  const saveRelationship = async (e) => {
    e.preventDefault();
    try {
      await api.post('/graph/relationships', {
        source_entity_id: formState.source_entity_id,
        target_entity_id: formState.target_entity_id,
        relationship_type: formState.relationship_type || 'related_to',
        description: formState.description || '',
      });
      setRelModal(false);
      setNotice('Relationship created.');
      await loadGraph();
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Could not create relationship.'));
    }
  };

  const deleteRelationship = async (relId) => {
    if (!window.confirm('Delete this relationship?')) return;
    try {
      await api.delete(`/graph/relationships/${relId}`);
      if (selectedDetails?.node?.id) {
        const res = await api.get(`/graph/nodes/${selectedDetails.node.id}`);
        setSelectedDetails(res.data);
      }
      await loadGraph();
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Could not delete relationship.'));
    }
  };

  const submitMerge = async (e) => {
    e.preventDefault();
    try {
      await api.post('/graph/merge', {
        source_entity_id: formState.source_entity_id,
        target_entity_id: formState.target_entity_id,
        merged_name: formState.merged_name || undefined,
      });
      setMergeModal(false);
      setSelectedDetails(null);
      setNotice('Merged duplicate entities and repointed relationships.');
      await loadGraph();
    } catch (err) {
      setNotice(extractErrorMessage(err, 'Merge failed.'));
    }
  };

  const sortedEntities = useMemo(
    () => [...(rawGraph.nodes || [])].sort((a, b) => a.name.localeCompare(b.name)),
    [rawGraph.nodes]
  );

  return (
    <div className="space-y-4">
      {/* Toolbar Header */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-[#F5F2EB]">Knowledge Graph</h1>
          <p className="text-xs text-[#A6ADB8] mt-1">
            {rawGraph.stats?.total_nodes ?? 0} entities · {rawGraph.stats?.total_edges ?? 0} relationships ·{' '}
            {rawGraph.stats?.cross_document_entities ?? 0} cross-document concepts ·{' '}
            {rawGraph.stats?.user_created_nodes ?? 0} user-created
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => {
              setFormState({ name: '', category: 'Technology', description: '', tags: '' });
              setNodeModal({ mode: 'create' });
            }}
            className="knovi-btn-save inline-flex items-center gap-1.5 text-xs"
          >
            <Plus className="w-3.5 h-3.5" /> Add Entity
          </button>
          <button
            onClick={() => {
              setFormState({
                source_entity_id: sortedEntities[0]?.id || '',
                target_entity_id: sortedEntities[1]?.id || '',
                relationship_type: 'related_to',
                description: '',
              });
              setRelModal(true);
            }}
            className="knovi-btn-ghost inline-flex items-center gap-1.5 text-xs"
          >
            <Link2 className="w-3.5 h-3.5 text-[#58B6B2]" /> Add Relation
          </button>
          <button
            onClick={() => {
              setFormState({
                source_entity_id: sortedEntities[0]?.id || '',
                target_entity_id: sortedEntities[1]?.id || '',
                merged_name: '',
              });
              setMergeModal(true);
            }}
            className="knovi-btn-merge inline-flex items-center gap-1.5 text-xs"
          >
            <GitMerge className="w-3.5 h-3.5 text-[#D4B475]" /> Merge Duplicates
          </button>
          <button onClick={loadGraph} className="knovi-btn-ghost p-2" title="Refresh graph">
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Document scope and study actions */}
      <div className="knovi-card p-3.5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-[#F5F2EB]">Graph source documents</h2>
            <p className="text-xs text-[#A6ADB8] mt-1">
              {selectedDocIds.length
                ? `Showing concepts from ${selectedDocIds.length} selected document(s).`
                : 'No documents selected ? showing your complete knowledge graph.'}
            </p>
          </div>
          <button
            type="button"
            onClick={toggleAllDocuments}
            disabled={!docs.length}
            className="knovi-btn-ghost text-xs disabled:opacity-40"
          >
            {allDocumentsSelected ? 'Clear selection' : 'Select All'}
          </button>
        </div>

        {docs.length === 0 ? (
          <p className="text-xs text-[#A6ADB8]">No uploaded documents found.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 max-h-40 overflow-y-auto">
            {docs.map((doc) => (
              <label
                key={doc.id}
                className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-xs text-[#D8DCE3] hover:border-[#D4B475]/50 cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={selectedDocIds.includes(doc.id)}
                  onChange={() => toggleDocument(doc.id)}
                  className="accent-[#D4B475]"
                />
                <FileText className="w-3.5 h-3.5 text-[#58B6B2] shrink-0" />
                <span className="truncate" title={doc.original_filename}>
                  {doc.original_filename || 'Untitled document'}
                </span>
              </label>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 border-t border-white/10 pt-3">
          <button
            type="button"
            disabled={!selectedDocIds.length}
            onClick={() => setStudyModal({ type: 'flashcards', docIds: [...selectedDocIds] })}
            className="knovi-btn-save inline-flex items-center gap-1.5 text-xs disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <Layers className="w-3.5 h-3.5" />
            Generate Flashcards
          </button>
          <button
            type="button"
            disabled={!selectedDocIds.length}
            onClick={() => setStudyModal({ type: 'quiz', docIds: [...selectedDocIds] })}
            className="knovi-btn-ghost inline-flex items-center gap-1.5 text-xs disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <ClipboardCheck className="w-3.5 h-3.5" />
            Generate Quiz
          </button>
        </div>
      </div>

      {/* Filters & Path Finder */}
      <div className="knovi-card p-3.5 flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="w-3.5 h-3.5 text-[#A6ADB8] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search entities..."
            className="knovi-input w-full pl-9 py-1.5 text-xs"
          />
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="knovi-input py-1.5 text-xs"
        >
          <option value="">All categories</option>
          {CATEGORY_OPTIONS.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          value={originFilter}
          onChange={(e) => setOriginFilter(e.target.value)}
          className="knovi-input py-1.5 text-xs"
        >
          <option value="">All origins</option>
          <option value="ai_extracted">AI Extracted</option>
          <option value="user_created">User Created</option>
        </select>
        <select
          value={layout}
          onChange={(e) => setLayout(e.target.value)}
          className="knovi-input py-1.5 text-xs"
        >
          <option value="radial">Radial Layout</option>
          <option value="grouped">Grouped by Category</option>
          <option value="grid">Grid Layout</option>
        </select>
        <div className="flex items-center gap-1.5 border-l border-white/10 pl-2.5">
          <Route className="w-3.5 h-3.5 text-[#D4B475]" />
          <select
            value={pathStart}
            onChange={(e) => setPathStart(e.target.value)}
            className="knovi-input py-1.5 text-xs max-w-[130px]"
          >
            <option value="">From...</option>
            {sortedEntities.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </select>
          <select
            value={pathEnd}
            onChange={(e) => setPathEnd(e.target.value)}
            className="knovi-input py-1.5 text-xs max-w-[130px]"
          >
            <option value="">To...</option>
            {sortedEntities.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </select>
          <button onClick={runPathFinder} className="knovi-btn-ghost py-1.5 px-2.5 text-xs text-[#D4B475]">
            Trace
          </button>
        </div>
      </div>

      {notice && (
        <div className="px-4 py-2 rounded-lg bg-[#19202D] border border-[#D4B475]/30 text-xs text-[#F5F2EB] flex items-center justify-between">
          <span>{notice}</span>
          <button onClick={() => setNotice('')}><X className="w-3.5 h-3.5 text-[#A6ADB8]" /></button>
        </div>
      )}

      {/* Main Canvas + Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4 min-h-[600px]">
        <div className={`${selectedDetails ? 'lg:col-span-3' : 'lg:col-span-4'} knovi-card overflow-hidden relative h-[640px] bg-[#0A0D12]`}>
          {loading ? (
            <div className="h-full flex items-center justify-center text-[#A6ADB8] gap-2">
              <Loader2 className="w-5 h-5 animate-spin text-[#D4B475]" />
              Building interactive graph...
            </div>
          ) : nodes.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center p-8 space-y-2">
              <p className="text-sm text-[#F5F2EB]">Your knowledge graph is empty.</p>
              <p className="text-xs text-[#A6ADB8] max-w-md">
                Upload documents on the Documents page to auto-extract interconnected entities, or click “Add Entity” to start manually.
              </p>
            </div>
          ) : (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={selectNode}
              fitView
              style={{ background: '#0A0D12' }}
            >
              <Background color="rgba(245,242,235,0.06)" gap={28} />
              <Controls />
              <MiniMap
                nodeColor={(n) => n.data?.color || '#D4B475'}
                maskColor="rgba(10,13,18,0.8)"
                style={{ background: '#131822', border: '1px solid rgba(245,242,235,0.12)' }}
              />
            </ReactFlow>
          )}
        </div>

        {/* Node Inspector Sidebar */}
        {selectedDetails && (
          <div className="knovi-card p-5 h-[640px] overflow-y-auto space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <span
                    className="w-3 h-3 rounded-full"
                    style={{ backgroundColor: selectedDetails.node.color }}
                  />
                  <h3 className="font-semibold text-[#F5F2EB]">{selectedDetails.node.name}</h3>
                </div>
                <div className="flex items-center gap-2 mt-1.5 text-[11px]">
                  <span className="px-2 py-0.5 rounded bg-[#0E131B] text-[#A6ADB8] border border-white/10">
                    {selectedDetails.node.category}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded border ${
                      selectedDetails.node.origin === 'user_created'
                        ? 'text-[#D4B475] border-[#D4B475]/40 bg-[#D4B475]/10'
                        : 'text-[#58B6B2] border-[#58B6B2]/40 bg-[#58B6B2]/10'
                    }`}
                  >
                    {selectedDetails.node.origin === 'user_created' ? 'User Created' : 'AI Extracted'}
                  </span>
                </div>
              </div>
              <button
                onClick={() => {
                  setSelectedDetails(null);
                  setPathNodes(new Set());
                  setPathEdges(new Set());
                }}
                className="text-[#A6ADB8] hover:text-[#F5F2EB]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-[#A6ADB8] leading-relaxed">
              {selectedDetails.node.description || 'No description provided.'}
            </p>

            {/* Actions */}
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  setFormState({
                    name: selectedDetails.node.name,
                    category: selectedDetails.node.category,
                    description: selectedDetails.node.description || '',
                    tags: (selectedDetails.node.tags || []).join(', '),
                  });
                  setNodeModal({ mode: 'edit', data: selectedDetails.node });
                }}
                className="knovi-btn-ghost flex-1 py-1.5 text-xs inline-flex items-center justify-center gap-1.5"
              >
                <Edit3 className="w-3.5 h-3.5" /> Edit
              </button>
              <button
                onClick={deleteSelectedNode}
                className="knovi-btn-danger py-1.5 text-xs inline-flex items-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" /> Delete
              </button>
            </div>

            {/* Supporting Source Passages */}
            {(selectedDetails.node.supporting_passages || []).length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] uppercase tracking-wider text-[#A6ADB8]">
                  Supporting Sources
                </div>
                {selectedDetails.node.supporting_passages.map((p, idx) => (
                  <button
                    key={idx}
                    onClick={() =>
                      setSourceModal({
                        documentId: p.document_id,
                        targetPage: p.page_number,
                        targetChunkId: p.chunk_id,
                        highlightPassage: p.passage,
                      })
                    }
                    className="w-full text-left p-2.5 rounded-lg bg-[#0E131B] border border-white/10 hover:border-[#D4B475]/50 transition-colors space-y-1"
                  >
                    <div className="flex items-center justify-between text-[11px] text-[#58B6B2]">
                      <span className="flex items-center gap-1 truncate">
                        <FileText className="w-3 h-3 shrink-0" />
                        {p.document_name}
                      </span>
                      <span className="shrink-0">p.{p.page_number}</span>
                    </div>
                    <p className="text-[11px] text-[#F5F2EB]/80 line-clamp-3">{p.passage}</p>
                  </button>
                ))}
              </div>
            )}

            {/* Relationships */}
            <div className="space-y-2">
              <div className="text-[11px] uppercase tracking-wider text-[#A6ADB8]">
                Outgoing ({selectedDetails.outgoing_relationships?.length || 0})
              </div>
              {(selectedDetails.outgoing_relationships || []).map((r) => (
                <div key={r.id} className="knovi-subpanel p-2.5 text-xs flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[#D4B475]">{r.relationship_type.replace(/_/g, ' ')}</span>{' '}
                    <span className="text-[#F5F2EB] font-medium">{r.target_entity_name}</span>
                    {r.source_document_name && (
                      <div className="text-[10px] text-[#A6ADB8] mt-0.5">{r.source_document_name}</div>
                    )}
                  </div>
                  <button onClick={() => deleteRelationship(r.id)} className="text-[#A6ADB8] hover:text-[#D9534F]">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <div className="space-y-2">
              <div className="text-[11px] uppercase tracking-wider text-[#A6ADB8]">
                Incoming ({selectedDetails.incoming_relationships?.length || 0})
              </div>
              {(selectedDetails.incoming_relationships || []).map((r) => (
                <div key={r.id} className="knovi-subpanel p-2.5 text-xs flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[#F5F2EB] font-medium">{r.source_entity_name}</span>{' '}
                    <span className="text-[#58B6B2]">{r.relationship_type.replace(/_/g, ' ')}</span>
                  </div>
                  <button onClick={() => deleteRelationship(r.id)} className="text-[#A6ADB8] hover:text-[#D9534F]">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Add/Edit Entity Modal */}
      {nodeModal && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <form onSubmit={saveNodeModal} className="knovi-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-[#F5F2EB]">
                {nodeModal.mode === 'create' ? 'Add Entity' : 'Edit Entity'}
              </h3>
              <button type="button" onClick={() => setNodeModal(null)}><X className="w-4 h-4 text-[#A6ADB8]" /></button>
            </div>
            <input
              required
              value={formState.name || ''}
              onChange={(e) => setFormState({ ...formState, name: e.target.value })}
              placeholder="Entity name"
              className="knovi-input w-full"
            />
            <select
              value={formState.category || 'Keyword'}
              onChange={(e) => setFormState({ ...formState, category: e.target.value })}
              className="knovi-input w-full"
            >
              {CATEGORY_OPTIONS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <textarea
              rows={3}
              value={formState.description || ''}
              onChange={(e) => setFormState({ ...formState, description: e.target.value })}
              placeholder="Description..."
              className="knovi-input w-full"
            />
            <input
              value={formState.tags || ''}
              onChange={(e) => setFormState({ ...formState, tags: e.target.value })}
              placeholder="Tags (comma separated)"
              className="knovi-input w-full"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setNodeModal(null)} className="knovi-btn-ghost">Cancel</button>
              <button type="submit" className="knovi-btn-save">Save Entity</button>
            </div>
          </form>
        </div>
      )}

      {/* Add Relationship Modal */}
      {relModal && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <form onSubmit={saveRelationship} className="knovi-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-[#F5F2EB]">Create Relationship</h3>
              <button type="button" onClick={() => setRelModal(false)}><X className="w-4 h-4 text-[#A6ADB8]" /></button>
            </div>
            <select
              required
              value={formState.source_entity_id || ''}
              onChange={(e) => setFormState({ ...formState, source_entity_id: e.target.value })}
              className="knovi-input w-full"
            >
              {sortedEntities.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select>
            <select
              value={formState.relationship_type || 'related_to'}
              onChange={(e) => setFormState({ ...formState, relationship_type: e.target.value })}
              className="knovi-input w-full"
            >
              {RELATIONSHIP_OPTIONS.map((r) => (
                <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>
              ))}
            </select>
            <select
              required
              value={formState.target_entity_id || ''}
              onChange={(e) => setFormState({ ...formState, target_entity_id: e.target.value })}
              className="knovi-input w-full"
            >
              {sortedEntities.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select>
            <input
              value={formState.description || ''}
              onChange={(e) => setFormState({ ...formState, description: e.target.value })}
              placeholder="Optional description"
              className="knovi-input w-full"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setRelModal(false)} className="knovi-btn-ghost">Cancel</button>
              <button type="submit" className="knovi-btn-save">Save Relationship</button>
            </div>
          </form>
        </div>
      )}

      {/* Merge Modal */}
      {mergeModal && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <form onSubmit={submitMerge} className="knovi-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-[#F5F2EB]">Merge Duplicate Entities</h3>
              <button type="button" onClick={() => setMergeModal(false)}><X className="w-4 h-4 text-[#A6ADB8]" /></button>
            </div>
            <div className="text-xs text-[#A6ADB8]">
              The duplicate entity will be merged into the target entity, combining all documents, passages, and relationships.
            </div>
            <label className="block text-xs text-[#A6ADB8]">Duplicate (will be removed)</label>
            <select
              required
              value={formState.source_entity_id || ''}
              onChange={(e) => setFormState({ ...formState, source_entity_id: e.target.value })}
              className="knovi-input w-full"
            >
              {sortedEntities.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select>
            <label className="block text-xs text-[#A6ADB8]">Target (will be kept)</label>
            <select
              required
              value={formState.target_entity_id || ''}
              onChange={(e) => setFormState({ ...formState, target_entity_id: e.target.value })}
              className="knovi-input w-full"
            >
              {sortedEntities.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select>
            <input
              value={formState.merged_name || ''}
              onChange={(e) => setFormState({ ...formState, merged_name: e.target.value })}
              placeholder="Optional merged display name"
              className="knovi-input w-full"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setMergeModal(false)} className="knovi-btn-ghost">Cancel</button>
              <button type="submit" className="knovi-btn-merge">Confirm Merge</button>
            </div>
          </form>
        </div>
      )}

      {studyModal?.type === 'flashcards' && (
        <FlashcardsModal
          documentIds={studyModal.docIds}
          onClose={() => setStudyModal(null)}
        />
      )}

      {studyModal?.type === 'quiz' && (
        <QuizModal
          documentIds={studyModal.docIds}
          onClose={() => setStudyModal(null)}
        />
      )}

      {sourceModal && (
        <DocumentSourceModal {...sourceModal} onClose={() => setSourceModal(null)} />
      )}
    </div>
  );
}
