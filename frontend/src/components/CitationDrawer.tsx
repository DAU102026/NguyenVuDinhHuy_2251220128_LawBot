import React, { useEffect, useState } from 'react';
import { X, ExternalLink, BookOpen, FileText, CheckCircle2, AlertCircle, AlertTriangle, XCircle, Share2, Loader2 } from 'lucide-react';
import type { ChunkDetail } from '../types';
import { fetchChunkDetail } from '../services/api';
import { formatDocumentStatus, cleanLegalContent } from '../utils/formatters';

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
  const hasMetadata = Boolean(detail?.document_info || detail?.procedure_info);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 md:p-8 overflow-y-auto">
      {/* Dark Dim Backdrop */}
      <div
        className="fixed inset-0 bg-black/80 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      {/* Centered Modal Card */}
      <div className="relative w-full max-w-2xl max-h-[88vh] bg-[#161E2A] border border-white/10 rounded-2xl shadow-2xl flex flex-col z-10 overflow-hidden text-[#F0EDE6] animate-in fade-in zoom-in-95 duration-200">
        
        {/* Modal Header */}
        <div className="p-4 sm:p-5 border-b border-white/10 flex items-center justify-between gap-4 bg-[#111722] flex-shrink-0">
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-lg ${isLaw ? 'bg-navy/30 text-navy-300' : 'bg-teal-950/60 text-teal-300'}`}>
              {isLaw ? <BookOpen className="w-5 h-5 text-gold" /> : <FileText className="w-5 h-5 text-teal-300" />}
            </div>
            <div>
              <h3 className="font-sans font-bold text-base sm:text-lg text-white tracking-tight">
                {detail?.reference || 'Căn Cứ Pháp Lý'}
              </h3>
              <p className="text-xs text-ink-muted">
                {isLaw ? 'Văn bản quy phạm pháp luật' : 'Thủ tục hành chính công trực tuyến'}
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-ink-subtle hover:text-white hover:bg-white/10 transition"
            title="Đóng cửa sổ"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-4">
          {loading ? (
            <div className="h-56 flex flex-col items-center justify-center gap-3 text-ink-muted">
              <Loader2 className="w-7 h-7 text-gold animate-spin" />
              <span className="text-xs">Đang nạp toàn văn điều luật từ cơ sở dữ liệu...</span>
            </div>
          ) : detail ? (
            <>
              {/* Metadata Box - Only rendered if document_info or procedure_info actually has data */}
              {hasMetadata && (
                <div className="p-4 rounded-xl bg-[#0F151F] border border-white/10 space-y-2.5">
                  {detail.document_info && (
                    <>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="text-xs font-semibold text-gold uppercase tracking-wider">
                            {detail.document_info.document_type || 'Văn bản'}
                          </div>
                          <h4 className="font-sans font-bold text-sm text-white mt-0.5 leading-snug">
                            {detail.document_info.title}
                          </h4>
                        </div>

                        {detail.document_info.status && (() => {
                          const badge = formatDocumentStatus(detail.document_info.status);
                          return (
                            <span className={`inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full border flex-shrink-0 ${badge.colorClass}`}>
                              {badge.icon === 'check' && <CheckCircle2 className="w-3 h-3" />}
                              {badge.icon === 'warning' && <AlertTriangle className="w-3 h-3" />}
                              {badge.icon === 'expired' && <XCircle className="w-3 h-3" />}
                              {badge.label}
                            </span>
                          );
                        })()}
                      </div>

                      <div className="grid grid-cols-2 gap-2 text-xs text-ink-muted pt-2 border-t border-white/5">
                        <div>
                          <span className="text-ink-subtle">Số hiệu:</span>{' '}
                          <span className="font-medium text-white">{detail.document_info.document_number}</span>
                        </div>
                        {detail.document_info.effective_date && (
                          <div>
                            <span className="text-ink-subtle">Hiệu lực:</span>{' '}
                            <span className="font-medium text-white">{detail.document_info.effective_date}</span>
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
                      <h4 className="font-sans font-bold text-sm text-white leading-snug">
                        {detail.procedure_info.name}
                      </h4>
                      <div className="grid grid-cols-2 gap-2 text-xs text-ink-muted pt-2 border-t border-white/5">
                        <div>
                          <span className="text-ink-subtle">Mã thủ tục:</span>{' '}
                          <span className="font-medium text-white">{detail.procedure_info.code || 'Chưa cấp'}</span>
                        </div>
                        <div>
                          <span className="text-ink-subtle">Lệ phí:</span>{' '}
                          <span className="font-medium text-gold">{detail.procedure_info.fee || 'Miễn phí'}</span>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              )}

              {/* Clause Validity Warning Banner */}
              {((detail.metadata?.validity_status === 'amended') || detail.metadata?.amended_by) && (
                <div className="p-3.5 rounded-xl bg-amber-950/40 border border-amber-500/40 text-amber-200 text-xs flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold text-amber-300">Lưu ý điều khoản đã được sửa đổi, bổ sung:</span>
                    <p className="mt-0.5 text-amber-200/90 leading-relaxed">
                      {detail.metadata.amended_by || 'Điều khoản này đã có văn bản sửa đổi, phân cấp mới.'}
                    </p>
                  </div>
                </div>
              )}

              {/* Full Content */}
              <div>
                <h5 className="text-xs font-semibold text-ink-muted mb-2">
                  Toàn văn điều khoản trích xuất:
                </h5>
                <div className="p-4 rounded-xl bg-[#0B0F17] border border-white/10 text-[#F0EDE6] text-sm leading-relaxed whitespace-pre-wrap text-legal font-sans select-text shadow-inner">
                  {cleanLegalContent(detail.content)}
                </div>
              </div>

              {/* Cross references */}
              {detail.cross_references && detail.cross_references.length > 0 && (
                <div>
                  <h5 className="text-xs font-semibold text-ink-muted flex items-center gap-1.5 mb-2">
                    <Share2 className="w-3.5 h-3.5 text-gold" />
                    Điều khoản được dẫn chiếu chéo:
                  </h5>
                  <div className="flex flex-wrap gap-1.5">
                    {detail.cross_references.map((ref, idx) => {
                      const label = typeof ref === 'string'
                        ? ref
                        : (ref && typeof ref === 'object')
                        ? ((ref as any).reference || [(ref as any).clause ? `Khoản ${(ref as any).clause}` : '', (ref as any).article ? `Điều ${(ref as any).article}` : ''].filter(Boolean).join(' ') || (ref as any).raw_text?.slice(0, 40) || 'Dẫn chiếu')
                        : String(ref || '');
                      return (
                        <span
                          key={idx}
                          className="text-xs px-2.5 py-1 rounded bg-[#0F151F] text-ink border border-white/10 font-sans"
                        >
                          {label}
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="text-center py-12 text-ink-muted">
              <AlertCircle className="w-6 h-6 mx-auto mb-2 text-ink-subtle" />
              Không tìm thấy thông tin căn cứ pháp lý này.
            </div>
          )}
        </div>

        {/* Modal Footer (No technical Vector ID) */}
        <div className="p-4 border-t border-white/10 bg-[#111722] flex items-center justify-between flex-shrink-0">
          <span className="text-xs text-ink-muted hidden sm:inline">
            Cơ sở dữ liệu VBPL & TTHC Quốc gia
          </span>

          <div className="flex items-center gap-2 ml-auto">
            {(detail?.document_info?.source_url || detail?.procedure_info?.source_url) && (
              <a
                href={detail?.document_info?.source_url || detail?.procedure_info?.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy hover:bg-navy-hover text-white text-xs font-medium transition shadow-subtle"
              >
                <span>Xem văn bản gốc (VBPL/DVC)</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}

            <button
              onClick={onClose}
              className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white text-xs font-medium transition"
            >
              Đóng
            </button>
          </div>
        </div>

      </div>
    </div>
  );
};
