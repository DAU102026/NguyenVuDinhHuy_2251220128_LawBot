import React, { useState } from 'react';
import { ArrowUp, ArrowDown, Minus, BookOpen, FileText, ChevronDown, ChevronUp, Share2, Eye } from 'lucide-react';
import type { InspectorChunk } from '../types';
import { cleanLegalContent } from '../utils/formatters';

interface ChunkCardProps {
  chunk: InspectorChunk;
  isReranked?: boolean;
  onSelectChunk?: (chunkId: number) => void;
}

export const ChunkCard: React.FC<ChunkCardProps> = ({ chunk, isReranked = false, onSelectChunk }) => {
  const [expanded, setExpanded] = useState(false);
  const isLaw = chunk.source_type === 'law';

  const rank = isReranked ? chunk.new_rank : chunk.rank;
  const oldRank = chunk.old_rank;
  const rankDiff = chunk.rank_diff ?? 0;

  const scoreDisplay = isReranked
    ? (chunk.rerank_score != null ? `${Math.round(chunk.rerank_score * 100)}%` : '—')
    : (chunk.score != null ? `${(chunk.score * 100).toFixed(1)}%` : '—');

  return (
    <div className={`p-4 rounded-xl border transition-all ${
      isReranked
        ? 'bg-paper-pure border-paper-border hover:border-gold/50 shadow-subtle'
        : 'bg-paper-card border-paper-border/80 hover:border-navy/50'
    }`}>
      
      {/* Top row: Rank, Differences & Scores */}
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-2">
          {/* Rank Badge */}
          <span className={`w-6 h-6 rounded-md flex items-center justify-center font-bold text-xs ${
            rank === 1
              ? 'bg-navy text-white font-bold'
              : rank && rank <= 3
              ? 'bg-paper text-white font-semibold border border-paper-border'
              : 'bg-paper-subtle text-ink-muted'
          }`}>
            #{rank}
          </span>

          {/* Rank Diff (for Reranked) */}
          {isReranked && oldRank != null && (
            <span className={`flex items-center gap-0.5 text-[11px] font-medium px-1.5 py-0.5 rounded border ${
              rankDiff > 0
                ? 'bg-emerald-950/60 text-emerald-400 border-emerald-500/30'
                : rankDiff < 0
                ? 'bg-rose-950/60 text-rose-400 border-rose-500/30'
                : 'bg-paper text-ink-muted border-paper-border'
            }`}>
              {rankDiff > 0 ? (
                <>
                  <ArrowUp className="w-3 h-3" />
                  <span>+{rankDiff}</span>
                </>
              ) : rankDiff < 0 ? (
                <>
                  <ArrowDown className="w-3 h-3" />
                  <span>{rankDiff}</span>
                </>
              ) : (
                <>
                  <Minus className="w-3 h-3" />
                  <span>0</span>
                </>
              )}
            </span>
          )}

          {/* Type Badge */}
          <span className={`text-[10px] font-medium px-2 py-0.5 rounded ${
            isLaw ? 'bg-navy/20 text-navy-300 border border-navy-border/40' : 'bg-teal-950/50 text-teal-300 border border-teal-600/30'
          }`}>
            {chunk.category || chunk.source_type_label}
          </span>
        </div>

        {/* Score Pill */}
        <div className="text-right">
          <span className="text-[10px] text-ink-muted block uppercase">
            {isReranked ? 'Xác suất Rerank' : 'Cosine sim'}
          </span>
          <span className={`text-xs font-semibold font-mono ${isReranked ? 'text-gold' : 'text-navy-300'}`}>
            {scoreDisplay}
          </span>
        </div>
      </div>

      {/* Title & Reference */}
      <div className="mb-2">
        <h4 className="font-sans font-bold text-sm text-white flex items-center gap-1.5">
          {isLaw ? <BookOpen className="w-3.5 h-3.5 text-navy-300" /> : <FileText className="w-3.5 h-3.5 text-teal-400" />}
          <span>{chunk.reference || 'Đoạn trích'}</span>
        </h4>
        <p className="text-xs text-ink-muted truncate mt-0.5">
          {chunk.source_number ? `${chunk.source_number} • ` : ''}
          {chunk.source_title}
        </p>
      </div>

      {/* Snippet / Content */}
      <div className="text-xs text-ink leading-relaxed bg-paper/80 p-3 rounded-lg border border-paper-border font-sans">
        {expanded ? (
          <p className="whitespace-pre-wrap text-legal">{cleanLegalContent(chunk.content)}</p>
        ) : (
          <p className="line-clamp-3">
            {cleanLegalContent(chunk.content)}
          </p>
        )}
      </div>

      {/* Card actions: Expand & Drawer Detail */}
      <div className="flex items-center justify-between gap-2 mt-2 pt-2 border-t border-paper-border text-xs">
        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 text-ink-muted hover:text-white transition"
        >
          {expanded ? (
            <>
              <ChevronUp className="w-3.5 h-3.5" />
              <span>Thu gọn</span>
            </>
          ) : (
            <>
              <ChevronDown className="w-3.5 h-3.5" />
              <span>Xem toàn văn</span>
            </>
          )}
        </button>

        {chunk.id && onSelectChunk && (
          <button
            onClick={() => onSelectChunk(chunk.id!)}
            className="flex items-center gap-1 text-gold hover:text-gold-300 transition font-medium"
          >
            <Eye className="w-3.5 h-3.5" />
            <span>Mở tra cứu</span>
          </button>
        )}
      </div>

      {/* Cross references tags */}
      {chunk.cross_references && chunk.cross_references.length > 0 && (
        <div className="mt-2 pt-2 border-t border-paper-border/60 flex flex-wrap items-center gap-1.5">
          <Share2 className="w-3 h-3 text-gold flex-shrink-0" />
          <span className="text-[10px] text-ink-muted">Dẫn chiếu:</span>
          {chunk.cross_references.map((ref, idx) => {
            const label = typeof ref === 'string'
              ? ref
              : (ref && typeof ref === 'object')
              ? ((ref as any).reference || [(ref as any).clause ? `Khoản ${(ref as any).clause}` : '', (ref as any).article ? `Điều ${(ref as any).article}` : ''].filter(Boolean).join(' ') || (ref as any).raw_text?.slice(0, 40) || 'Dẫn chiếu')
              : String(ref || '');
            return (
              <span key={idx} className="text-[10px] px-1.5 py-0.5 rounded bg-paper-pure text-ink border border-paper-border">
                {label}
              </span>
            );
          })}
        </div>
      )}

    </div>
  );
};
