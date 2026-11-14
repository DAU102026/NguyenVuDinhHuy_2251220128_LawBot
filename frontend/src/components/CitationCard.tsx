import React from 'react';
import { BookOpen, FileText, ChevronRight, Share2, AlertTriangle } from 'lucide-react';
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
      className="group flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-paper-pure hover:bg-paper-pure/80 border border-paper-border hover:border-gold/40 text-left transition-all text-xs shadow-subtle"
      title={`${source.source_title} (${source.source_number || ''})`}
    >
      <div className={`p-1 rounded ${isLaw ? 'bg-navy/25 text-navy-300' : 'bg-teal-950/50 text-teal-300'}`}>
        {isLaw ? <BookOpen className="w-3.5 h-3.5" /> : <FileText className="w-3.5 h-3.5" />}
      </div>

      <div className="flex flex-col">
        <div className="flex items-center gap-1.5 font-medium text-ink group-hover:text-gold transition-colors">
          <span>{source.reference || 'Căn cứ pháp lý'}</span>
          {source.is_cross_reference && (
            <span className="flex items-center gap-0.5 text-[10px] px-1 rounded bg-amber-950/60 text-amber-300 border border-amber-600/30">
              <Share2 className="w-2.5 h-2.5" />
              Dẫn chiếu
            </span>
          )}
          {source.has_validity_warning && (
            <span
              className="flex items-center gap-0.5 text-[10px] px-1 rounded bg-amber-950/60 text-amber-300 border border-amber-600/30"
              title={source.document_status ? `Hiệu lực: ${source.document_status}` : 'Lưu ý hiệu lực'}
            >
              <AlertTriangle className="w-2.5 h-2.5 text-amber-400" />
              Lưu ý hiệu lực
            </span>
          )}
        </div>
        <span className="text-xs text-ink-muted truncate max-w-[200px]">
          {source.source_number ? `${source.source_number} • ` : ''}
          {source.source_title}
        </span>
      </div>

      {showScore && scorePercent != null && (
        <span className="ml-1 text-[10px] font-medium font-mono px-1.5 py-0.5 rounded bg-paper text-gold border border-paper-border">
          {scorePercent}%
        </span>
      )}

      <ChevronRight className="w-3 h-3 text-ink-subtle group-hover:text-gold transition-transform group-hover:translate-x-0.5" />
    </button>
  );
};
