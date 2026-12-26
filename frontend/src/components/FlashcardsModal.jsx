import React, { useEffect, useMemo, useState } from 'react';
import {
  X,
  Loader2,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  CheckCircle2,
  BookmarkCheck,
  Download,
  FileText,
  Layers,
  AlertCircle,
} from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import DocumentSourceModal from './DocumentSourceModal';

export default function FlashcardsModal({
  documentIds = [],
  topic = null,
  count = 10,
  onClose,
}) {
  const [cards, setCards] = useState([]);
  const [docsUsed, setDocsUsed] = useState([]);
  const [genMode, setGenMode] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [currentIdx, setCurrentIdx] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [statusMap, setStatusMap] = useState({}); // id -> 'known' | 'review'
  const [reviewOnly, setReviewOnly] = useState(false);
  const [cardCount, setCardCount] = useState(count);
  const [sourceModal, setSourceModal] = useState(null);

  const loadFlashcards = async (requestedCount = cardCount) => {
    setLoading(true);
    setError('');
    setFlipped(false);
    setCurrentIdx(0);
    setStatusMap({});
    setReviewOnly(false);
    try {
      const res = await api.post('/api/study/flashcards', {
        document_ids: documentIds,
        topic: topic || null,
        count: requestedCount,
      });
      setCards(res.data.flashcards || []);
      setDocsUsed(res.data.documents || []);
      setGenMode(res.data.generation_mode || '');
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not generate flashcards from the selected documents.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFlashcards(count);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(documentIds), topic]);

  const visibleCards = useMemo(() => {
    if (!reviewOnly) return cards;
    return cards.filter((c) => statusMap[c.id] === 'review');
  }, [cards, reviewOnly, statusMap]);

  useEffect(() => {
    if (currentIdx >= visibleCards.length && visibleCards.length > 0) {
      setCurrentIdx(visibleCards.length - 1);
    }
  }, [visibleCards.length, currentIdx]);

  // Keyboard navigation: Left/Right + Space to flip
  useEffect(() => {
    const onKey = (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
      if (e.key === ' ' && visibleCards.length > 0) {
        e.preventDefault();
        setFlipped((v) => !v);
      } else if (e.key === 'ArrowRight') {
        setCurrentIdx((i) => Math.min(visibleCards.length - 1, i + 1));
        setFlipped(false);
      } else if (e.key === 'ArrowLeft') {
        setCurrentIdx((i) => Math.max(0, i - 1));
        setFlipped(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [visibleCards.length]);

  const knownCount = cards.filter((c) => statusMap[c.id] === 'known').length;
  const reviewCount = cards.filter((c) => statusMap[c.id] === 'review').length;
  const activeCard = visibleCards[currentIdx];
  const progressPct = cards.length ? Math.round(((knownCount + reviewCount) / cards.length) * 100) : 0;

  const markCard = (id, state) => {
    setStatusMap((prev) => ({ ...prev, [id]: state }));
    if (currentIdx < visibleCards.length - 1) {
      setCurrentIdx((i) => i + 1);
      setFlipped(false);
    }
  };

  const exportDeck = (format) => {
    if (!cards.length) return;
    let blob;
    let filename;
    if (format === 'csv') {
      const esc = (s) => `"${String(s || '').replace(/"/g, '""')}"`;
      const rows = [
        ['Front', 'Back', 'Document', 'Page', 'Citation', 'Status'].join(','),
        ...cards.map((c) =>
          [
            esc(c.front),
            esc(c.back),
            esc(c.document_name),
            c.page_number || '',
            esc(c.citation_snippet),
            statusMap[c.id] || 'unreviewed',
          ].join(',')
        ),
      ];
      blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
      filename = 'knovi-flashcards.csv';
    } else {
      const payload = cards.map((c) => ({ ...c, study_status: statusMap[c.id] || 'unreviewed' }));
      blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      filename = 'knovi-flashcards.json';
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <div className="knovi-card w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden border border-[#D4B475]/35">
        {/* Header */}
        <div className="px-6 py-4 bg-[#0E131B] border-b border-white/10 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-lg bg-[#D4B475]/15 border border-[#D4B475]/40 flex items-center justify-center shrink-0">
              <Layers className="w-4 h-4 text-[#D4B475]" />
            </div>
            <div className="min-w-0">
              <h2 className="font-serif text-lg font-semibold text-[#F5F2EB] truncate">
                Study Flashcards
              </h2>
              <p className="text-[11px] text-[#A6ADB8] truncate">
                {docsUsed.length
                  ? `${docsUsed.length} document${docsUsed.length > 1 ? 's' : ''}: ${docsUsed.map((d) => d.name).join(', ')}`
                  : topic
                  ? `Topic: ${topic}`
                  : 'Grounded in your selected documents'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={cardCount}
              onChange={(e) => {
                const n = Number(e.target.value);
                setCardCount(n);
                loadFlashcards(n);
              }}
              className="knovi-input py-1 px-2 text-xs"
              aria-label="Flashcard count"
            >
              {[5, 10, 15, 20].map((n) => (
                <option key={n} value={n}>{n} cards</option>
              ))}
            </select>
            {cards.length > 0 && (
              <>
                <button
                  onClick={() => exportDeck('csv')}
                  className="knovi-btn-ghost py-1.5 px-2.5 text-xs inline-flex items-center gap-1"
                  title="Export as CSV"
                >
                  <Download className="w-3.5 h-3.5" /> CSV
                </button>
                <button
                  onClick={() => exportDeck('json')}
                  className="knovi-btn-ghost py-1.5 px-2.5 text-xs inline-flex items-center gap-1"
                  title="Export as JSON"
                >
                  <Download className="w-3.5 h-3.5" /> JSON
                </button>
              </>
            )}
            <button
              onClick={onClose}
              className="p-2 rounded-lg text-[#A6ADB8] hover:text-[#F5F2EB] hover:bg-white/5"
              aria-label="Close flashcards"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {loading ? (
            <div className="py-20 flex flex-col items-center justify-center gap-3 text-[#A6ADB8]">
              <Loader2 className="w-7 h-7 animate-spin text-[#D4B475]" />
              <p className="text-sm">Creating flashcards from your documents...</p>
            </div>
          ) : error ? (
            <div className="p-6 rounded-xl bg-[#D9534F]/10 border border-[#D9534F]/40 text-center space-y-3">
              <AlertCircle className="w-7 h-7 text-[#D9534F] mx-auto" />
              <p className="text-sm text-[#F5F2EB]">{error}</p>
              <button onClick={() => loadFlashcards(cardCount)} className="knovi-btn-ghost text-xs">
                Try Again
              </button>
            </div>
          ) : cards.length === 0 ? (
            <div className="py-16 text-center text-sm text-[#A6ADB8]">
              No flashcards could be generated from the selected content. Try selecting documents with more text.
            </div>
          ) : (
            <>
              {/* Progress & Filter Row */}
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-3">
                    <span className="text-[#2ECC71] font-medium">Known: {knownCount}</span>
                    <span className="text-[#E6A23C] font-medium">Review: {reviewCount}</span>
                    <span className="text-[#A6ADB8]">Progress: {progressPct}%</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => {
                        setReviewOnly((v) => !v);
                        setCurrentIdx(0);
                        setFlipped(false);
                      }}
                      disabled={reviewCount === 0 && !reviewOnly}
                      className={`px-2.5 py-1 rounded-md border text-[11px] transition-colors disabled:opacity-40 ${
                        reviewOnly
                          ? 'bg-[#E6A23C]/15 border-[#E6A23C]/50 text-[#E6A23C]'
                          : 'border-white/10 text-[#A6ADB8] hover:text-[#F5F2EB]'
                      }`}
                    >
                      {reviewOnly ? 'Showing Review Only' : `Review Queue (${reviewCount})`}
                    </button>
                    {genMode && (
                      <span className="text-[11px] text-[#A6ADB8] hidden sm:inline">
                        {genMode === 'ai' ? 'AI synthesized' : 'Source-extracted'}
                      </span>
                    )}
                  </div>
                </div>
                <div className="w-full h-1.5 bg-[#0E131B] rounded-full overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-[#D4B475] to-[#2ECC71] transition-all duration-300"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </div>

              {/* Active Flip Card */}
              {activeCard ? (
                <>
                  <button
                    type="button"
                    onClick={() => setFlipped((v) => !v)}
                    className={`w-full min-h-[250px] p-7 rounded-2xl border text-left transition-all flex flex-col justify-between cursor-pointer ${
                      flipped
                        ? 'bg-[#19202D] border-[#58B6B2]/55 shadow-[0_0_28px_rgba(88,182,178,0.12)]'
                        : 'bg-[#0E131B] border-[#D4B475]/40 hover:border-[#D4B475]/75'
                    }`}
                  >
                    <div className="flex items-center justify-between text-[11px] uppercase tracking-wider">
                      <span className={flipped ? 'text-[#58B6B2] font-semibold' : 'text-[#D4B475] font-semibold'}>
                        {flipped ? 'Answer' : 'Question / Prompt'}
                      </span>
                      <span className="text-[#A6ADB8]">
                        Card {currentIdx + 1} of {visibleCards.length} · Click or Space to flip
                      </span>
                    </div>

                    <div className="py-6 text-lg sm:text-xl leading-relaxed text-[#F5F2EB] font-medium">
                      {flipped ? activeCard.back : activeCard.front}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-white/10 text-xs text-[#A6ADB8]">
                      <span className="truncate">{activeCard.topic || activeCard.document_name}</span>
                      {statusMap[activeCard.id] && (
                        <span
                          className={`px-2 py-0.5 rounded-full border text-[10px] uppercase font-semibold ${
                            statusMap[activeCard.id] === 'known'
                              ? 'text-[#2ECC71] border-[#2ECC71]/40 bg-[#2ECC71]/10'
                              : 'text-[#E6A23C] border-[#E6A23C]/40 bg-[#E6A23C]/10'
                          }`}
                        >
                          {statusMap[activeCard.id] === 'known' ? 'Known' : 'Needs Review'}
                        </span>
                      )}
                    </div>
                  </button>

                  {/* Source Citation */}
                  <button
                    type="button"
                    onClick={() =>
                      setSourceModal({
                        documentId: activeCard.document_id,
                        targetPage: activeCard.page_number,
                        targetChunkId: activeCard.chunk_id,
                        highlightPassage: activeCard.citation_snippet,
                      })
                    }
                    className="w-full text-left knovi-subpanel p-3.5 hover:border-[#D4B475]/50 transition-colors space-y-1"
                  >
                    <div className="flex items-center justify-between text-[11px] text-[#58B6B2]">
                      <span className="flex items-center gap-1.5 font-medium truncate">
                        <FileText className="w-3.5 h-3.5 shrink-0" />
                        {activeCard.document_name}
                      </span>
                      <span className="shrink-0">
                        {activeCard.section || `Page ${activeCard.page_number}`}
                      </span>
                    </div>
                    <p className="text-xs text-[#A6ADB8] line-clamp-2">{activeCard.citation_snippet}</p>
                  </button>

                  {/* Controls */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => {
                          setCurrentIdx((i) => Math.max(0, i - 1));
                          setFlipped(false);
                        }}
                        disabled={currentIdx === 0}
                        className="knovi-btn-ghost py-2 px-3 inline-flex items-center gap-1 text-xs"
                      >
                        <ChevronLeft className="w-4 h-4" /> Prev
                      </button>
                      <button
                        onClick={() => {
                          setCurrentIdx((i) => Math.min(visibleCards.length - 1, i + 1));
                          setFlipped(false);
                        }}
                        disabled={currentIdx >= visibleCards.length - 1}
                        className="knovi-btn-ghost py-2 px-3 inline-flex items-center gap-1 text-xs"
                      >
                        Next <ChevronRight className="w-4 h-4" />
                      </button>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => markCard(activeCard.id, 'review')}
                        className="px-3.5 py-2 rounded-lg text-xs font-medium bg-[#E6A23C]/15 border border-[#E6A23C]/45 text-[#E6A23C] hover:bg-[#E6A23C]/25 inline-flex items-center gap-1.5"
                      >
                        <BookmarkCheck className="w-4 h-4" /> Needs Review
                      </button>
                      <button
                        onClick={() => markCard(activeCard.id, 'known')}
                        className="knovi-btn-save py-2 px-3.5 text-xs inline-flex items-center gap-1.5"
                      >
                        <CheckCircle2 className="w-4 h-4" /> Mark Known
                      </button>
                    </div>
                  </div>
                </>
              ) : (
                <div className="py-12 text-center space-y-3 text-sm text-[#A6ADB8]">
                  <p>No cards left in your review queue.</p>
                  <button
                    onClick={() => {
                      setReviewOnly(false);
                      setCurrentIdx(0);
                    }}
                    className="knovi-btn-ghost text-xs inline-flex items-center gap-1.5"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> View All Cards
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {sourceModal && (
        <DocumentSourceModal {...sourceModal} onClose={() => setSourceModal(null)} />
      )}
    </div>
  );
}
