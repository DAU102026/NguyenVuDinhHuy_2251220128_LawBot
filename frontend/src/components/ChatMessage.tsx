import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Scale, User, Copy, Check, ThumbsUp, ThumbsDown, BookOpen, AlertTriangle } from 'lucide-react';
import type { Message } from '../types';
import { CitationCard } from './CitationCard';
import { submitMessageFeedback } from '../services/api';
import { cleanLegalContent } from '../utils/formatters';

interface ChatMessageProps {
  message: Message;
  onSelectChunk: (chunkId: number) => void;
  sessionToken?: string;
}

export const ChatMessageItem: React.FC<ChatMessageProps> = ({ message, onSelectChunk, sessionToken }) => {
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
      submitMessageFeedback(message.id, numRating, '', sessionToken);
    }
  };

  const handleCopy = () => {
    if (!message.content) return;
    navigator.clipboard.writeText(cleanLegalContent(message.content));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const isLoadingAssistant = !isUser && !message.content && message.isStreaming;

  const isNotFoundAnswer = /chưa tìm thấy quy định|hệ thống chưa tìm thấy|chưa tìm thấy thông tin|không tìm thấy thông tin|không tìm thấy quy định|chưa có thông tin về vấn đề này trong tài liệu/i.test(
    message.content || ''
  );

  // Lịch sử phiên (API 6) trả intent = 'legal' cho câu pháp lý, nên chỉ intent khác 'legal' mới là xã giao
  const isSmalltalk = Boolean(message.intent && message.intent !== 'legal');
  const hasValidSources = Boolean(
    !isSmalltalk &&
    !isNotFoundAnswer &&
    message.sources &&
    message.sources.length > 0
  );
  // Câu pháp lý đã được trả lời (không bị từ chối, Gemini không lỗi) nhưng không đối chiếu được căn cứ nào (mục 3.6)
  const isCitationUnresolved = Boolean(
    !isUser &&
    !message.isStreaming &&
    !isSmalltalk &&
    !isNotFoundAnswer &&
    !message.is_unanswered &&
    !message.timing?.llm_error &&
    message.content &&
    !hasValidSources
  );

  return (
    <div className={`flex gap-3 sm:gap-3.5 my-3.5 ${isUser ? 'justify-end' : 'justify-start'}`}>
      
      {/* Bot Emblem Avatar */}
      {!isUser && (
        <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-navy to-[#183963] text-white flex-shrink-0 flex items-center justify-center shadow-md border border-white/10 mt-0.5">
          <Scale className="w-5 h-5 text-gold" />
        </div>
      )}

      {/* Bubble Container */}
      <div className={`max-w-[88%] sm:max-w-[82%] flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>

        {/* Main Bubble */}
        <div
          className={`rounded-xl text-sm leading-relaxed transition-all select-text ${
            isUser
              ? 'p-3.5 sm:p-4 bg-navy text-white rounded-br-xs shadow-subtle'
              : 'p-4 sm:p-5 bg-paper-pure text-ink rounded-bl-xs border border-paper-border shadow-subtle'
          } ${isLoadingAssistant ? 'p-3.5 border-paper-border bg-paper-pure shadow-subtle' : ''}`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : isLoadingAssistant ? (
            /* Legal Research & Reasoning Loading State */
            <div className="flex items-center gap-3 py-0.5">
              {/* Scale of Justice Emblem */}
              <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-paper-subtle border border-paper-border flex-shrink-0">
                <Scale className="w-4 h-4 text-gold animate-scale-sway" />
              </div>

              {/* Status & 3 Bouncing Dots */}
              <div className="space-y-0.5 pr-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-gold tracking-tight">
                    Đang tra cứu cơ sở dữ liệu pháp luật
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-gold animate-bounce" style={{ animationDelay: '0ms' }} />
                    <span className="w-1.5 h-1.5 rounded-full bg-gold animate-bounce" style={{ animationDelay: '150ms' }} />
                    <span className="w-1.5 h-1.5 rounded-full bg-gold animate-bounce" style={{ animationDelay: '300ms' }} />
                  </span>
                </div>
                <p className="text-xs text-ink-muted flex items-center gap-1.5">
                  <BookOpen className="w-3 h-3 text-ink-subtle flex-shrink-0" />
                  <span>Rà soát điều khoản, thủ tục & tổng hợp căn cứ...</span>
                </p>
              </div>
            </div>
          ) : (
            <div className="markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {cleanLegalContent(message.content || '')}
              </ReactMarkdown>
              {message.isStreaming && <span className="cursor-blink" />}
            </div>
          )}
        </div>

        {/* Bot Message Footer: Citations & Feedback Actions */}
        {!isUser && (!message.isStreaming || Boolean(message.content && message.content.length > 0)) && (
          <div className="mt-2 w-full space-y-2">
            
            {/* Citations List (chỉ hiển thị khi có nguồn thực sự và không phải smalltalk/từ chối) */}
            {hasValidSources && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-ink-muted flex items-center gap-1">
                    Căn cứ pháp lý trích dẫn ({message.sources!.length}):
                  </span>
                  <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-medium">
                    <Check className="w-3 h-3 text-emerald-400" />
                    Căn cứ {message.sources!.length} tài liệu
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {message.sources!.map((src) => (
                    <CitationCard
                      key={src.id}
                      source={src}
                      onClick={onSelectChunk}
                    />
                  ))}
                </div>
              </div>
            )}

            {isCitationUnresolved && (
              <div className="inline-flex items-center gap-1.5 text-[11px] px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-600 border border-amber-500/30 font-medium">
                <AlertTriangle className="w-3 h-3 flex-shrink-0" />
                Chưa xác định được căn cứ cho câu trả lời này
              </div>
            )}

            {/* Actions Bar: Copy, Feedback & Latency */}
            <div className="flex items-center justify-between pt-0.5 text-xs text-ink-muted">
              <span className="text-xs text-ink-subtle">
                {hasValidSources ? 'Nhấp vào căn cứ để xem toàn văn điều luật' : ''}
              </span>

              {/* Action Buttons (Copy, Like, Dislike) + Latency Display */}
              <div className="flex items-center gap-1.5">
                {message.timing?.total_ms != null && (
                  <span className="text-[11px] text-ink-subtle mr-1 select-none font-mono">
                    {Math.round(message.timing.total_ms)}ms
                  </span>
                )}

                <button
                  onClick={handleCopy}
                  className="p-1 rounded hover:bg-paper-pure text-ink-subtle hover:text-white transition"
                  title="Sao chép câu trả lời"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                </button>

                <button
                  onClick={() => handleRating('like')}
                  className={`p-1 rounded hover:bg-paper-pure transition ${
                    feedback === 'like' ? 'text-emerald-400 bg-emerald-950/50 border border-emerald-500/30' : 'text-ink-subtle hover:text-white'
                  }`}
                  title="Hài lòng"
                >
                  <ThumbsUp className="w-3.5 h-3.5" />
                </button>

                <button
                  onClick={() => handleRating('dislike')}
                  className={`p-1 rounded hover:bg-paper-pure transition ${
                    feedback === 'dislike' ? 'text-rose-400 bg-rose-950/50 border border-rose-500/30' : 'text-ink-subtle hover:text-white'
                  }`}
                  title="Chưa hài lòng"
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
        <div className="w-10 h-10 rounded-xl bg-paper-subtle border border-paper-border flex-shrink-0 flex items-center justify-center text-ink-muted mt-0.5 shadow-sm">
          <User className="w-5 h-5 text-ink-muted" />
        </div>
      )}

    </div>
  );
};
