import React from 'react';
import { BookOpen, FileText, ChevronRight, Share2 } from 'lucide-react';
import type { CitationSource } from '../types';

interface CitationCardProps {
  source: CitationSource;
  onClick: (chunkId: number) => void;
  showScore?: boolean;
}

export const CitationCard: React.FC<CitationCardProps> = ({ source, onClick, showScore = false }) => {
  const isLaw = source.source_type === 'law';
  const scorePercent = source.score != null ? Math.round(source.score * 100) : null;

  return (
    <button
      onClick={() => onClick(source.id)}
      className="group flex items-center gap-2 px-3 py-1.5 rounded-lg bg-navy-800/90 hover:bg-navy-750 border border-surface-border hover:border-gold-600/40 text-left transition-all text-xs"
      title={`${source.source_title} (${source.source_number || ''})`}
    >
      <div className={`p-1 rounded-md ${isLaw ? 'bg-blue-900/40 text-blue-400' : 'bg-teal-900/40 text-teal-400'}`}>
        {isLaw ? <BookOpen className="w-3.5 h-3.5" /> : <FileText className="w-3.5 h-3.5" />}
      </div>

      <div className="flex flex-col">
        <div className="flex items-center gap-1.5 font-medium text-slate-200 group-hover:text-gold-300 transition-colors">
          <span>{source.reference || 'Căn cứ pháp lý'}</span>
          {source.is_cross_reference && (
            <span className="flex items-center gap-0.5 text-[10px] px-1 rounded bg-amber-950/60 text-amber-400 border border-amber-600/30">
              <Share2 className="w-2.5 h-2.5" />
              Dẫn chiếu
            </span>
          )}
        </div>
        <span className="text-[11px] text-slate-400 truncate max-w-[200px]">
          {source.source_number ? `${source.source_number} • ` : ''}
          {source.source_title}
        </span>
      </div>

      {showScore && scorePercent != null && (
        <span className="ml-1 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-navy-900 text-gold-400 border border-surface-border">
          {scorePercent}%
        </span>
      )}

      <ChevronRight className="w-3 h-3 text-slate-500 group-hover:text-gold-400 transition-transform group-hover:translate-x-0.5" />
    </button>
  );
};
