import React, { useState } from 'react';
import { ArrowUp, ArrowDown, Minus, BookOpen, FileText, ChevronDown, ChevronUp, Share2, Eye } from 'lucide-react';
import type { InspectorChunk } from '../types';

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
        ? 'bg-navy-800/80 border-surface-border hover:border-gold-600/50'
        : 'bg-navy-850/70 border-surface-border hover:border-navy-400/40'
    }`}>
      
      {/* Top row: Rank, Differences & Scores */}
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2">
          {/* Rank Badge */}
          <span className={`w-6 h-6 rounded-lg flex items-center justify-center font-bold text-xs ${
            rank === 1
              ? 'bg-gold-500 text-navy-950 font-black shadow-glow-gold'
              : rank && rank <= 3
              ? 'bg-navy-600 text-white'
              : 'bg-navy-800 text-slate-300'
          }`}>
            #{rank}
          </span>

          {/* Rank Diff (for Reranked) */}
          {isReranked && oldRank != null && (
            <span className={`flex items-center gap-0.5 text-[11px] font-semibold px-1.5 py-0.5 rounded ${
              rankDiff > 0
                ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-500/30'
                : rankDiff < 0
                ? 'bg-rose-950/60 text-rose-400 border border-rose-500/30'
                : 'bg-slate-800 text-slate-400'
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
          <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
            isLaw ? 'bg-blue-950 text-blue-300 border border-blue-500/30' : 'bg-teal-950 text-teal-300 border border-teal-500/30'
          }`}>
            {chunk.category || chunk.source_type_label}
          </span>
        </div>

        {/* Score Pill */}
        <div className="text-right">
          <span className="text-[10px] text-slate-500 block uppercase font-mono">
            {isReranked ? 'Rerank Score' : 'Cosine Sim'}
          </span>
          <span className={`text-xs font-bold font-mono ${isReranked ? 'text-gold-400' : 'text-navy-300'}`}>
            {scoreDisplay}
          </span>
        </div>
      </div>

      {/* Title & Reference */}
      <div className="mb-2">
        <h4 className="font-bold text-sm text-slate-100 flex items-center gap-1.5">
          {isLaw ? <BookOpen className="w-4 h-4 text-gold-400" /> : <FileText className="w-4 h-4 text-teal-400" />}
          <span>{chunk.reference || 'Đoạn trích'}</span>
        </h4>
        <p className="text-xs text-slate-400 truncate mt-0.5">
          {chunk.source_number ? `${chunk.source_number} • ` : ''}
          {chunk.source_title}
        </p>
      </div>

      {/* Snippet / Content */}
      <div className="text-xs text-slate-300 leading-relaxed bg-navy-950/70 p-3 rounded-lg border border-surface-border font-sans">
        {expanded ? (
          <p className="whitespace-pre-wrap">{chunk.content}</p>
        ) : (
          <p className="line-clamp-3">
            {chunk.content}
          </p>
        )}
      </div>

      {/* Card actions: Expand & Drawer Detail */}
      <div className="flex items-center justify-between gap-2 mt-2.5 pt-2 border-t border-surface-border text-xs">
        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 text-slate-400 hover:text-white transition"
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
            className="flex items-center gap-1 text-gold-400 hover:text-gold-300 transition"
          >
            <Eye className="w-3.5 h-3.5" />
            <span>Mở Drawer</span>
          </button>
        )}
      </div>

      {/* Cross references tags */}
      {chunk.cross_references && chunk.cross_references.length > 0 && (
        <div className="mt-2 pt-2 border-t border-surface-border/50 flex flex-wrap items-center gap-1.5">
          <Share2 className="w-3 h-3 text-amber-400 flex-shrink-0" />
          <span className="text-[10px] text-slate-500">Dẫn chiếu:</span>
          {chunk.cross_references.map((ref, idx) => (
            <span key={idx} className="text-[10px] px-1.5 py-0.5 rounded bg-navy-900 text-amber-300 border border-amber-600/20 font-mono">
              {ref}
            </span>
          ))}
        </div>
      )}

    </div>
  );
};
