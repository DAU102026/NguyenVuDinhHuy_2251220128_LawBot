import React from 'react';
import { Scale, MessageSquare, Microscope, ExternalLink, ShieldCheck } from 'lucide-react';

interface NavbarProps {
  currentTab: 'chat' | 'inspector';
  onTabChange: (tab: 'chat' | 'inspector') => void;
}

export const Navbar: React.FC<NavbarProps> = ({ currentTab, onTabChange }) => {
  return (
    <header className="sticky top-0 z-40 border-b border-surface-border bg-navy-900/90 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        
        {/* Brand Logo */}
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-navy-500 via-navy-600 to-gold-600 flex items-center justify-center shadow-glow-navy text-white">
            <Scale className="w-5 h-5 text-gold-300" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-lg text-white tracking-tight">LawBot</span>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-gold-600/20 text-gold-400 border border-gold-600/30">
                AI v2.0
              </span>
            </div>
            <p className="text-xs text-slate-400 hidden sm:block">Trợ Lý Tư Vấn Pháp Luật & TTHC Việt Nam</p>
          </div>
        </div>

        {/* Dual Mode Switcher */}
        <div className="flex items-center bg-navy-800/80 p-1 rounded-xl border border-surface-border">
          <button
            onClick={() => onTabChange('chat')}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-medium transition-all ${
              currentTab === 'chat'
                ? 'bg-navy-500 text-white shadow-glow-navy'
                : 'text-slate-400 hover:text-white hover:bg-navy-700/50'
            }`}
          >
            <MessageSquare className="w-4 h-4 text-gold-400" />
            <span>Trợ Lý Trò Chuyện</span>
          </button>

          <button
            onClick={() => onTabChange('inspector')}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-medium transition-all ${
              currentTab === 'inspector'
                ? 'bg-gradient-to-r from-navy-600 to-gold-700 text-white shadow-glow-gold'
                : 'text-slate-400 hover:text-white hover:bg-navy-700/50'
            }`}
          >
            <Microscope className="w-4 h-4 text-gold-400" />
            <span>Soi Luồng RAG (Inspector)</span>
          </button>
        </div>

        {/* System Status & Admin Link */}
        <div className="flex items-center gap-3">
          <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-950/40 border border-emerald-500/30 text-xs text-emerald-400">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Supabase pgvector (Ready)</span>
          </div>

          <a
            href="/admin/"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-750 text-slate-300 hover:text-white border border-surface-border text-xs transition"
          >
            <span>Quản trị (Admin)</span>
            <ExternalLink className="w-3 h-3 text-slate-400" />
          </a>
        </div>

      </div>
    </header>
  );
};
