import React, { useEffect, useRef, useState } from 'react';
import {
  Send,
  Mic,
  MicOff,
  Plus,
  Trash2,
  Loader2,
  FileText,
  MessageSquareText,
} from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import AudioControls from '../components/AudioControls';
import DocumentSourceModal from '../components/DocumentSourceModal';
import { formatDate } from '../utils/formatters';

export default function AssistantPage() {
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [language, setLanguage] = useState('en');
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState('');
  const [sourceModal, setSourceModal] = useState(null);
  const recognitionRef = useRef(null);
  const endRef = useRef(null);

  const loadConversations = async () => {
    try {
      const res = await api.get('/chat/history');
      setConversations(res.data.conversations || []);
    } catch {
      // ignore initial history errors
    }
  };

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const openConversation = async (id) => {
    setActiveConvId(id);
    setError('');
    try {
      const res = await api.get(`/chat/${id}`);
      setMessages(res.data.messages || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not load conversation.'));
    }
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setError('');
  };

  const deleteConversation = async (id, e) => {
    e.stopPropagation();
    if (!window.confirm('Delete this conversation?')) return;
    try {
      await api.delete(`/chat/${id}`);
      if (activeConvId === id) startNewChat();
      await loadConversations();
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not delete conversation.'));
    }
  };

  const sendMessage = async () => {
    const text = input.trim();
    if (!text || sending) return;
    setInput('');
    setSending(true);
    setError('');

    const optimisticUser = {
      id: `tmp-${Date.now()}`,
      role: 'user',
      content: text,
      citations: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const endpoint = activeConvId ? `/chat/${activeConvId}/messages` : '/chat';
      const res = await api.post(endpoint, {
        message: text,
        conversation_id: activeConvId || undefined,
      });
      setActiveConvId(res.data.conversation_id);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id),
        res.data.user_message,
        res.data.assistant_message,
      ]);
      await loadConversations();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to get AI response.'));
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id));
    } finally {
      setSending(false);
    }
  };

  const toggleVoice = () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError('Voice input requires a browser supporting Web Speech API (Chrome or Edge).');
      return;
    }

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const rec = new SpeechRec();
    rec.lang = language === 'te' ? 'te-IN' : 'en-US';
    rec.interimResults = true;
    rec.continuous = false;
    let finalTranscript = input ? `${input.trim()} ` : '';

    rec.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalTranscript += transcript + ' ';
        else interim += transcript;
      }
      setInput((finalTranscript + interim).trimStart());
    };
    rec.onerror = (e) => {
      setError(`Voice recognition error (${e.error}). You can type or retry.`);
      setListening(false);
    };
    rec.onend = () => setListening(false);

    recognitionRef.current = rec;
    setError('');
    setListening(true);
    rec.start();
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-5 h-[calc(100vh-120px)] min-h-[600px]">
      {/* Conversation Sidebar */}
      <div className="knovi-card p-4 flex flex-col gap-3 overflow-hidden">
        <button onClick={startNewChat} className="knovi-btn-gold w-full inline-flex items-center justify-center gap-2 text-xs">
          <Plus className="w-4 h-4" /> New Conversation
        </button>
        <div className="text-[11px] uppercase tracking-wider text-[#A6ADB8] px-1">History</div>
        <div className="flex-1 overflow-y-auto space-y-1.5 pr-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-[#A6ADB8] px-1">No conversations yet.</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => openConversation(c.id)}
                className={`group p-2.5 rounded-lg cursor-pointer flex items-start justify-between gap-2 border transition-colors ${
                  activeConvId === c.id
                    ? 'bg-[#D4B475]/10 border-[#D4B475]/45 text-[#F5F2EB]'
                    : 'bg-[#19202D] border-transparent hover:border-white/15 text-[#A6ADB8]'
                }`}
              >
                <div className="min-w-0">
                  <div className="text-xs font-medium truncate text-[#F5F2EB]">{c.title}</div>
                  <div className="text-[10px] text-[#A6ADB8] mt-0.5">{formatDate(c.updated_at)}</div>
                </div>
                <button
                  onClick={(e) => deleteConversation(c.id, e)}
                  className="opacity-60 group-hover:opacity-100 text-[#A6ADB8] hover:text-[#D9534F]"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Chat Workspace */}
      <div className="lg:col-span-3 knovi-card flex flex-col overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/10 flex flex-wrap items-center justify-between gap-2 bg-[#0E131B]">
          <div className="flex items-center gap-2.5">
            <MessageSquareText className="w-5 h-5 text-[#58B6B2]" />
            <div>
              <h2 className="text-sm font-semibold text-[#F5F2EB]">RAG Knowledge Assistant</h2>
              <p className="text-[11px] text-[#A6ADB8]">
                Answers strictly grounded in your uploaded documents with clickable citations.
              </p>
            </div>
          </div>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="knovi-input py-1 px-2.5 text-xs"
            title="Voice language"
          >
            <option value="en">Voice: English (EN)</option>
            <option value="te">Voice: Telugu (TE)</option>
          </select>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.length === 0 && (
            <div className="h-full flex flex-col items-center justify-center text-center space-y-4 py-12">
              <div className="w-12 h-12 rounded-2xl bg-[#19202D] border border-[#58B6B2]/40 flex items-center justify-center">
                <MessageSquareText className="w-6 h-6 text-[#58B6B2]" />
              </div>
              <div>
                <h3 className="font-serif text-xl text-[#F5F2EB]">Ask across your knowledge</h3>
                <p className="text-xs text-[#A6ADB8] mt-1 max-w-md">
                  Ask questions, compare concepts across documents, or tap the microphone to speak in English or Telugu.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2 max-w-xl">
                {[
                  'Summarize the key concepts across my documents',
                  'What technologies are mentioned most often?',
                  'Compare the main ideas across uploaded files',
                ].map((q) => (
                  <button
                    key={q}
                    onClick={() => setInput(q)}
                    className="text-xs px-3 py-1.5 rounded-full bg-[#19202D] border border-white/10 text-[#A6ADB8] hover:text-[#F5F2EB] hover:border-[#D4B475]/40"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) =>
            m.role === 'user' ? (
              <div key={m.id} className="flex justify-end">
                <div className="max-w-[80%] rounded-2xl rounded-tr-sm px-4 py-3 bg-[#19202D] border border-white/10 text-sm text-[#F5F2EB] whitespace-pre-wrap">
                  {m.content}
                </div>
              </div>
            ) : (
              <div key={m.id} className="flex justify-start">
                <div className="w-full max-w-[90%] rounded-xl bg-[#131822] border border-white/10 border-l-4 border-l-[#58B6B2] p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] uppercase tracking-wider text-[#58B6B2] font-semibold">
                      KNOVI-AI {m.provider ? `· ${m.provider}` : ''}
                    </span>
                    <AudioControls text={m.content} language={language} sourceId={m.id} />
                  </div>
                  <div className="text-sm text-[#F5F2EB]/95 leading-relaxed whitespace-pre-wrap">
                    {m.content}
                  </div>
                  {(m.citations || []).length > 0 && (
                    <div className="pt-2 border-t border-white/10 space-y-2">
                      <div className="text-[11px] uppercase tracking-wider text-[#A6ADB8]">
                        Verified Citations ({m.citations.length})
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {m.citations.map((c) => (
                          <button
                            key={c.chunk_id}
                            onClick={() =>
                              setSourceModal({
                                documentId: c.document_id,
                                targetPage: c.page_number,
                                targetChunkId: c.chunk_id,
                                highlightPassage: c.passage,
                              })
                            }
                            className="text-left p-2.5 rounded-lg bg-[#0E131B] border border-white/10 hover:border-[#D4B475]/50 transition-colors"
                          >
                            <div className="flex items-center justify-between text-[11px] text-[#D4B475] gap-2">
                              <span className="flex items-center gap-1 truncate font-medium">
                                <FileText className="w-3 h-3 shrink-0" />
                                [{c.index}] {c.document_name}
                              </span>
                              <span className="text-[#58B6B2] shrink-0">
                                p.{c.page_number} · {Math.round((c.score || 0) * 100)}%
                              </span>
                            </div>
                            <p className="text-[11px] text-[#A6ADB8] mt-1 line-clamp-2">{c.passage}</p>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )
          )}

          {sending && (
            <div className="flex items-center gap-2 text-xs text-[#58B6B2] pl-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              Retrieving supporting passages and composing response...
            </div>
          )}
          <div ref={endRef} />
        </div>

        {error && (
          <div className="mx-5 mb-2 px-3 py-2 rounded-lg bg-[#D9534F]/10 border border-[#D9534F]/40 text-xs text-[#F5F2EB]">
            {error}
          </div>
        )}

        {/* Composer */}
        <div className="p-4 border-t border-white/10 bg-[#0E131B] flex items-end gap-2.5">
          <button
            type="button"
            onClick={toggleVoice}
            className={`p-2.5 rounded-lg border transition-all shrink-0 ${
              listening
                ? 'bg-[#D9534F]/20 border-[#D9534F] text-[#D9534F] animate-pulse'
                : 'bg-[#19202D] border-white/10 text-[#A6ADB8] hover:text-[#D4B475]'
            }`}
            title={listening ? 'Stop recording' : 'Voice input (EN/TE)'}
          >
            {listening ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
          </button>
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              listening
                ? 'Listening... transcript appears here (editable)'
                : 'Ask a question (Enter to send, Shift+Enter for new line)...'
            }
            className="knovi-input flex-1 resize-none max-h-32"
          />
          <button
            type="button"
            disabled={sending || !input.trim()}
            onClick={sendMessage}
            className="knovi-btn-save p-2.5 shrink-0"
            title="Send message"
          >
            <Send className="w-5 h-5" />
          </button>
        </div>
      </div>

      {sourceModal && (
        <DocumentSourceModal {...sourceModal} onClose={() => setSourceModal(null)} />
      )}
    </div>
  );
}
