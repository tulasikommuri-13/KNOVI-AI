import React, { useEffect, useRef, useState } from 'react';
import { Pause, Play, RotateCcw, Square, Volume2, Loader2 } from 'lucide-react';
import api, { API_BASE_URL } from '../services/api';
import { stripMarkdown } from '../utils/formatters';

/**
 * Reusable audio playback button supporting backend edge-tts MP3 cache
 * with seamless browser Web Speech API fallback (play, pause, resume, stop, replay).
 */
export default function AudioControls({ text, language = 'en', sourceId = null, compact = false }) {
  const [state, setState] = useState('idle'); // idle | loading | playing | paused
  const [mode, setMode] = useState(null); // server | browser
  const [notice, setNotice] = useState('');
  const audioRef = useRef(null);
  const utterRef = useRef(null);

  const stopAll = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setState('idle');
  };

  useEffect(() => () => stopAll(), []);

  const speakBrowser = (cleanText) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      setNotice('Speech synthesis is not supported in this browser.');
      setState('idle');
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(cleanText);
    utter.lang = language === 'te' ? 'te-IN' : 'en-US';
    utter.rate = 0.98;
    utter.onstart = () => setState('playing');
    utter.onend = () => setState('idle');
    utter.onerror = () => {
      setNotice('Browser speech playback failed for this voice/language.');
      setState('idle');
    };
    utterRef.current = utter;
    setMode('browser');
    window.speechSynthesis.speak(utter);
  };

  const handlePlay = async () => {
    const cleanText = stripMarkdown(text);
    if (!cleanText) return;
    setNotice('');

    // Resume if paused
    if (state === 'paused') {
      if (mode === 'server' && audioRef.current) {
        await audioRef.current.play();
        setState('playing');
        return;
      }
      if (mode === 'browser' && window.speechSynthesis) {
        window.speechSynthesis.resume();
        setState('playing');
        return;
      }
    }

    setState('loading');
    try {
      const res = await api.post('/audio/synthesize', {
        text: cleanText.slice(0, 4000),
        language,
        source_id: sourceId,
      });
      if (res.data?.available && res.data?.url) {
        const token = localStorage.getItem('knovi_token');
        const audioResp = await fetch(`${API_BASE_URL}${res.data.url}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (!audioResp.ok) throw new Error('Audio stream failed');
        const blob = await audioResp.blob();
        const url = URL.createObjectURL(blob);
        if (!audioRef.current) audioRef.current = new Audio();
        audioRef.current.src = url;
        audioRef.current.onended = () => setState('idle');
        setMode('server');
        await audioRef.current.play();
        setState('playing');
        return;
      }
    } catch {
      // Fallback transparently to browser TTS
    }
    speakBrowser(cleanText);
  };

  const handlePause = () => {
    if (mode === 'server' && audioRef.current) {
      audioRef.current.pause();
      setState('paused');
    } else if (mode === 'browser' && window.speechSynthesis) {
      window.speechSynthesis.pause();
      setState('paused');
    }
  };

  const handleReplay = () => {
    stopAll();
    setTimeout(() => handlePlay(), 60);
  };

  return (
    <div className="inline-flex flex-wrap items-center gap-1.5">
      {state === 'idle' && (
        <button
          type="button"
          onClick={handlePlay}
          className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-md border border-white/10 text-[#A6ADB8] hover:text-[#D4B475] hover:border-[#D4B475]/40 transition-colors"
          title="Listen to audio"
        >
          <Volume2 className="w-3.5 h-3.5" />
          {!compact && <span>Listen</span>}
        </button>
      )}
      {state === 'loading' && (
        <span className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-md border border-[#58B6B2]/30 text-[#58B6B2]">
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
          {!compact && <span>Preparing...</span>}
        </span>
      )}
      {(state === 'playing' || state === 'paused') && (
        <div className="inline-flex items-center gap-1 bg-[#0E131B] border border-[#D4B475]/35 rounded-md px-1.5 py-0.5">
          {state === 'playing' ? (
            <button onClick={handlePause} className="p-1 text-[#D4B475] hover:text-[#F5F2EB]" title="Pause">
              <Pause className="w-3.5 h-3.5" />
            </button>
          ) : (
            <button onClick={handlePlay} className="p-1 text-[#2ECC71] hover:text-[#F5F2EB]" title="Resume">
              <Play className="w-3.5 h-3.5" />
            </button>
          )}
          <button onClick={stopAll} className="p-1 text-[#D9534F] hover:text-[#F5F2EB]" title="Stop">
            <Square className="w-3.5 h-3.5" />
          </button>
          <button onClick={handleReplay} className="p-1 text-[#A6ADB8] hover:text-[#F5F2EB]" title="Replay">
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {notice && <span className="text-[11px] text-[#E6A23C]">{notice}</span>}
    </div>
  );
}
