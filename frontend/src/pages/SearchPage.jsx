import React, { useEffect, useState } from 'react';
import { Search, Loader2, FileText, MapPin, History, Sparkles } from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import { FILE_BADGE_COLORS, formatDate } from '../utils/formatters';
import DocumentSourceModal from '../components/DocumentSourceModal';

export default function SearchPage() {
  const [query, setQuery] = useState('');
  const [fileType, setFileType] = useState('');
  const [results, setResults] = useState([]);
  const [meta, setMeta] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [sourceModal, setSourceModal] = useState(null);

  const loadHistory = () => {
    api
      .get('/search/history')
      .then((res) => setHistory(res.data.history || []))
      .catch(() => {});
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const runSearch = async (overrideQuery = null) => {
    const q = (overrideQuery ?? query).trim();
    if (!q) return;
    if (overrideQuery) setQuery(overrideQuery);
    setLoading(true);
    setError('');
    try {
      const payload = { query: q, top_k: 12, min_score: 0.05 };
      if (fileType) payload.file_types = [fileType];
      const res = await api.post('/search/semantic', payload);
      setResults(res.data.results || []);
      setMeta({ total: res.data.total, provider: res.data.provider, query: res.data.query });
      loadHistory();
    } catch (err) {
      setError(extractErrorMessage(err, 'Semantic search failed.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold text-[#F5F2EB]">Semantic Search</h1>
        <p className="text-sm text-[#A6ADB8] mt-1">
          Search across your documents by meaning. Every result links straight to its source passage.
        </p>
      </div>

      {/* Search Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          runSearch();
        }}
        className="knovi-card p-5 space-y-4"
      >
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[#D4B475] absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. Find documents related to machine learning and vector databases..."
              className="knovi-input w-full pl-10"
            />
          </div>
          <select
            value={fileType}
            onChange={(e) => setFileType(e.target.value)}
            className="knovi-input sm:w-40"
          >
            <option value="">All formats</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="pptx">PPTX</option>
            <option value="txt">TXT</option>
            <option value="md">MD</option>
          </select>
          <button type="submit" disabled={loading || !query.trim()} className="knovi-btn-gold inline-flex items-center justify-center gap-2">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            Search
          </button>
        </div>

        {/* Example Queries */}
        <div className="flex flex-wrap gap-2">
          {[
            'Find documents related to machine learning',
            'Which documents mention cloud computing?',
            'Show concepts related to cybersecurity',
            'Research about neural networks',
          ].map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => runSearch(ex)}
              className="text-xs px-3 py-1 rounded-full bg-[#0E131B] border border-white/10 text-[#A6ADB8] hover:text-[#F5F2EB] hover:border-[#D4B475]/40 transition-colors"
            >
              {ex}
            </button>
          ))}
        </div>
      </form>

      {error && (
        <div className="knovi-card p-4 border-[#D9534F]/40 text-sm text-[#F5F2EB]">{error}</div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-4 gap-6">
        {/* Results */}
        <div className="xl:col-span-3 space-y-4">
          {meta && (
            <div className="flex items-center justify-between text-xs text-[#A6ADB8]">
              <span>
                Showing <strong className="text-[#F5F2EB]">{meta.total}</strong> result(s) for “{meta.query}”
              </span>
              <span>Vector engine: {meta.provider}</span>
            </div>
          )}

          {loading ? (
            <div className="knovi-card py-16 flex items-center justify-center gap-2 text-[#A6ADB8]">
              <Loader2 className="w-5 h-5 animate-spin text-[#D4B475]" />
              Searching vector index...
            </div>
          ) : results.length === 0 ? (
            <div className="knovi-card py-16 text-center text-sm text-[#A6ADB8]">
              {meta
                ? 'No matching passages found. Try broader wording or upload more documents.'
                : 'Enter a natural language query above to search your personal knowledge base.'}
            </div>
          ) : (
            results.map((hit) => {
              const badge = FILE_BADGE_COLORS[hit.file_type?.toLowerCase()] || FILE_BADGE_COLORS.txt;
              const pct = Math.round((hit.score || 0) * 100);
              return (
                <div
                  key={hit.chunk_id}
                  onClick={() =>
                    setSourceModal({
                      documentId: hit.document_id,
                      targetPage: hit.page_number,
                      targetChunkId: hit.chunk_id,
                      highlightPassage: hit.passage,
                    })
                  }
                  className="knovi-card p-5 hover:border-[#D4B475]/50 transition-all cursor-pointer space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span
                        className="px-2 py-0.5 text-[11px] rounded uppercase font-semibold border shrink-0"
                        style={{ background: badge.bg, color: badge.text, borderColor: badge.border }}
                      >
                        {hit.file_type}
                      </span>
                      <span className="text-sm font-medium text-[#F5F2EB] flex items-center gap-1.5 truncate">
                        <FileText className="w-4 h-4 text-[#D4B475] shrink-0" />
                        {hit.document_name}
                      </span>
                      <span className="text-xs text-[#58B6B2] flex items-center gap-1 shrink-0">
                        <MapPin className="w-3 h-3" /> {hit.section || `Page ${hit.page_number}`}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <div className="w-20 h-1.5 bg-[#0E131B] rounded-full overflow-hidden">
                        <div className="h-full bg-[#58B6B2]" style={{ width: `${Math.min(100, pct)}%` }} />
                      </div>
                      <span className="text-xs font-mono text-[#D4B475]">{pct}%</span>
                    </div>
                  </div>
                  <p className="text-sm text-[#F5F2EB]/85 leading-relaxed bg-[#0E131B] p-3.5 rounded-lg border border-white/5">
                    {hit.passage}
                  </p>
                </div>
              );
            })
          )}
        </div>

        {/* History Sidebar */}
        <div className="knovi-card p-4 space-y-3 self-start">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#F5F2EB]">
            <History className="w-4 h-4 text-[#D4B475]" />
            Recent Searches
          </div>
          {history.length === 0 ? (
            <p className="text-xs text-[#A6ADB8]">Your searches will be saved here.</p>
          ) : (
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {history.map((h) => (
                <button
                  key={h.id}
                  onClick={() => runSearch(h.query)}
                  className="w-full text-left knovi-subpanel p-2.5 hover:border-[#D4B475]/40 transition-colors"
                >
                  <div className="text-xs text-[#F5F2EB] truncate">{h.query}</div>
                  <div className="text-[11px] text-[#A6ADB8] mt-1">
                    {h.result_count} hits · {formatDate(h.created_at)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {sourceModal && (
        <DocumentSourceModal
          {...sourceModal}
          onClose={() => setSourceModal(null)}
        />
      )}
    </div>
  );
}
