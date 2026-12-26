import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  UploadCloud,
  FileText,
  RefreshCw,
  Trash2,
  Eye,
  Network,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Search,
  Layers,
  ClipboardCheck,
  X,
} from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import {
  FILE_BADGE_COLORS,
  formatBytes,
  formatDate,
  getStatusBadgeClass,
} from '../utils/formatters';
import DocumentSourceModal from '../components/DocumentSourceModal';
import FlashcardsModal from '../components/FlashcardsModal';
import QuizModal from '../components/QuizModal';

const ALLOWED_EXTS = ['pdf', 'docx', 'pptx', 'txt', 'md'];
const MAX_BYTES = 10 * 1024 * 1024;
const ACTIVE_STATUSES = new Set([
  'Uploaded',
  'Queued',
  'Extracting',
  'Chunking',
  'Embedding',
  'Entity extraction',
  'Relationship extraction',
  'Graph generation',
]);

export default function DocumentsPage() {
  const navigate = useNavigate();
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [search, setSearch] = useState('');
  const [fileTypeFilter, setFileTypeFilter] = useState('');
  const [viewingDocId, setViewingDocId] = useState(null);
  const [selectedIds, setSelectedIds] = useState([]);
  const [studyModal, setStudyModal] = useState(null); // { type: 'flashcards'|'quiz', docIds: [] }
  const inputRef = useRef(null);

  const loadDocs = useCallback(async () => {
    try {
      const params = {};
      if (fileTypeFilter) params.file_type = fileTypeFilter;
      if (search.trim()) params.search = search.trim();
      const res = await api.get('/documents', { params });
      setDocs(res.data.documents || []);
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err, 'Could not load documents.') });
    } finally {
      setLoading(false);
    }
  }, [fileTypeFilter, search]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  // Prune selection if docs are deleted/filtered out
  useEffect(() => {
    const validSet = new Set(docs.map((d) => d.id));
    setSelectedIds((prev) => prev.filter((id) => validSet.has(id)));
  }, [docs]);

  // Poll actively processing documents
  useEffect(() => {
    const hasActive = docs.some((d) => ACTIVE_STATUSES.has(d.status));
    if (!hasActive) return;
    const timer = setInterval(loadDocs, 2000);
    return () => clearInterval(timer);
  }, [docs, loadDocs]);

  const toggleSelect = (id) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const allSelected = docs.length > 0 && selectedIds.length === docs.length;
  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(docs.map((d) => d.id));
    }
  };

  const openGraphForDocs = (ids) => {
    if (!ids.length) return;
    navigate(`/graph?docIds=${encodeURIComponent(ids.join(','))}`);
  };

  const handleFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;

    const valid = [];
    const rejected = [];
    for (const f of files) {
      const ext = f.name.split('.').pop()?.toLowerCase() || '';
      if (!ALLOWED_EXTS.includes(ext)) {
        rejected.push(`${f.name}: unsupported type (.${ext})`);
      } else if (f.size > MAX_BYTES) {
        rejected.push(`${f.name}: exceeds 10 MB limit`);
      } else if (f.size === 0) {
        rejected.push(`${f.name}: file is empty`);
      } else {
        valid.push(f);
      }
    }

    if (!valid.length) {
      setFeedback({ type: 'error', text: rejected.join(' | ') || 'No valid files selected.' });
      return;
    }

    const formData = new FormData();
    valid.forEach((f) => formData.append('files', f));
    setUploading(true);
    setUploadProgress(0);
    setFeedback(null);

    try {
      const res = await api.post('/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (evt) => {
          if (evt.total) setUploadProgress(Math.round((evt.loaded / evt.total) * 100));
        },
      });
      const count = res.data.uploaded?.length || 0;
      const apiErrs = (res.data.errors || []).map((e) => `${e.filename}: ${e.error}`);
      const allErrs = [...rejected, ...apiErrs];
      setFeedback({
        type: allErrs.length ? 'warning' : 'success',
        text: `Uploaded ${count} file(s) and queued for processing.${
          allErrs.length ? ` Skipped: ${allErrs.join('; ')}` : ''
        }`,
      });
      await loadDocs();
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err, 'Upload failed.') });
    } finally {
      setUploading(false);
      setUploadProgress(0);
      if (inputRef.current) inputRef.current.value = '';
    }
  };

  const handleReprocess = async (doc) => {
    try {
      await api.post(`/documents/${doc.id}/reprocess`);
      setFeedback({ type: 'success', text: `Queued "${doc.original_filename}" for reprocessing.` });
      await loadDocs();
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err, 'Reprocess failed.') });
    }
  };

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.original_filename}" and all associated chunks and links?`)) {
      return;
    }
    try {
      await api.delete(`/documents/${doc.id}`);
      setFeedback({ type: 'success', text: `Deleted "${doc.original_filename}".` });
      await loadDocs();
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err, 'Delete failed.') });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-[#F5F2EB]">
            Documents & Ingestion
          </h1>
          <p className="text-sm text-[#A6ADB8] mt-1">
            Click any document to explore its knowledge graph, or select multiple documents to study together.
          </p>
        </div>
        <button
          onClick={loadDocs}
          className="knovi-btn-ghost inline-flex items-center gap-2 self-start"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          handleFiles(e.dataTransfer.files);
        }}
        className={`knovi-card p-8 border-2 border-dashed text-center transition-all ${
          dragOver
            ? 'border-[#58B6B2] bg-[#58B6B2]/10'
            : 'border-white/15 hover:border-[#D4B475]/50'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.pptx,.txt,.md"
          onChange={(e) => handleFiles(e.target.files)}
          className="hidden"
        />
        <div className="w-12 h-12 mx-auto rounded-xl bg-[#58B6B2]/15 border border-[#58B6B2]/40 flex items-center justify-center mb-3">
          {uploading ? (
            <Loader2 className="w-6 h-6 text-[#58B6B2] animate-spin" />
          ) : (
            <UploadCloud className="w-6 h-6 text-[#58B6B2]" />
          )}
        </div>
        <h3 className="text-base font-medium text-[#F5F2EB]">
          {uploading ? `Uploading... ${uploadProgress}%` : 'Drag & drop documents here'}
        </h3>
        <p className="text-xs text-[#A6ADB8] mt-1 mb-4">
          PDF · DOCX · PPTX · TXT · MD — up to 10 MB per file, multiple files supported
        </p>
        <button
          type="button"
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
          className="knovi-btn-save inline-flex items-center gap-2"
        >
          <UploadCloud className="w-4 h-4" />
          Browse Files
        </button>
        {uploading && (
          <div className="max-w-md mx-auto mt-4 h-2 bg-[#0E131B] rounded-full overflow-hidden">
            <div
              className="h-full bg-[#58B6B2] transition-all"
              style={{ width: `${uploadProgress}%` }}
            />
          </div>
        )}
      </div>

      {feedback && (
        <div
          className={`p-3.5 rounded-lg border text-sm flex items-center gap-2.5 ${
            feedback.type === 'success'
              ? 'bg-[#2ECC71]/10 border-[#2ECC71]/40 text-[#F5F2EB]'
              : feedback.type === 'warning'
              ? 'bg-[#E6A23C]/10 border-[#E6A23C]/40 text-[#F5F2EB]'
              : 'bg-[#D9534F]/10 border-[#D9534F]/40 text-[#F5F2EB]'
          }`}
        >
          {feedback.type === 'success' ? (
            <CheckCircle2 className="w-4 h-4 text-[#2ECC71] shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 text-[#E6A23C] shrink-0" />
          )}
          <span>{feedback.text}</span>
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-[#A6ADB8] absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter documents by filename..."
            className="knovi-input w-full pl-10"
          />
        </div>
        <select
          value={fileTypeFilter}
          onChange={(e) => setFileTypeFilter(e.target.value)}
          className="knovi-input sm:w-44"
        >
          <option value="">All formats</option>
          {ALLOWED_EXTS.map((ext) => (
            <option key={ext} value={ext}>
              {ext.toUpperCase()}
            </option>
          ))}
        </select>
      </div>

      {/* Multi-Select Action Toolbar */}
      {selectedIds.length > 0 && (
        <div className="knovi-card px-5 py-3.5 border-[#D4B475]/50 bg-[#19202D] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-sm">
            <span className="px-2.5 py-0.5 rounded-full bg-[#D4B475]/20 text-[#D4B475] font-semibold text-xs">
              {selectedIds.length} selected
            </span>
            <span className="text-[#A6ADB8] text-xs hidden sm:inline">
              Use selected documents together
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => openGraphForDocs(selectedIds)}
              className="knovi-btn-gold py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
            >
              <Network className="w-3.5 h-3.5" /> View Graph
            </button>
            <button
              onClick={() => setStudyModal({ type: 'flashcards', docIds: selectedIds })}
              className="knovi-btn-merge py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
            >
              <Layers className="w-3.5 h-3.5 text-[#D4B475]" /> Generate Flashcards
            </button>
            <button
              onClick={() => setStudyModal({ type: 'quiz', docIds: selectedIds })}
              className="knovi-btn-save py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
            >
              <ClipboardCheck className="w-3.5 h-3.5" /> Generate Quiz
            </button>
            <button
              onClick={() => setSelectedIds([])}
              className="p-1.5 rounded-lg text-[#A6ADB8] hover:text-[#F5F2EB] hover:bg-white/5"
              title="Clear selection"
              aria-label="Clear selection"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Document List */}
      <div className="knovi-card overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center py-16 text-[#A6ADB8] gap-2">
            <Loader2 className="w-5 h-5 animate-spin text-[#D4B475]" />
            Loading documents...
          </div>
        ) : docs.length === 0 ? (
          <div className="py-16 text-center space-y-2">
            <FileText className="w-8 h-8 text-[#A6ADB8]/50 mx-auto" />
            <p className="text-sm text-[#A6ADB8]">No documents found. Upload your first file above.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-[#0E131B] text-xs uppercase tracking-wider text-[#A6ADB8]">
                <tr>
                  <th className="pl-5 pr-2 py-3 w-10">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={toggleSelectAll}
                      aria-label="Select all documents"
                      className="w-4 h-4 rounded accent-[#D4B475] cursor-pointer"
                    />
                  </th>
                  <th className="text-left px-3 py-3">Document</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-left px-4 py-3">Details</th>
                  <th className="text-left px-4 py-3">Updated</th>
                  <th className="text-right px-5 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {docs.map((doc) => {
                  const badge = FILE_BADGE_COLORS[doc.file_type?.toLowerCase()] || FILE_BADGE_COLORS.txt;
                  const isActive = ACTIVE_STATUSES.has(doc.status);
                  const isSelected = selectedIds.includes(doc.id);
                  return (
                    <tr
                      key={doc.id}
                      onClick={() => openGraphForDocs([doc.id])}
                      className={`cursor-pointer transition-colors ${
                        isSelected
                          ? 'bg-[#D4B475]/[0.07] hover:bg-[#D4B475]/[0.10]'
                          : 'hover:bg-white/[0.03]'
                      }`}
                    >
                      <td
                        className="pl-5 pr-2 py-4"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleSelect(doc.id)}
                          aria-label={`Select ${doc.original_filename}`}
                          className="w-4 h-4 rounded accent-[#D4B475] cursor-pointer"
                        />
                      </td>
                      <td className="px-3 py-4">
                        <div className="flex items-center gap-3">
                          <span
                            className="px-2 py-0.5 text-[11px] rounded uppercase font-semibold border shrink-0"
                            style={{ background: badge.bg, color: badge.text, borderColor: badge.border }}
                          >
                            {doc.file_type}
                          </span>
                          <div className="min-w-0">
                            <div className="text-[#F5F2EB] font-medium truncate max-w-xs hover:text-[#D4B475] transition-colors">
                              {doc.original_filename}
                            </div>
                            <div className="text-xs text-[#A6ADB8]">
                              {formatBytes(doc.file_size)}
                              {doc.page_count ? ` · ${doc.page_count} page${doc.page_count === 1 ? '' : 's'}` : ''}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-4">
                        <div className="space-y-1.5">
                          <span className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-0.5 rounded-full border ${getStatusBadgeClass(doc.status)}`}>
                            {isActive && <Loader2 className="w-3 h-3 animate-spin" />}
                            {doc.status}
                          </span>
                          {isActive && (
                            <div className="w-32 h-1.5 bg-[#0E131B] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[#58B6B2] transition-all"
                                style={{ width: `${doc.progress || 10}%` }}
                              />
                            </div>
                          )}
                          {doc.error_message && (
                            <div className="text-[11px] text-[#D9534F] max-w-xs truncate" title={doc.error_message}>
                              {doc.error_message}
                            </div>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-4 text-xs text-[#A6ADB8]">
                        <div>{doc.chunk_count || 0} chunks</div>
                      </td>
                      <td className="px-4 py-4 text-xs text-[#A6ADB8] whitespace-nowrap">
                        {formatDate(doc.updated_at)}
                      </td>
                      <td
                        className="px-5 py-4 text-right whitespace-nowrap"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() => openGraphForDocs([doc.id])}
                            className="p-2 rounded-lg border border-white/10 text-[#A6ADB8] hover:text-[#58B6B2] hover:border-[#58B6B2]/45 transition-colors"
                            title="Open Knowledge Graph for this document"
                            aria-label={`Open graph for ${doc.original_filename}`}
                          >
                            <Network className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => setViewingDocId(doc.id)}
                            className="p-2 rounded-lg border border-white/10 text-[#A6ADB8] hover:text-[#D4B475] hover:border-[#D4B475]/40 transition-colors"
                            title="Preview document & passages"
                          >
                            <Eye className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => handleReprocess(doc)}
                            className="p-2 rounded-lg border border-white/10 text-[#A6ADB8] hover:text-[#58B6B2] hover:border-[#58B6B2]/40 transition-colors"
                            title="Reprocess document"
                          >
                            <RefreshCw className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => handleDelete(doc)}
                            className="p-2 rounded-lg border border-white/10 text-[#A6ADB8] hover:text-[#D9534F] hover:border-[#D9534F]/40 transition-colors"
                            title="Delete document"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {viewingDocId && (
        <DocumentSourceModal
          documentId={viewingDocId}
          onClose={() => setViewingDocId(null)}
        />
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
    </div>
  );
}
