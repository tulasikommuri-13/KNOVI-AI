import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FileText,
  GitBranch,
  Link2,
  Activity,
  ShieldCheck,
  Upload,
  MessageSquareText,
  Loader2,
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import api, { extractErrorMessage } from '../services/api';
import { FILE_BADGE_COLORS, formatBytes, formatDate, getStatusBadgeClass } from '../utils/formatters';

function StatCard({ label, value, sub, icon: Icon, accent }) {
  return (
    <div className="knovi-card p-5 flex items-start justify-between">
      <div>
        <div className="text-xs uppercase tracking-wider text-[#A6ADB8]">{label}</div>
        <div className="text-3xl font-semibold text-[#F5F2EB] mt-2">{value}</div>
        {sub && <div className="text-xs text-[#A6ADB8] mt-1">{sub}</div>}
      </div>
      <div
        className="w-10 h-10 rounded-lg flex items-center justify-center border"
        style={{
          backgroundColor: `${accent}18`,
          borderColor: `${accent}44`,
          color: accent,
        }}
      >
        <Icon className="w-5 h-5" />
      </div>
    </div>
  );
}

export default function OverviewPage() {
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);
  const [activity, setActivity] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showDevDetails, setShowDevDetails] = useState(false);

  useEffect(() => {
    Promise.all([api.get('/dashboard/stats'), api.get('/dashboard/activity')])
      .then(([sRes, aRes]) => {
        setStats(sRes.data);
        setActivity(aRes.data.activity || []);
      })
      .catch((err) => setError(extractErrorMessage(err, 'Failed to load dashboard overview.')))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-28 text-[#A6ADB8] gap-2">
        <Loader2 className="w-5 h-5 animate-spin text-[#D4B475]" />
        Loading your knowledge overview...
      </div>
    );
  }

  if (error) {
    return (
      <div className="knovi-card p-6 border-[#D9534F]/40 text-sm text-[#F5F2EB]">{error}</div>
    );
  }

  const totals = stats?.totals || {};
  const health = stats?.system_health || {};
  const statusData = Object.entries(stats?.document_status_breakdown || {}).map(([name, value]) => ({
    name,
    value,
  }));
  const barColors = {
    Completed: '#2ECC71',
    Failed: '#D9534F',
    Queued: '#E6A23C',
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-[#F5F2EB]">Overview</h1>
          <p className="text-sm text-[#A6ADB8] mt-1">
            Your workspace at a glance — click any document to explore its knowledge graph.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link to="/documents" className="knovi-btn-save inline-flex items-center gap-2">
            <Upload className="w-4 h-4" />
            Upload Documents
          </Link>
          <Link to="/assistant" className="knovi-btn-ghost inline-flex items-center gap-2">
            <MessageSquareText className="w-4 h-4 text-[#58B6B2]" />
            Ask AI
          </Link>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          label="Total Documents"
          value={totals.documents ?? 0}
          sub={`${totals.completed_documents ?? 0} ready to explore`}
          icon={FileText}
          accent="#D4B475"
        />
        <StatCard
          label="Relationships"
          value={totals.relationships ?? 0}
          sub="Connections across your knowledge"
          icon={GitBranch}
          accent="#8B7CF6"
        />
        <StatCard
          label="Connected Concepts"
          value={totals.connected_concepts ?? 0}
          sub="Linked across 2+ documents"
          icon={Link2}
          accent="#2ECC71"
        />
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Recent Documents */}
        <div className="knovi-card p-5 xl:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#F5F2EB]">Recent Documents</h2>
            <Link to="/documents" className="text-xs text-[#D4B475] hover:underline flex items-center gap-1">
              Manage all <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {(stats?.recent_documents || []).length === 0 ? (
            <div className="py-12 text-center text-sm text-[#A6ADB8]">
              No documents uploaded yet. Upload PDFs, DOCX, PPTX, TXT, or MD files to build your graph.
            </div>
          ) : (
            <div className="divide-y divide-white/5">
              {stats.recent_documents.map((doc) => {
                const badge = FILE_BADGE_COLORS[doc.file_type?.toLowerCase()] || FILE_BADGE_COLORS.txt;
                return (
                  <button
                    key={doc.id}
                    type="button"
                    onClick={() => navigate(`/graph?docIds=${encodeURIComponent(doc.id)}`)}
                    className="w-full text-left py-3 px-2 -mx-2 rounded-lg hover:bg-white/[0.04] transition-colors flex flex-wrap items-center justify-between gap-3 group"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span
                        className="px-2 py-0.5 text-[11px] rounded uppercase font-semibold border shrink-0"
                        style={{ background: badge.bg, color: badge.text, borderColor: badge.border }}
                      >
                        {doc.file_type}
                      </span>
                      <div className="min-w-0">
                        <div className="text-sm text-[#F5F2EB] group-hover:text-[#D4B475] transition-colors truncate font-medium">
                          {doc.original_filename}
                        </div>
                        <div className="text-xs text-[#A6ADB8]">
                          {formatBytes(doc.file_size)}
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className={`text-xs px-2.5 py-0.5 rounded-full border ${getStatusBadgeClass(doc.status)}`}>
                        {doc.status}
                      </span>
                      <span className="text-xs text-[#A6ADB8] hidden sm:inline">{formatDate(doc.updated_at)}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* System Health (clean user-facing view + optional developer toggle) */}
        <div className="knovi-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#2ECC71]" />
              <h2 className="text-base font-semibold text-[#F5F2EB]">Workspace Status</h2>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-[#2ECC71]/10 border border-[#2ECC71]/35 text-[#2ECC71] font-medium">
              Operational
            </span>
          </div>

          <div className="space-y-2.5 text-xs">
            <div className="knovi-subpanel p-3 flex items-center justify-between">
              <span className="text-[#A6ADB8]">Storage</span>
              <span className="text-[#2ECC71] font-medium">
                {health.database?.connected ? 'Connected' : 'Unavailable'}
              </span>
            </div>
            <div className="knovi-subpanel p-3 flex items-center justify-between">
              <span className="text-[#A6ADB8]">Document Processing</span>
              <span className="text-[#2ECC71] font-medium">Ready</span>
            </div>
            <div className="knovi-subpanel p-3 flex items-center justify-between">
              <span className="text-[#A6ADB8]">Search Index</span>
              <span className="text-[#2ECC71] font-medium">Ready</span>
            </div>
            <div className="knovi-subpanel p-3 flex items-center justify-between">
              <span className="text-[#A6ADB8]">AI Assistant</span>
              <span className="text-[#58B6B2] font-medium">Ready</span>
            </div>
          </div>

          {/* Optional Developer Details Toggle */}
          <button
            type="button"
            onClick={() => setShowDevDetails((v) => !v)}
            className="w-full flex items-center justify-between text-[11px] text-[#A6ADB8] hover:text-[#F5F2EB] pt-1 transition-colors"
          >
            <span>Developer diagnostics</span>
            {showDevDetails ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>

          {showDevDetails && (
            <div className="space-y-1.5 text-[11px] p-3 rounded-lg bg-[#0E131B] border border-white/10 font-mono text-[#A6ADB8]">
              <div>db: <span className="text-[#F5F2EB]">{health.database?.mode || 'unknown'}</span></div>
              <div>queue: <span className="text-[#F5F2EB]">{health.queue_mode || 'unknown'}</span></div>
              <div>embeddings: <span className="text-[#F5F2EB]">{health.embeddings?.provider || 'unknown'}</span></div>
              <div>llm: <span className="text-[#F5F2EB]">{health.llm?.configured ? `groq/${health.llm.model}` : 'extractive'}</span></div>
              <div>langfuse: <span className="text-[#F5F2EB]">{health.langfuse_active ? 'active' : 'off'}</span></div>
            </div>
          )}

          {statusData.length > 0 && (
            <div className="pt-2">
              <div className="text-xs text-[#A6ADB8] mb-2">Document Status</div>
              <div className="h-36">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={statusData}>
                    <XAxis dataKey="name" stroke="#A6ADB8" fontSize={11} />
                    <YAxis allowDecimals={false} stroke="#A6ADB8" fontSize={11} width={28} />
                    <Tooltip
                      contentStyle={{ background: '#0E131B', border: '1px solid rgba(245,242,235,0.14)', borderRadius: 8, fontSize: 12 }}
                    />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                      {statusData.map((entry, idx) => (
                        <Cell key={idx} fill={barColors[entry.name] || '#58B6B2'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Bottom Row: Connections & Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="knovi-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#F5F2EB]">Recent Graph Connections</h2>
            <Link to="/graph" className="text-xs text-[#D4B475] hover:underline flex items-center gap-1">
              Open Graph <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {(stats?.recent_connections || []).length === 0 ? (
            <div className="py-8 text-center text-sm text-[#A6ADB8]">
              Relationships will appear here after your first document finishes processing.
            </div>
          ) : (
            <div className="space-y-2">
              {stats.recent_connections.map((rel) => (
                <div key={rel.id} className="knovi-subpanel px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-[#F5F2EB] font-medium">{rel.source_name}</span>
                    <span className="px-2 py-0.5 rounded bg-[#D4B475]/15 text-[#D4B475]">
                      {rel.relationship_type.replace(/_/g, ' ')}
                    </span>
                    <span className="text-[#F5F2EB] font-medium">{rel.target_name}</span>
                  </div>
                  <span className="text-[#A6ADB8] truncate max-w-[160px]">
                    {rel.source_document_name} {rel.page_number ? `· p.${rel.page_number}` : ''}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="knovi-card p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#D4B475]" />
            <h2 className="text-base font-semibold text-[#F5F2EB]">Recent Activity</h2>
          </div>
          {activity.length === 0 ? (
            <div className="py-8 text-center text-sm text-[#A6ADB8]">No activity recorded yet.</div>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {activity.slice(0, 10).map((item) => (
                <div key={item.id} className="knovi-subpanel px-3.5 py-2.5 flex items-center justify-between gap-3 text-xs">
                  <div className="min-w-0">
                    <div className="text-[#F5F2EB] truncate">{item.title}</div>
                    <div className="text-[#A6ADB8] capitalize mt-0.5">{item.action.replace(/_/g, ' ')}</div>
                  </div>
                  <span className="text-[#A6ADB8] shrink-0">{formatDate(item.created_at)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
