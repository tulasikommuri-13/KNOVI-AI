import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Network, Sparkles, ShieldCheck, Loader2, ArrowRight } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { extractErrorMessage } from '../services/api';

export default function LoginPage() {
  const [mode, setMode] = useState('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email.trim(), password);
      } else {
        await register(fullName.trim(), email.trim(), password);
      }
      navigate('/', { replace: true });
    } catch (err) {
      setError(extractErrorMessage(err, 'Authentication failed.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0C0F14] flex flex-col lg:flex-row">
      {/* Left Hero Panel */}
      <div className="hidden lg:flex lg:w-1/2 flex-col justify-between p-12 bg-[#0A0D12] border-r border-white/10 relative overflow-hidden">
        <div
          className="absolute inset-0 pointer-events-none opacity-40"
          style={{
            background:
              'radial-gradient(circle at 25% 30%, rgba(212,180,117,0.16), transparent 45%), radial-gradient(circle at 80% 75%, rgba(88,182,178,0.14), transparent 45%)',
          }}
        />
        <div className="relative z-10 flex items-center gap-3">
          <img src="/logo.png" alt="KNOVI-AI" className="w-14 h-14 object-contain rounded-xl" />
          <div>
            <div className="font-serif text-xl font-semibold text-[#F5F2EB]">
              KNOVI<span className="text-[#D4B475]">-AI</span>
            </div>
            <div className="text-xs text-[#A6ADB8] tracking-widest uppercase">
              Personal Knowledge Graph
            </div>
          </div>
        </div>

        <div className="relative z-10 max-w-lg space-y-6">
          <h1 className="font-serif text-4xl xl:text-5xl font-semibold leading-tight text-[#F5F2EB]">
            Your Knowledge. <br />
            <span className="text-[#D4B475]">Connected.</span> Intelligent.
          </h1>
          <p className="text-[#A6ADB8] text-base leading-relaxed">
            Transform scattered PDFs, research papers, presentations, and notes into an
            interconnected, source-traceable knowledge graph backed by semantic search and
            a citation-grounded AI assistant.
          </p>
          <div className="grid grid-cols-2 gap-4 pt-2">
            <div className="p-4 rounded-xl bg-[#131822]/90 border border-white/10">
              <Sparkles className="w-5 h-5 text-[#58B6B2] mb-2" />
              <div className="text-sm font-medium text-[#F5F2EB]">Source Traceable</div>
              <div className="text-xs text-[#A6ADB8] mt-1">
                Every node & citation links directly to the supporting passage.
              </div>
            </div>
            <div className="p-4 rounded-xl bg-[#131822]/90 border border-white/10">
              <ShieldCheck className="w-5 h-5 text-[#D4B475] mb-2" />
              <div className="text-sm font-medium text-[#F5F2EB]">Private & Isolated</div>
              <div className="text-xs text-[#A6ADB8] mt-1">
                Strict per-user isolation across documents, graphs & chats.
              </div>
            </div>
          </div>
        </div>

        <div className="relative z-10 text-xs text-[#A6ADB8]">
          Supports PDF · DOCX · PPTX · TXT · MD · Voice Input (EN / TE)
        </div>
      </div>

      {/* Right Auth Form */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md space-y-6">
          <div className="lg:hidden flex items-center justify-center gap-2.5 mb-2">
            <img src="/logo.png" alt="KNOVI-AI" className="w-12 h-12 object-contain rounded-lg" />
            <span className="font-serif text-xl font-semibold">
              KNOVI<span className="text-[#D4B475]">-AI</span>
            </span>
          </div>

          <div className="knovi-card p-8 space-y-6">
            <div>
              <h2 className="font-serif text-2xl font-semibold text-[#F5F2EB]">
                {mode === 'login' ? 'Welcome back' : 'Create your workspace'}
              </h2>
              <p className="text-sm text-[#A6ADB8] mt-1">
                {mode === 'login'
                  ? 'Sign in to explore your personal knowledge graph.'
                  : 'Register to start uploading documents and building connections.'}
              </p>
            </div>

            {/* Mode Toggle */}
            <div className="grid grid-cols-2 gap-1 p-1 bg-[#0E131B] rounded-lg border border-white/10">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
                className={`py-2 text-sm rounded-md transition-all ${
                  mode === 'login'
                    ? 'bg-[#19202D] text-[#F5F2EB] font-semibold border border-[#D4B475]/40'
                    : 'text-[#A6ADB8] hover:text-[#F5F2EB]'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
                className={`py-2 text-sm rounded-md transition-all ${
                  mode === 'register'
                    ? 'bg-[#19202D] text-[#F5F2EB] font-semibold border border-[#D4B475]/40'
                    : 'text-[#A6ADB8] hover:text-[#F5F2EB]'
                }`}
              >
                Register
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div>
                  <label className="block text-xs font-medium text-[#A6ADB8] mb-1.5">
                    Full Name
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Ananya Rao"
                    className="knovi-input w-full"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-[#A6ADB8] mb-1.5">
                  Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@university.edu"
                  className="knovi-input w-full"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#A6ADB8] mb-1.5">
                  Password
                </label>
                <input
                  type="password"
                  required
                  minLength={mode === 'register' ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter password'}
                  className="knovi-input w-full"
                />
              </div>

              {error && (
                <div className="p-3 rounded-lg bg-[#D9534F]/10 border border-[#D9534F]/40 text-xs text-[#F5F2EB]">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="knovi-btn-gold w-full py-2.5 flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    {mode === 'login' ? 'Signing in...' : 'Creating account...'}
                  </>
                ) : (
                  <>
                    {mode === 'login' ? 'Sign In' : 'Create Account'}
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
