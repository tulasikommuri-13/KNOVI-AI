import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  FileUp,
  Network,
  Search,
  MessageSquareText,
  Sparkles,
  Settings,
  LogOut,
  Menu,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/documents', label: 'Documents', icon: FileUp },
  { to: '/graph', label: 'Knowledge Graph', icon: Network },
  { to: '/search', label: 'Semantic Search', icon: Search },
  { to: '/assistant', label: 'AI Assistant', icon: MessageSquareText },
  { to: '/insights', label: 'Insights', icon: Sparkles },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function AppLayout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-[#0C0F14] text-[#F5F2EB] flex flex-col">
      {/* Top Luxury Navigation Bar */}
      <header className="sticky top-0 z-40 h-16 bg-[#0C0F14]/95 backdrop-blur-md border-b border-white/10">
        <div className="max-w-[1600px] mx-auto h-full px-4 sm:px-6 flex items-center justify-between gap-4">
          {/* Brand */}
          <NavLink to="/" className="flex items-center gap-2.5 shrink-0">
            <img src="/logo.png" alt="KNOVI-AI" className="w-10 h-10 object-contain rounded-lg" />
            <div className="leading-tight">
              <div className="font-serif font-semibold tracking-wide text-[#F5F2EB] text-base">
                KNOVI<span className="text-[#D4B475]">-AI</span>
              </div>
              <div className="text-[10px] text-[#A6ADB8] tracking-widest uppercase hidden sm:block">
                Knowledge Graph
              </div>
            </div>
          </NavLink>

          {/* Desktop Navigation */}
          <nav className="hidden lg:flex items-center gap-1 h-full">
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `relative h-full px-3.5 flex items-center gap-2 text-sm transition-colors ${
                    isActive
                      ? 'text-[#F5F2EB] font-semibold bg-[#D4B475]/[0.06]'
                      : 'text-[#A6ADB8] hover:text-[#F5F2EB]'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon className={`w-4 h-4 ${isActive ? 'text-[#D4B475]' : ''}`} />
                    <span>{label}</span>
                    {isActive && (
                      <span className="absolute bottom-0 left-2 right-2 h-[2px] bg-[#D4B475] rounded-full" />
                    )}
                  </>
                )}
              </NavLink>
            ))}
          </nav>

          {/* User info & actions */}
          <div className="flex items-center gap-3 shrink-0">
            <NavLink
              to="/settings"
              className="hidden md:flex flex-col items-end leading-tight px-2.5 py-1.5 rounded-lg hover:bg-white/[0.05] transition-colors group"
              title="Open Profile & Settings"
            >
              <span className="text-xs font-medium text-[#F5F2EB] group-hover:text-[#D4B475] transition-colors">
                {user?.full_name}
              </span>
              <span className="text-[11px] text-[#A6ADB8]">{user?.email}</span>
            </NavLink>
            <button
              onClick={handleLogout}
              className="hidden sm:inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-white/10 text-[#A6ADB8] hover:text-[#F5F2EB] hover:border-[#D9534F]/50 transition-colors"
              title="Sign out"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Logout</span>
            </button>
            <button
              className="lg:hidden p-2 rounded-lg border border-white/10 text-[#F5F2EB]"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label="Toggle menu"
            >
              {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Navigation Drawer */}
      {mobileOpen && (
        <div className="lg:hidden bg-[#131822] border-b border-white/10 px-4 py-3 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm ${
                  isActive
                    ? 'bg-[#D4B475]/10 text-[#F5F2EB] font-semibold border-l-2 border-[#D4B475]'
                    : 'text-[#A6ADB8] hover:text-[#F5F2EB]'
                }`
              }
            >
              <Icon className="w-4 h-4" />
              {label}
            </NavLink>
          ))}
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-[#D9534F] hover:bg-[#D9534F]/10"
          >
            <LogOut className="w-4 h-4" />
            Logout
          </button>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 w-full max-w-[1600px] mx-auto px-4 sm:px-6 py-6">
        {children}
      </main>
    </div>
  );
}
