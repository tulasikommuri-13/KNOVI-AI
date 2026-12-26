import React, { useEffect, useState } from 'react';
import { Sparkles, Loader2, Copy, AlertTriangle, RefreshCw, BookOpen } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import api, { extractErrorMessage } from '../services/api';
import AudioControls from '../components/AudioControls';
import { formatDate } from '../utils/formatters';

export default function InsightsPage() {
  const [insights, setInsights] = useState(null);
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [summaryType, setSummaryType] = useState('cross_document');
  const [selectedDocId, setSelectedDocId] = useState('');
  const [topicInput, setTopicInput] = useState('');
  const [error, setError] = useState('');

  const loadAll = async () => {
    try {
      const [insRes, docRes] = await Promise.all([api.get('/insights'), api.get('/documents')]);
      setInsights(insRes.data);
      const completed = (docRes.data.documents || []).filter((d) => d.status === 'Completed');
      setDocs(completed);
      if (completed.length && !selectedDocId) setSelectedDocId(completed[0].id);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load insights.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const generateSummary = async (force = false) => {
    setGenerating(true);
    setError('');
    try {
      const payload = { summary_type: summaryType, force_regenerate: force };
      if (summaryType === 'document') payload.target_id = selectedDocId;
      if (summaryType === 'topic') payload.topic = topicInput.trim();
      await api.post('/insights/summaries', payload);
      await loadAll();
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not generate summary.'));
    } finally {
      setGenerating(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-28 text-[#A6ADB8] gap-2">
        <Loader2 className="w-5 h-5 animate-spin text-[#D4B475]" />
        Analyzing cross-document insights...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold text-[#F5F2EB]">Insights & Summaries</h1>
        <p className="text-sm text-[#A6ADB8] mt-1">
          Cached document, topic, and cross-document syntheses plus similarity, centrality, and knowledge gaps.
        </p>
      </div>

      {/* Summary Generator */}
      <div className="knovi-card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#F5F2EB]">
          <Sparkles className="w-4 h-4 text-[#D4B475]" />
          Generate or Retrieve Summary
        </div>
        <div className="flex flex-col md:flex-row gap-3">
          <select
            value={summaryType}
            onChange={(e) => setSummaryType(e.target.value)}
            className="knovi-input md:w-52"
          >
            <option value="cross_document">Cross-Document Synthesis</option>
            <option value="document">Single Document Summary</option>
            <option value="topic">Topic-Wise Summary</option>
          </select>

          {summaryType === 'document' && (
            <select
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="knovi-input flex-1"
            >
              {docs.length === 0 ? (
                <option value="">No completed documents</option>
              ) : (
                docs.map((d) => <option key={d.id} value={d.id}>{d.original_filename}</option>)
              )}
            </select>
          )}
          {summaryType === 'topic' && (
            <input
              type="text"
              value={topicInput}
              onChange={(e) => setTopicInput(e.target.value)}
              placeholder="Enter topic (e.g. neural networks, cloud security)..."
              className="knovi-input flex-1"
            />
          )}

          <button
            disabled={
              generating ||
              (summaryType === 'document' && !selectedDocId) ||
              (summaryType === 'topic' && !topicInput.trim())
            }
            onClick={() => generateSummary(false)}
            className="knovi-btn-save inline-flex items-center justify-center gap-2"
          >
            {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <BookOpen className="w-4 h-4" />}
            Get Summary
          </button>
          <button
            disabled={generating}
            onClick={() => generateSummary(true)}
            className="knovi-btn-ghost inline-flex items-center justify-center gap-1.5 text-xs"
            title="Force regeneration"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Regenerate
          </button>
        </div>
        {error && <div className="text-xs text-[#D9534F]">{error}</div>}
      </div>

      {/* Saved Summaries */}
      <div className="space-y-3">
        <h2 className="text-base font-semibold text-[#F5F2EB]">
          Saved Summaries ({insights?.summaries?.length || 0})
        </h2>
        {(insights?.summaries || []).length === 0 ? (
          <div className="knovi-card p-10 text-center text-sm text-[#A6ADB8]">
            No summaries generated yet. Create one above — it will be cached for instant reuse.
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {insights.summaries.map((s) => (
              <div key={s.id} className="knovi-card p-5 space-y-3 border-l-4 border-l-[#D4B475]">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-[#F5F2EB]">{s.title}</div>
                    <div className="text-[11px] text-[#A6ADB8] mt-0.5 capitalize">
                      {s.summary_type.replace(/_/g, ' ')} · {s.provider} · {formatDate(s.updated_at)}
                    </div>
                  </div>
                  <AudioControls text={s.content} sourceId={s.id} compact />
                </div>
                <div className="text-xs text-[#F5F2EB]/90 leading-relaxed whitespace-pre-wrap bg-[#0E131B] p-3.5 rounded-lg border border-white/5 max-h-64 overflow-y-auto">
                  {s.content}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Analytics Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="knovi-card p-5 space-y-3">
          <h2 className="text-base font-semibold text-[#F5F2EB]">Most Connected Concepts</h2>
          {(insights?.top_concepts || []).length === 0 ? (
            <p className="text-xs text-[#A6ADB8] py-8 text-center">No connected concepts yet.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={insights.top_concepts.slice(0, 8)} layout="vertical" margin={{ left: 30 }}>
                  <XAxis type="number" stroke="#A6ADB8" fontSize={11} allowDecimals={false} />
                  <YAxis type="category" dataKey="name" stroke="#A6ADB8" fontSize={11} width={110} />
                  <Tooltip contentStyle={{ background: '#0E131B', border: '1px solid rgba(245,242,235,0.14)', borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="connections" fill="#58B6B2" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="knovi-card p-5 space-y-3">
          <h2 className="text-base font-semibold text-[#F5F2EB]">Entity Category Distribution</h2>
          {(insights?.category_distribution || []).length === 0 ? (
            <p className="text-xs text-[#A6ADB8] py-8 text-center">No categories yet.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={insights.category_distribution.slice(0, 8)}>
                  <XAxis dataKey="name" stroke="#A6ADB8" fontSize={10} interval={0} angle={-20} textAnchor="end" height={50} />
                  <YAxis stroke="#A6ADB8" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ background: '#0E131B', border: '1px solid rgba(245,242,235,0.14)', borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="count" fill="#D4B475" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Similarity, Duplicates & Knowledge Gaps */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="knovi-card p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Copy className="w-4 h-4 text-[#58B6B2]" />
            <h2 className="text-base font-semibold text-[#F5F2EB]">Similar & Duplicate Documents</h2>
          </div>
          {([...(insights?.duplicate_documents || []), ...(insights?.similar_documents || [])]).length === 0 ? (
            <p className="text-xs text-[#A6ADB8] py-6 text-center">
              Upload at least two related documents to detect similarity and duplicates.
            </p>
          ) : (
            <div className="space-y-2">
              {(insights.duplicate_documents || []).map((p, i) => (
                <div key={`dup-${i}`} className="knovi-subpanel p-3 text-xs border-l-2 border-l-[#D9534F] flex items-center justify-between gap-2">
                  <span className="truncate">{p.doc_a_name} ↔ {p.doc_b_name}</span>
                  <span className="text-[#D9534F] font-semibold shrink-0">Duplicate ({Math.round(p.similarity * 100)}%)</span>
                </div>
              ))}
              {(insights.similar_documents || []).map((p, i) => (
                <div key={`sim-${i}`} className="knovi-subpanel p-3 text-xs border-l-2 border-l-[#58B6B2] flex items-center justify-between gap-2">
                  <span className="truncate">{p.doc_a_name} ↔ {p.doc_b_name}</span>
                  <span className="text-[#58B6B2] font-semibold shrink-0">{Math.round(p.similarity * 100)}% similar</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="knovi-card p-5 space-y-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-[#E6A23C]" />
            <h2 className="text-base font-semibold text-[#F5F2EB]">Evidence-Based Knowledge Gaps</h2>
          </div>
          {(insights?.knowledge_gaps || []).length === 0 ? (
            <p className="text-xs text-[#A6ADB8] py-6 text-center">No isolated concepts detected yet.</p>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {insights.knowledge_gaps.map((g) => (
                <div key={g.entity_id} className="knovi-subpanel p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#F5F2EB]">{g.name}</span>
                    <span className="text-[#E6A23C]">{g.category}</span>
                  </div>
                  <div className="text-[#A6ADB8] mt-1">{g.reason}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
