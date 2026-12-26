import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { User, ShieldCheck, Sliders, LogOut, Save, Loader2 } from 'lucide-react';
import api, { extractErrorMessage } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { formatDate } from '../utils/formatters';

const PREFS_KEY = 'knovi_user_prefs';

function loadPrefs() {
  try {
    const raw = localStorage.getItem(PREFS_KEY);
    return raw ? JSON.parse(raw) : { defaultVoiceLang: 'en', defaultGraphLayout: 'radial' };
  } catch {
    return { defaultVoiceLang: 'en', defaultGraphLayout: 'radial' };
  }
}

export default function SettingsPage() {
  const { user, setUser, logout } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [prefMessage, setPrefMessage] = useState('');
  const [stats, setStats] = useState(null);
  const [prefs, setPrefs] = useState(loadPrefs);

  useEffect(() => {
    api
      .get('/dashboard/stats')
      .then((res) => setStats(res.data.totals))
      .catch(() => {});
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMessage('');
    try {
      const res = await api.put('/auth/me', { full_name: fullName.trim() });
      setUser(res.data);
      localStorage.setItem('knovi_user', JSON.stringify(res.data));
      setMessage('Profile updated successfully.');
    } catch (err) {
      setMessage(extractErrorMessage(err, 'Failed to update profile.'));
    } finally {
      setSaving(false);
    }
  };

  const handleSavePrefs = (next) => {
    setPrefs(next);
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify(next));
      setPrefMessage('Preferences saved.');
      setTimeout(() => setPrefMessage(''), 2000);
    } catch {
      // ignore storage quota errors
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="font-serif text-3xl font-semibold text-[#F5F2EB]">Profile & Settings</h1>
        <p className="text-sm text-[#A6ADB8] mt-1">
          Manage your account details, workspace overview, and personal study preferences.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Account Details */}
        <form onSubmit={handleSave} className="knovi-card p-6 space-y-4">
          <div className="flex items-center gap-2 text-base font-semibold text-[#F5F2EB]">
            <User className="w-4 h-4 text-[#D4B475]" />
            Account Information
          </div>
          <div>
            <label className="block text-xs text-[#A6ADB8] mb-1.5">Full Name</label>
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="knovi-input w-full"
            />
          </div>
          <div>
            <label className="block text-xs text-[#A6ADB8] mb-1.5">Email Address</label>
            <input value={user?.email || ''} disabled className="knovi-input w-full opacity-60 cursor-not-allowed" />
          </div>
          <div className="text-xs text-[#A6ADB8]">
            Member since: <span className="text-[#F5F2EB]">{formatDate(user?.created_at)}</span>
          </div>
          {message && <div className="text-xs text-[#2ECC71]">{message}</div>}
          <div className="flex items-center justify-between pt-2">
            <button type="submit" disabled={saving} className="knovi-btn-save inline-flex items-center gap-2">
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              Save Changes
            </button>
            <button type="button" onClick={handleLogout} className="knovi-btn-danger inline-flex items-center gap-1.5">
              <LogOut className="w-4 h-4" /> Logout
            </button>
          </div>
        </form>

        {/* Workspace Overview */}
        <div className="knovi-card p-6 space-y-4">
          <div className="flex items-center gap-2 text-base font-semibold text-[#F5F2EB]">
            <ShieldCheck className="w-4 h-4 text-[#58B6B2]" />
            Workspace Overview
          </div>
          <div className="grid grid-cols-2 gap-3">
            {[
              ['Documents', stats?.documents ?? 0],
              ['Relationships', stats?.relationships ?? 0],
              ['Connected Concepts', stats?.connected_concepts ?? 0],
              ['Conversations', stats?.conversations ?? 0],
              ['Saved Summaries', stats?.summaries ?? 0],
            ].map(([label, val]) => (
              <div key={label} className="knovi-subpanel p-3.5">
                <div className="text-[11px] uppercase text-[#A6ADB8]">{label}</div>
                <div className="text-2xl font-semibold text-[#F5F2EB] mt-1">{val}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* User Preferences */}
      <div className="knovi-card p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-base font-semibold text-[#F5F2EB]">
            <Sliders className="w-4 h-4 text-[#D4B475]" />
            User Preferences
          </div>
          {prefMessage && <span className="text-xs text-[#2ECC71]">{prefMessage}</span>}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-[#A6ADB8] mb-1.5">Default Voice Language</label>
            <select
              value={prefs.defaultVoiceLang}
              onChange={(e) => handleSavePrefs({ ...prefs, defaultVoiceLang: e.target.value })}
              className="knovi-input w-full"
            >
              <option value="en">English (EN)</option>
              <option value="te">Telugu (TE)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-[#A6ADB8] mb-1.5">Default Graph Layout</label>
            <select
              value={prefs.defaultGraphLayout}
              onChange={(e) => handleSavePrefs({ ...prefs, defaultGraphLayout: e.target.value })}
              className="knovi-input w-full"
            >
              <option value="radial">Smart Radial Clustering</option>
              <option value="grouped">Grouped by Category</option>
              <option value="grid">Structured Grid</option>
            </select>
          </div>
        </div>
      </div>
    </div>
  );
}
