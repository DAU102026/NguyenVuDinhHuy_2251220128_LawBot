"""
Cấu hình giao diện Quản trị Django Admin cho LawBot AI (Chatbot App).
Bao gồm:
- Quản lý Phiên trò chuyện (ChatSession).
- Giám sát Tin nhắn & Log RAG: Soi câu hỏi đã chuẩn hóa (Rewritten Query), Trích dẫn Căn cứ pháp lý & Độ trễ (Timing breakdown).
"""

from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.db import models
from chatbot.models import ChatSession, ChatMessage


class ChatMessageInline(admin.TabularInline):
    """Xem nhanh các lượt tin nhắn trong phiên chat."""
    model = ChatMessage
    extra = 0
    fields = ('sender_badge', 'short_content', 'rewritten_preview', 'timing_preview', 'created_at')
    readonly_fields = ('sender_badge', 'short_content', 'rewritten_preview', 'timing_preview', 'created_at')
    can_delete = True
    show_change_link = True

    @admin.display(description='Bên gửi')
    def sender_badge(self, obj):
        if str(obj.sender) == 'user':
            return format_html('<span style="background:#3b82f6; color:#fff; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">👤 Người dân</span>')
        return format_html('<span style="background:#8b5cf6; color:#fff; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">🤖 LawBot</span>')

    @admin.display(description='Nội dung tin nhắn')
    def short_content(self, obj):
        text = str(obj.content or "")
        return (text[:100] + '...') if len(text) > 100 else text

    @admin.display(description='Query đã chuẩn hóa')
    def rewritten_preview(self, obj):
        if obj.rewritten_query:
            query_str = str(obj.rewritten_query)
            return format_html(f'<span style="color:#059669; font-style:italic;">"{query_str[:60]}..."</span>')
        return "—"

    @admin.display(description='Độ trễ')
    def timing_preview(self, obj):
        timing = obj.timing or {}
        if not timing:
            return "—"
        total = timing.get('total_ms', 0)
        return format_html(f'<span style="font-weight:600; color:#d97706;">⚡ {total} ms</span>')


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ('title', 'session_id_short', 'message_count_badge', 'created_at', 'updated_at')
    search_fields = ('title', 'session_id')
    readonly_fields = ('session_id', 'message_count_badge', 'created_at', 'updated_at')
    inlines = [ChatMessageInline]
    list_per_page = 25
    show_full_result_count = False

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(msg_count=models.Count('messages'))

    @admin.display(description='Mã phiên (UUID)')
    def session_id_short(self, obj):
        session_id_str = str(obj.session_id)
        return format_html(f'<code>{session_id_str[:12]}...</code>')

    @admin.display(description='Số lượng tin nhắn')
    def message_count_badge(self, obj):
        count = getattr(obj, 'msg_count', 0)
        return format_html(
            f'<span style="background:#e0e7ff; color:#3730a3; padding:2px 8px; border-radius:10px; font-weight:bold; font-size:11px;">'
            f'{count} tin nhắn</span>'
        )


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'session_link',
        'sender_badge',
        'short_content',
        'rewritten_badge',
        'timing_summary',
        'sources_count_badge',
        'rating_badge',
        'created_at',
    )
    list_filter = ('sender', 'rating', 'created_at')
    search_fields = ('content', 'rewritten_query', 'feedback_comment')
    list_select_related = ('session',)
    list_per_page = 25
    show_full_result_count = False
    readonly_fields = (
        'session_link',
        'sender_badge',
        'content',
        'rewritten_query',
        'formatted_sources',
        'formatted_timing',
        'rating_badge',
        'feedback_comment',
        'created_at',
    )

    fieldsets = (
        ('Thông tin chung', {
            'fields': (('session_link', 'sender_badge'), ('rating_badge', 'feedback_comment'), 'created_at')
        }),
        ('Nội dung tin nhắn & Tiền xử lý', {
            'fields': ('content', 'rewritten_query')
        }),
        ('Căn cứ pháp lý đã trích dẫn (RAG Sources)', {
            'fields': ('formatted_sources',)
        }),
        ('Đo lường độ trễ chi tiết từng công đoạn (Latency Monitor)', {
            'fields': ('formatted_timing',)
        }),
    )

    @admin.display(description='Phiên trò chuyện')
    def session_link(self, obj):
        url = reverse('admin:chatbot_chatsession_change', args=[obj.session.id])
        session_title = str(obj.session.title)
        return format_html(f'<a href="{url}" style="font-weight:600; color:#2563eb;">💬 {session_title[:30]}</a>')

    @admin.display(description='Người gửi')
    def sender_badge(self, obj):
        if str(obj.sender) == 'user':
            return format_html('<span style="background:#3b82f6; color:#fff; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">👤 Người dân</span>')
        return format_html('<span style="background:#8b5cf6; color:#fff; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">🤖 LawBot</span>')

    @admin.display(description='Nội dung tóm tắt')
    def short_content(self, obj):
        text = str(obj.content or "")
        return (text[:80] + '...') if len(text) > 80 else text

    @admin.display(description='Query Rewriter')
    def rewritten_badge(self, obj):
        if obj.rewritten_query:
            return format_html('<span style="background:#d1fae5; color:#065f46; padding:2px 6px; border-radius:8px; font-size:11px; font-weight:600;">✔ Đã chuẩn hóa</span>')
        return "—"

    @admin.display(description='Thời gian xử lý')
    def timing_summary(self, obj):
        timing = obj.timing or {}
        if not timing:
            return "—"
        total = timing.get('total_ms', 0)
        rerank = timing.get('rerank_ms', 0)
        return format_html(
            f'<span style="background:#fef3c7; color:#92400e; padding:2px 8px; border-radius:10px; font-size:11px; font-weight:600;">'
            f'⚡ Tổng: {total} ms (Rerank: {rerank} ms)</span>'
        )

    @admin.display(description='Căn cứ pháp lý')
    def sources_count_badge(self, obj):
        sources = obj.sources or []
        count = len(sources)
        if count > 0:
            return format_html(
                f'<span style="background:#e0e7ff; color:#3730a3; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">'
                f'📚 {count} Căn cứ</span>'
            )
        return "—"

    @admin.display(description='Phản hồi (Feedback)')
    def rating_badge(self, obj):
        if obj.rating == 1:
            return format_html('<span style="background:#dcfce7; color:#15803d; padding:2px 8px; border-radius:10px; font-weight:bold; font-size:11px;">👍 Hữu ích</span>')
        elif obj.rating == -1:
            return format_html('<span style="background:#fee2e2; color:#b91c1c; padding:2px 8px; border-radius:10px; font-weight:bold; font-size:11px;">👎 Chưa chuẩn</span>')
        return format_html('<span style="color:#94a3b8; font-size:11px;">Chưa đánh giá</span>')

    @admin.display(description='Chi tiết căn cứ pháp lý')
    def formatted_sources(self, obj):
        sources = obj.sources or []
        if not sources:
            return "Không có căn cứ pháp lý nào được đính kèm."
        html = '<div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:12px;">'
        for i, s in enumerate(sources, 1):
            ref = s.get('reference', 'Đoạn trích')
            doc_title = s.get('document_title', 'Văn bản')
            doc_num = s.get('document_number', '')
            score = s.get('rerank_score') or s.get('score', 0)
            score_str = f"{score * 100:.1f}%" if isinstance(score, (int, float)) and score <= 1 else f"{score:.2f}"
            html += f'''
            <div style="margin-bottom:8px; padding-bottom:8px; border-bottom:1px dashed #cbd5e1;">
                <strong>[{i}] {ref}</strong> — <em>{doc_title} ({doc_num})</em><br/>
                <span style="color:#059669; font-weight:600; font-size:12px;">Độ tương quan (Score): {score_str}</span>
            </div>
            '''
        html += '</div>'
        return format_html(html)

    @admin.display(description='Phân rã độ trễ (Latency Breakdown)')
    def formatted_timing(self, obj):
        timing = obj.timing or {}
        if not timing:
            return "Không có dữ liệu thời gian."
        html = f'''
        <table style="width:100%; border-collapse:collapse; background:#fff; border:1px solid #e2e8f0; border-radius:6px; overflow:hidden;">
            <tr style="background:#f1f5f9; text-align:left;">
                <th style="padding:6px 12px; border:1px solid #e2e8f0;">Công đoạn xử lý</th>
                <th style="padding:6px 12px; border:1px solid #e2e8f0;">Thời gian (ms)</th>
                <th style="padding:6px 12px; border:1px solid #e2e8f0;">Ghi chú</th>
            </tr>
            <tr>
                <td style="padding:6px 12px; border:1px solid #e2e8f0;">1. Chuẩn hóa câu hỏi (Query Rewriter)</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; font-weight:600;">{timing.get("rewrite_ms", 0)} ms</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; color:#64748b;">Gemini Flash API</td>
            </tr>
            <tr>
                <td style="padding:6px 12px; border:1px solid #e2e8f0;">2. Tìm kiếm Vector thô (Bi-Encoder)</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; font-weight:600;">{timing.get("retrieve_ms", 0)} ms</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; color:#64748b;">BGE-M3 + pgvector Cosine</td>
            </tr>
            <tr>
                <td style="padding:6px 12px; border:1px solid #e2e8f0;">3. Tái xếp hạng sâu (Reranker)</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; font-weight:600; color:#b45309;">{timing.get("rerank_ms", 0)} ms</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; color:#64748b;">bge-reranker-v2-m3</td>
            </tr>
            <tr>
                <td style="padding:6px 12px; border:1px solid #e2e8f0;">4. Dẫn chiếu chéo (Cross-reference)</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; font-weight:600;">{timing.get("cross_ref_ms", 0)} ms</td>
                <td style="padding:6px 12px; border:1px solid #e2e8f0; color:#64748b;">Regex & Topic Mapper</td>
            </tr>
            <tr style="background:#fef9c3; font-weight:bold;">
                <td style="padding:8px 12px; border:1px solid #e2e8f0;">TỔNG THỜI GIAN TIỀN TRUY VẤN</td>
                <td style="padding:8px 12px; border:1px solid #e2e8f0; color:#dc2626;">{timing.get("total_ms", 0)} ms</td>
                <td style="padding:8px 12px; border:1px solid #e2e8f0;">Trước khi stream token đầu tiên</td>
            </tr>
        </table>
        '''
        return format_html(html)
