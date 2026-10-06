import React, { useEffect, useState } from 'react';
import { X, ExternalLink, BookOpen, FileText, CheckCircle2, AlertCircle, Share2, Loader2 } from 'lucide-react';
import type { ChunkDetail } from '../types';
import { fetchChunkDetail } from '../services/api';

interface CitationDrawerProps {
  chunkId: number | null;
  onClose: () => void;
}

export const CitationDrawer: React.FC<CitationDrawerProps> = ({ chunkId, onClose }) => {
  const [detail, setDetail] = useState<ChunkDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!chunkId) {
      setDetail(null);
      return;
    }

    let isMounted = true;
    setLoading(true);

    fetchChunkDetail(chunkId)
      .then((data) => {
        if (isMounted) setDetail(data);
      })
      .catch((err) => console.error('Lỗi tải chi tiết chunk:', err))
      .finally(() => {
        if (isMounted) setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [chunkId]);

  if (!chunkId) return null;

  const isLaw = detail?.source_type === 'law' || !!detail?.document_info;

  return (
    <div className="fixed inset-0 z-50 overflow-hidden flex justify-end">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      {/* Slide-over panel */}
      <div className="relative w-full max-w-xl bg-navy-900 border-l border-surface-border shadow-2xl flex flex-col h-full z-10 animate-in slide-in-from-right duration-300">
        
        {/* Header */}
        <div className="p-4 sm:p-6 border-b border-surface-border flex items-center justify-between gap-4 bg-navy-850">
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-xl ${isLaw ? 'bg-blue-900/40 text-blue-400' : 'bg-teal-900/40 text-teal-400'}`}>
              {isLaw ? <BookOpen className="w-5 h-5" /> : <FileText className="w-5 h-5" />}
            </div>
            <div>
              <h3 className="font-bold text-base text-white">
                {detail?.reference || 'Căn Cứ Pháp Lý'}
              </h3>
              <p className="text-xs text-slate-400">
                {isLaw ? 'Văn bản quy phạm pháp luật' : 'Thủ tục hành chính dịch vụ công'}
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-navy-750 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-6">
          {loading ? (
            <div className="h-64 flex flex-col items-center justify-center gap-3 text-slate-400">
              <Loader2 className="w-8 h-8 text-gold-400 animate-spin" />
              <span className="text-sm">Đang tải toàn văn điều luật từ Supabase...</span>
            </div>
          ) : detail ? (
            <>
              {/* Metadata Card */}
              <div className="p-4 rounded-xl bg-navy-800/80 border border-surface-border space-y-3">
                {detail.document_info && (
                  <>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="text-xs font-semibold text-gold-400 uppercase tracking-wider">
                          {detail.document_info.document_type || 'Luật'}
                        </div>
                        <h4 className="font-semibold text-sm text-slate-100 mt-0.5">
                          {detail.document_info.title}
                        </h4>
                      </div>

                      {detail.document_info.status && (
                        <span className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full border ${
                          detail.document_info.status.includes('Còn')
                            ? 'bg-emerald-950/60 text-emerald-400 border-emerald-600/30'
                            : 'bg-rose-950/60 text-rose-400 border-rose-600/30'
                        }`}>
                          <CheckCircle2 className="w-3 h-3" />
                          {detail.document_info.status}
                        </span>
                      )}
                    </div>

                    <div className="grid grid-cols-2 gap-2 text-xs text-slate-400 pt-2 border-t border-surface-border">
                      <div>
                        <span className="text-slate-500">Số hiệu:</span>{' '}
                        <span className="font-medium text-slate-300">{detail.document_info.document_number}</span>
                      </div>
                      {detail.document_info.effective_date && (
                        <div>
                          <span className="text-slate-500">Hiệu lực:</span>{' '}
                          <span className="font-medium text-slate-300">{detail.document_info.effective_date}</span>
                        </div>
                      )}
                    </div>
                  </>
                )}

                {detail.procedure_info && (
                  <>
                    <div className="text-xs font-semibold text-teal-400 uppercase tracking-wider">
                      Lĩnh vực: {detail.procedure_info.category}
                    </div>
                    <h4 className="font-semibold text-sm text-slate-100">
                      {detail.procedure_info.name}
                    </h4>
                    <div className="grid grid-cols-2 gap-2 text-xs text-slate-400 pt-2 border-t border-surface-border">
                      <div>
                        <span className="text-slate-500">Mã thủ tục:</span>{' '}
                        <span className="font-medium text-slate-300">{detail.procedure_info.code || 'Chưa cấp'}</span>
                      </div>
                      <div>
                        <span className="text-slate-500">Lệ phí:</span>{' '}
                        <span className="font-medium text-gold-400">{detail.procedure_info.fee || 'Miễn phí'}</span>
                      </div>
                    </div>
                  </>
                )}
              </div>

              {/* Full Content */}
              <div>
                <h5 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">
                  Nguyên văn nội dung đoạn trích:
                </h5>
                <div className="p-4 rounded-xl bg-navy-950 border border-surface-border text-slate-200 text-sm leading-relaxed whitespace-pre-wrap font-sans">
                  {detail.content}
                </div>
              </div>

              {/* Cross references */}
              {detail.cross_references && detail.cross_references.length > 0 && (
                <div>
                  <h5 className="text-xs font-bold uppercase tracking-wider text-gold-400 flex items-center gap-1.5 mb-2">
                    <Share2 className="w-3.5 h-3.5" />
                    Điều khoản được dẫn chiếu chéo (Cross-references):
                  </h5>
                  <div className="flex flex-wrap gap-2">
                    {detail.cross_references.map((ref, idx) => (
                      <span
                        key={idx}
                        className="text-xs px-2.5 py-1 rounded-lg bg-navy-800 text-slate-300 border border-surface-border font-mono"
                      >
                        {ref}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="text-center py-12 text-slate-500">
              <AlertCircle className="w-8 h-8 mx-auto mb-2 text-slate-600" />
              Không tìm thấy thông tin căn cứ pháp lý này.
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-surface-border bg-navy-850 flex items-center justify-between">
          <span className="text-xs text-slate-500">
            Vector ID: #{chunkId} (1024d)
          </span>

          {(detail?.document_info?.source_url || detail?.procedure_info?.source_url) && (
            <a
              href={detail?.document_info?.source_url || detail?.procedure_info?.source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-750 hover:bg-navy-700 text-gold-400 hover:text-gold-300 border border-gold-600/30 text-xs font-medium transition"
            >
              <span>Xem văn bản gốc (VBPL/DVC)</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          )}
        </div>

      </div>
    </div>
  );
};
