import React, { useEffect, useState } from 'react';
import { FileText, Loader2, X, MapPin, Hash } from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import { FILE_BADGE_COLORS, formatBytes, getStatusBadgeClass } from '../utils/formatters';

function highlightPassage(text, highlight) {
  if (!highlight || !text) return text;
  const snippet = highlight.trim().slice(0, 120);
  const idx = text.toLowerCase().indexOf(snippet.toLowerCase());
  if (idx === -1) {
    // Try first 40 chars
    const short = snippet.slice(0, 40);
    const sIdx = short.length >= 12 ? text.toLowerCase().indexOf(short.toLowerCase()) : -1;
    if (sIdx === -1) return text;
    return (
      <>
        {text.slice(0, sIdx)}
        <mark className="bg-[#D4B475]/30 text-[#F5F2EB] px-1 rounded">{text.slice(sIdx, sIdx + short.length)}</mark>
        {text.slice(sIdx + short.length)}
      </>
    );
  }
  return (
    <>
      {text.slice(0, idx)}
      <mark className="bg-[#D4B475]/30 text-[#F5F2EB] px-1 rounded">{text.slice(idx, idx + snippet.length)}</mark>
      {text.slice(idx + snippet.length)}
    </>
  );
}

export default function DocumentSourceModal({ documentId, highlightPassage: highlightText, targetPage, targetChunkId, onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!documentId) return;
    setLoading(true);
    setError('');
    api
      .get(`/documents/${documentId}?include_chunks=true`)
      .then((res) => setData(res.data))
      .catch((err) => setError(extractErrorMessage(err, 'Could not load document.')))
      .finally(() => setLoading(false));
  }, [documentId]);

  useEffect(() => {
    if (!data || !targetChunkId) return;
    const el = document.getElementById(`chunk-${targetChunkId}`);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [data, targetChunkId]);

  if (!documentId) return null;
  const doc = data?.document;
  const badge = FILE_BADGE_COLORS[doc?.file_type?.toLowerCase()] || FILE_BADGE_COLORS.txt;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div className="knovi-card w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden border border-[#D4B475]/30">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-white/10 bg-[#0E131B]">
          <div className="flex items-center gap-3 min-w-0">
            <FileText className="w-5 h-5 text-[#D4B475] shrink-0" />
            <div className="min-w-0">
              <h3 className="font-semibold text-[#F5F2EB] truncate">
                {doc?.original_filename || 'Loading document...'}
              </h3>
              {doc && (
                <div className="flex flex-wrap items-center gap-2 mt-1 text-xs text-[#A6ADB8]">
                  <span
                    className="px-2 py-0.5 rounded uppercase font-semibold border"
                    style={{ background: badge.bg, color: badge.text, borderColor: badge.border }}
                  >
                    {doc.file_type}
                  </span>
                  <span className={`px-2 py-0.5 rounded border ${getStatusBadgeClass(doc.status)}`}>
                    {doc.status}
                  </span>
                  <span>{formatBytes(doc.file_size)}</span>
                  <span>{doc.page_count} pages</span>
                  <span>{doc.chunk_count} chunks</span>
                  {targetPage && (
                    <span className="text-[#D4B475] flex items-center gap-1">
                      <MapPin className="w-3 h-3" /> Page {targetPage}
                    </span>
                  )}
                </div>
              )}
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-[#A6ADB8] hover:text-[#F5F2EB] hover:bg-white/5"
            aria-label="Close document viewer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {loading && (
            <div className="flex items-center justify-center py-16 text-[#A6ADB8] gap-2">
              <Loader2 className="w-5 h-5 animate-spin text-[#D4B475]" />
              Loading persisted document chunks...
            </div>
          )}
          {error && (
            <div className="p-4 rounded-lg bg-[#D9534F]/10 border border-[#D9534F]/30 text-[#F5F2EB] text-sm">
              {error}
            </div>
          )}
          {!loading && !error && data && (
            <>
              {data.entities?.length > 0 && (
                <div className="knovi-subpanel p-4">
                  <div className="text-xs uppercase tracking-wider text-[#A6ADB8] mb-2">
                    Extracted Concepts ({data.entities.length})
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {data.entities.slice(0, 24).map((e) => (
                      <span
                        key={e.id}
                        className="text-xs px-2.5 py-1 rounded-full bg-[#0E131B] border border-white/10 text-[#F5F2EB]"
                      >
                        {e.name}
                        <span className="text-[#A6ADB8] ml-1.5">{e.category}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="space-y-3">
                {(data.chunks || []).map((chunk) => {
                  const isTarget =
                    (targetChunkId && chunk.id === targetChunkId) ||
                    (targetPage && chunk.page_number === Number(targetPage) && !targetChunkId) ||
                    (highlightText &&
                      chunk.text?.toLowerCase().includes(highlightText.trim().slice(0, 35).toLowerCase()));
                  return (
                    <div
                      key={chunk.id}
                      id={`chunk-${chunk.id}`}
                      className={`p-4 rounded-xl border transition-all ${
                        isTarget
                          ? 'bg-[#D4B475]/10 border-[#D4B475]/60 shadow-goldGlow'
                          : 'bg-[#0E131B] border-white/10'
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs text-[#A6ADB8] mb-2">
                        <span className="flex items-center gap-1.5 font-medium text-[#58B6B2]">
                          <Hash className="w-3.5 h-3.5" />
                          {chunk.section || `Page ${chunk.page_number}`}
                          {isTarget && (
                            <span className="ml-2 px-2 py-0.5 rounded bg-[#D4B475]/20 text-[#D4B475]">
                              Supporting Source
                            </span>
                          )}
                        </span>
                        <span>Page {chunk.page_number} · Chunk #{chunk.chunk_index + 1}</span>
                      </div>
                      <p className="text-sm leading-relaxed text-[#F5F2EB]/90 whitespace-pre-wrap">
                        {isTarget && highlightText
                          ? highlightPassage(chunk.text, highlightText)
                          : chunk.text}
                      </p>
                    </div>
                  );
                })}
                {(!data.chunks || data.chunks.length === 0) && (
                  <p className="text-center text-sm text-[#A6ADB8] py-8">
                    No extracted chunks found for this document yet.
                  </p>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
