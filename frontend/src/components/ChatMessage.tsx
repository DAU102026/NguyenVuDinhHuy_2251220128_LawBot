import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Scale, User, Copy, Check, ThumbsUp, ThumbsDown, BookOpen } from 'lucide-react';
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

  const isLoadingAssistant = !isUser && !message.content && message.isStreaming;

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

        {/* Main Bubble */}
        <div
          className={`rounded-2xl text-sm leading-relaxed transition-all shadow-md ${
            isUser
              ? 'p-4 sm:p-5 bg-navy-500 text-white rounded-br-xs border border-navy-400/30'
              : 'bg-navy-800/90 text-slate-100 rounded-bl-xs border border-surface-border'
          } ${isLoadingAssistant ? 'p-3.5 sm:p-4 border-gold-500/30 bg-navy-850 shadow-glow-navy' : !isUser ? 'p-4 sm:p-5' : ''}`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : isLoadingAssistant ? (
            /* Legal Research & Reasoning Loading State */
            <div className="relative overflow-hidden rounded-xl">
              {/* Shimmer highlight sweeping across */}
              <div className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-gold-400/10 to-transparent animate-legal-shimmer pointer-events-none" />

              <div className="relative flex items-center gap-3.5">
                {/* Animated Swaying Scale of Justice */}
                <div className="relative flex items-center justify-center w-10 h-10 rounded-xl bg-gradient-to-br from-navy-900 to-navy-950 border border-gold-500/40 animate-legal-pulse flex-shrink-0">
                  <Scale className="w-5 h-5 text-gold-400 animate-scale-sway" />
                  <span className="absolute -top-1 -right-1 flex h-2 w-2">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-gold-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-gold-500" />
                  </span>
                </div>

                {/* Status & Animated Indicator */}
                <div className="space-y-1 pr-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-gold-400 tracking-wide">
                      Đang tra cứu cơ sở dữ liệu pháp luật
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="w-1.5 h-1.5 rounded-full bg-gold-400 animate-bounce" style={{ animationDelay: '0ms' }} />
                      <span className="w-1.5 h-1.5 rounded-full bg-gold-400 animate-bounce" style={{ animationDelay: '150ms' }} />
                      <span className="w-1.5 h-1.5 rounded-full bg-gold-400 animate-bounce" style={{ animationDelay: '300ms' }} />
                    </span>
                  </div>
                  <p className="text-[11.5px] text-slate-400 flex items-center gap-1.5">
                    <BookOpen className="w-3 h-3 text-gold-500/70 flex-shrink-0" />
                    <span>Rà soát điều khoản, thủ tục & tổng hợp căn cứ...</span>
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content || ''}
              </ReactMarkdown>
              {message.isStreaming && <span className="cursor-blink" />}
            </div>
          )}
        </div>

        {/* Bot Message Footer: Citations & Feedback Actions (only shown once response has started) */}
        {!isUser && (!message.isStreaming || Boolean(message.content && message.content.length > 0)) && (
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

            {/* Actions Bar: Copy & Feedback */}
            <div className="flex items-center justify-between pt-1 text-xs text-slate-400">
              <span className="text-[11px] text-slate-500">
                {message.sources && message.sources.length > 0 ? 'Nhấp vào căn cứ để xem toàn văn điều luật' : ''}
              </span>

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
