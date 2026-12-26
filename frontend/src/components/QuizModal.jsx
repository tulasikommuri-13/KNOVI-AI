import React, { useEffect, useState } from 'react';
import {
  X,
  Loader2,
  ClipboardCheck,
  CheckCircle2,
  XCircle,
  RotateCcw,
  FileText,
  AlertCircle,
  Award,
} from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import DocumentSourceModal from './DocumentSourceModal';

function isAnswerCorrect(question, userAnswer) {
  if (!userAnswer || !question.correct_answer) return false;
  const u = String(userAnswer).trim().toLowerCase();
  const c = String(question.correct_answer).trim().toLowerCase();
  if (question.type === 'short_answer') {
    return u === c || (c.length >= 3 && u.includes(c)) || (u.length >= 3 && c.includes(u));
  }
  return u === c;
}

const TYPE_LABELS = {
  mcq: 'Multiple Choice',
  true_false: 'True / False',
  short_answer: 'Short Answer',
};

export default function QuizModal({
  documentIds = [],
  topic = null,
  questionCount = 10,
  onClose,
}) {
  const [questions, setQuestions] = useState([]);
  const [docsUsed, setDocsUsed] = useState([]);
  const [genMode, setGenMode] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [answers, setAnswers] = useState({});
  const [submitted, setSubmitted] = useState(false);
  const [countSetting, setCountSetting] = useState(questionCount);
  const [sourceModal, setSourceModal] = useState(null);

  const loadQuiz = async (requested = countSetting) => {
    setLoading(true);
    setError('');
    setAnswers({});
    setSubmitted(false);
    try {
      const res = await api.post('/api/study/quiz', {
        document_ids: documentIds,
        topic: topic || null,
        question_count: requested,
      });
      setQuestions(res.data.questions || []);
      setDocsUsed(res.data.documents || []);
      setGenMode(res.data.generation_mode || '');
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not generate a quiz from the selected documents.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadQuiz(questionCount);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(documentIds), topic]);

  const score = submitted
    ? questions.reduce((acc, q) => acc + (isAnswerCorrect(q, answers[q.id]) ? 1 : 0), 0)
    : 0;
  const pct = questions.length ? Math.round((score / questions.length) * 100) : 0;
  const incorrectQuestions = submitted
    ? questions.filter((q) => !isAnswerCorrect(q, answers[q.id]))
    : [];

  const handleRetryIncorrect = () => {
    setQuestions(incorrectQuestions);
    setAnswers({});
    setSubmitted(false);
  };

  const answeredCount = questions.filter((q) => String(answers[q.id] || '').trim()).length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <div className="knovi-card w-full max-w-4xl max-h-[90vh] flex flex-col overflow-hidden border border-[#58B6B2]/35">
        {/* Header */}
        <div className="px-6 py-4 bg-[#0E131B] border-b border-white/10 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-lg bg-[#58B6B2]/15 border border-[#58B6B2]/40 flex items-center justify-center shrink-0">
              <ClipboardCheck className="w-4 h-4 text-[#58B6B2]" />
            </div>
            <div className="min-w-0">
              <h2 className="font-serif text-lg font-semibold text-[#F5F2EB] truncate">
                Knowledge Quiz
              </h2>
              <p className="text-[11px] text-[#A6ADB8] truncate">
                {docsUsed.length
                  ? `${docsUsed.length} document${docsUsed.length > 1 ? 's' : ''}: ${docsUsed.map((d) => d.name).join(', ')}`
                  : 'Grounded in your selected documents'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={countSetting}
              onChange={(e) => {
                const n = Number(e.target.value);
                setCountSetting(n);
                loadQuiz(n);
              }}
              className="knovi-input py-1 px-2 text-xs"
              aria-label="Quiz question count"
            >
              {[5, 10, 15].map((n) => (
                <option key={n} value={n}>{n} questions</option>
              ))}
            </select>
            <button
              onClick={onClose}
              className="p-2 rounded-lg text-[#A6ADB8] hover:text-[#F5F2EB] hover:bg-white/5"
              aria-label="Close quiz"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {loading ? (
            <div className="py-20 flex flex-col items-center justify-center gap-3 text-[#A6ADB8]">
              <Loader2 className="w-7 h-7 animate-spin text-[#58B6B2]" />
              <p className="text-sm">Generating quiz questions from your documents...</p>
            </div>
          ) : error ? (
            <div className="p-6 rounded-xl bg-[#D9534F]/10 border border-[#D9534F]/40 text-center space-y-3">
              <AlertCircle className="w-7 h-7 text-[#D9534F] mx-auto" />
              <p className="text-sm text-[#F5F2EB]">{error}</p>
              <button onClick={() => loadQuiz(countSetting)} className="knovi-btn-ghost text-xs">
                Try Again
              </button>
            </div>
          ) : questions.length === 0 ? (
            <div className="py-16 text-center text-sm text-[#A6ADB8]">
              No quiz questions could be generated. Try selecting documents with more text.
            </div>
          ) : (
            <>
              {/* Score Banner after submission */}
              {submitted && (
                <div className="p-5 rounded-xl bg-[#19202D] border border-[#D4B475]/45 flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <div className="w-12 h-12 rounded-xl bg-[#D4B475]/15 border border-[#D4B475]/40 flex items-center justify-center">
                      <Award className="w-6 h-6 text-[#D4B475]" />
                    </div>
                    <div>
                      <div className="text-lg font-semibold text-[#F5F2EB]">
                        Score: {score} / {questions.length} ({pct}%)
                      </div>
                      <div className="text-xs text-[#A6ADB8]">
                        {incorrectQuestions.length === 0
                          ? 'Perfect score! Every answer matched the source.'
                          : `${incorrectQuestions.length} question${incorrectQuestions.length > 1 ? 's' : ''} need review.`}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {incorrectQuestions.length > 0 && (
                      <button
                        onClick={handleRetryIncorrect}
                        className="knovi-btn-merge text-xs inline-flex items-center gap-1.5"
                      >
                        <RotateCcw className="w-3.5 h-3.5 text-[#D4B475]" />
                        Retry Incorrect ({incorrectQuestions.length})
                      </button>
                    )}
                    <button
                      onClick={() => loadQuiz(countSetting)}
                      className="knovi-btn-ghost text-xs inline-flex items-center gap-1.5"
                    >
                      New Quiz
                    </button>
                  </div>
                </div>
              )}

              {/* Question Cards */}
              <div className="space-y-4">
                {questions.map((q, idx) => {
                  const userAns = answers[q.id] || '';
                  const correct = submitted && isAnswerCorrect(q, userAns);
                  const wrong = submitted && !correct;
                  return (
                    <div
                      key={q.id}
                      className={`p-5 rounded-xl border transition-all space-y-3 ${
                        correct
                          ? 'bg-[#2ECC71]/[0.06] border-[#2ECC71]/45'
                          : wrong
                          ? 'bg-[#D9534F]/[0.06] border-[#D9534F]/45'
                          : 'bg-[#0E131B] border-white/10'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span className="text-[#D4B475] font-semibold uppercase tracking-wider">
                          Q{idx + 1} · {TYPE_LABELS[q.type] || q.type}
                        </span>
                        {submitted && (
                          <span className={`inline-flex items-center gap-1 font-semibold ${correct ? 'text-[#2ECC71]' : 'text-[#D9534F]'}`}>
                            {correct ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                            {correct ? 'Correct' : 'Incorrect'}
                          </span>
                        )}
                      </div>

                      <p className="text-sm text-[#F5F2EB] leading-relaxed font-medium">
                        {q.question}
                      </p>

                      {q.type === 'short_answer' ? (
                        <input
                          type="text"
                          disabled={submitted}
                          value={userAns}
                          onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                          placeholder="Type your answer..."
                          className="knovi-input w-full"
                        />
                      ) : (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {(q.options || []).map((opt) => {
                            const selected = userAns === opt;
                            const isCorrectOpt = submitted && opt.toLowerCase() === q.correct_answer.toLowerCase();
                            return (
                              <button
                                key={opt}
                                type="button"
                                disabled={submitted}
                                onClick={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                                className={`text-left px-3.5 py-2.5 rounded-lg border text-xs transition-all ${
                                  isCorrectOpt
                                    ? 'bg-[#2ECC71]/15 border-[#2ECC71]/60 text-[#F5F2EB] font-medium'
                                    : selected && wrong
                                    ? 'bg-[#D9534F]/15 border-[#D9534F]/60 text-[#F5F2EB]'
                                    : selected
                                    ? 'bg-[#D4B475]/15 border-[#D4B475] text-[#F5F2EB] font-medium'
                                    : 'bg-[#131822] border-white/10 text-[#A6ADB8] hover:text-[#F5F2EB] hover:border-white/25'
                                }`}
                              >
                                {opt}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {/* Explanation & Source after submit */}
                      {submitted && (
                        <div className="pt-3 border-t border-white/10 space-y-2 text-xs">
                          <div className="text-[#F5F2EB]">
                            <span className="text-[#A6ADB8]">Correct answer:</span>{' '}
                            <strong className="text-[#2ECC71]">{q.correct_answer}</strong>
                          </div>
                          {q.explanation && (
                            <p className="text-[#A6ADB8] leading-relaxed">{q.explanation}</p>
                          )}
                          {q.citation && (
                            <button
                              type="button"
                              onClick={() =>
                                setSourceModal({
                                  documentId: q.citation.document_id,
                                  targetPage: q.citation.page_number,
                                  targetChunkId: q.citation.chunk_id,
                                  highlightPassage: q.citation.snippet,
                                })
                              }
                              className="inline-flex items-center gap-1.5 text-[#58B6B2] hover:text-[#D4B475] transition-colors"
                            >
                              <FileText className="w-3.5 h-3.5" />
                              Source: {q.citation.document_name} · {q.citation.section || `Page ${q.citation.page_number}`}
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {/* Submit Bar */}
              {!submitted && (
                <div className="sticky bottom-0 bg-[#131822]/95 backdrop-blur border-t border-white/10 -mx-6 -mb-6 px-6 py-4 flex flex-wrap items-center justify-between gap-3">
                  <span className="text-xs text-[#A6ADB8]">
                    Answered {answeredCount} of {questions.length}
                    {genMode && ` · ${genMode === 'ai' ? 'AI generated' : 'Source-extracted'}`}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSubmitted(true)}
                    disabled={answeredCount === 0}
                    className="knovi-btn-save px-5 py-2 text-sm"
                  >
                    Submit Quiz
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
