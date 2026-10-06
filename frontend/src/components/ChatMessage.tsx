import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Scale, User, Copy, Check, ThumbsUp, ThumbsDown, Sparkles, Clock, ShieldCheck, ShieldAlert } from 'lucide-react';
import type { Message } from '../types';
import { CitationCard } from './CitationCard';
import { submitMessageFeedback } from '../services/api';

interface ChatMessageProps {
  message: Message;
  onSelectChunk: (chunkId: number) => void;
}

export const ChatMessageItem: React.FC<ChatMessageProps> = ({ message, onSelectChunk }) => {
  const isUser = message.sender === 'user';
  const [copied, setCopied] = useState(false);
  const [feedback, setFeedback] = useState<'like' | 'dislike' | null>(
    message.rating === 1 ? 'like' : message.rating === -1 ? 'dislike' : null
  );

  const handleRating = (type: 'like' | 'dislike') => {
    const nextVal = feedback === type ? null : type;
    setFeedback(nextVal);
    if (message.id) {
      const numRating = nextVal === 'like' ? 1 : nextVal === 'dislike' ? -1 : null;
      submitMessageFeedback(message.id, numRating);
    }
  };

  const handleCopy = () => {
    if (!message.content) return;
    navigator.clipboard.writeText(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const timing = message.timing;
  const totalSeconds = timing?.total_ms ? (timing.total_ms / 1000).toFixed(1) : null;
  const rerankMs = timing?.reranker_ms ? Math.round(timing.reranker_ms) : null;

  return (
    <div className={`flex gap-3 sm:gap-4 my-4 ${isUser ? 'justify-end' : 'justify-start'}`}>
      
      {/* Bot Avatar */}
      {!isUser && (
        <div className="w-8 h-8 sm:w-9 sm:h-9 rounded-xl bg-gradient-to-br from-navy-500 to-gold-600 flex-shrink-0 flex items-center justify-center text-white shadow-glow-navy">
          <Scale className="w-4 h-4 sm:w-5 sm:h-5 text-gold-300" />
        </div>
      )}

      {/* Bubble Container */}
      <div className={`max-w-[88%] sm:max-w-[80%] flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
        
        {/* Rewritten Query Alert (if any) */}
        {!isUser && message.rewritten_query && (
          <div className="mb-2 px-3 py-1.5 rounded-lg bg-emerald-950/40 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2 max-w-full">
            <Sparkles className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
            <span className="truncate">
              <strong>Đã chuẩn hóa:</strong> "{message.rewritten_query}"
            </span>
          </div>
        )}

        {/* Main Bubble */}
        <div
          className={`p-4 sm:p-5 rounded-2xl text-sm leading-relaxed transition-all shadow-md ${
            isUser
              ? 'bg-navy-500 text-white rounded-br-xs border border-navy-400/30'
              : 'bg-navy-800/90 text-slate-100 rounded-bl-xs border border-surface-border'
          }`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content || ''}
              </ReactMarkdown>
              {message.isStreaming && <span className="cursor-blink" />}
            </div>
          )}
        </div>

        {/* Bot Message Footer: Citations, Badges & Actions */}
        {!isUser && (
          <div className="mt-2.5 w-full space-y-2">
            
            {/* Citations List */}
            {message.sources && message.sources.length > 0 && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider flex items-center gap-1">
                  📚 Căn cứ pháp lý trích dẫn ({message.sources.length}):
                </span>
                <div className="flex flex-wrap gap-2">
                  {message.sources.map((src) => (
                    <CitationCard
                      key={src.id}
                      source={src}
                      onClick={onSelectChunk}
                    />
                  ))}
                </div>
              </div>
            )}

            {/* Badges & Actions Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-slate-400">
              
              <div className="flex items-center gap-2">
                {/* Grounding Badge */}
                {message.grounding && (
                  <span
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                      message.grounding === 'high'
                        ? 'bg-emerald-950/60 text-emerald-400 border-emerald-500/30'
                        : message.grounding === 'medium'
                        ? 'bg-amber-950/60 text-amber-400 border-amber-500/30'
                        : 'bg-slate-800 text-slate-400 border-slate-700'
                    }`}
                  >
                    {message.grounding === 'high' ? (
                      <ShieldCheck className="w-3 h-3" />
                    ) : (
                      <ShieldAlert className="w-3 h-3" />
                    )}
                    Grounding: {message.grounding === 'high' ? 'Cao' : message.grounding === 'medium' ? 'Khá' : 'Thấp'}
                  </span>
                )}

                {/* Timing Badge */}
                {totalSeconds && (
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-400 font-mono">
                    <Clock className="w-3 h-3 text-gold-400" />
                    <span>{totalSeconds}s</span>
                    {rerankMs != null && <span className="text-slate-500">(Rerank: {rerankMs}ms)</span>}
                  </span>
                )}
              </div>

              {/* Action Buttons (Copy, Like, Dislike) */}
              <div className="flex items-center gap-1">
                <button
                  onClick={handleCopy}
                  className="p-1.5 rounded-md hover:bg-navy-750 text-slate-400 hover:text-white transition"
                  title="Sao chép câu trả lời"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                </button>

                <button
                  onClick={() => handleRating('like')}
                  className={`p-1.5 rounded-md hover:bg-navy-750 transition ${
                    feedback === 'like' ? 'text-emerald-400 bg-navy-750 shadow-sm' : 'text-slate-400 hover:text-white'
                  }`}
                  title="Hữu ích"
                >
                  <ThumbsUp className="w-3.5 h-3.5" />
                </button>

                <button
                  onClick={() => handleRating('dislike')}
                  className={`p-1.5 rounded-md hover:bg-navy-750 transition ${
                    feedback === 'dislike' ? 'text-rose-400 bg-navy-750 shadow-sm' : 'text-slate-400 hover:text-white'
                  }`}
                  title="Chưa chính xác"
                >
                  <ThumbsDown className="w-3.5 h-3.5" />
                </button>
              </div>

            </div>

          </div>
        )}

      </div>

      {/* User Avatar */}
      {isUser && (
        <div className="w-8 h-8 sm:w-9 sm:h-9 rounded-xl bg-navy-700 border border-surface-border flex-shrink-0 flex items-center justify-center text-slate-300">
          <User className="w-4 h-4 sm:w-5 sm:h-5" />
        </div>
      )}

    </div>
  );
};
