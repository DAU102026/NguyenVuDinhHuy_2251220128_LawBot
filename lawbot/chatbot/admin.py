"""
Cấu hình giao diện Quản trị Django Admin cho LawBot AI (Chatbot App).
Bao gồm:
- Quản lý Phiên trò chuyện (ChatSession / Conversation).
- Giám sát Tin nhắn & Log RAG: Rewritten Query, Căn cứ pháp lý, Timing, Confidence Score, Unanswered.
- Quản lý Căn cứ trích dẫn (Citation).
- Quản lý Ý kiến phản hồi & Like/Dislike (Feedback).
"""

from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.db import models
from chatbot.models import ChatSession, ChatMessage, Citation, Feedback


class ChatMessageInline(admin.TabularInline):
    """Xem nhanh các lượt tin nhắn trong phiên chat."""
    model = ChatMessage
    extra = 0
    fields = ('sender_badge', 'short_content', 'rewritten_preview', 'confidence_badge', 'timing_preview', 'created_at')
    readonly_fields = ('sender_badge', 'short_content', 'rewritten_preview', 'confidence_badge', 'timing_preview', 'created_at')
    can_delete = True
    show_change_link = True

    @admin.display(description='Bên gửi')
    def sender_badge(self, obj):
        if str(obj.role or obj.sender) in ('user',):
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

    @admin.display(description='Độ tin cậy')
    def confidence_badge(self, obj):
        score = obj.confidence_score
        if score >= 0.20:
            return format_html(f'<span style="color:#059669; font-weight:600;">{score:.3f}</span>')
        elif score > 0:
            return format_html(f'<span style="color:#dc2626; font-weight:600;">⚠ {score:.3f}</span>')
        return "—"

    @admin.display(description='Độ trễ')
    def timing_preview(self, obj):
        timing = obj.timing or {}
        if not timing:
            return "—"
        total = timing.get('total_ms', 0)
        return format_html(f'<span style="font-weight:600; color:#d97706;">⚡ {total} ms</span>')


class CitationInline(admin.TabularInline):
    """Căn cứ trích dẫn của tin nhắn."""
    model = Citation
    extra = 0
    readonly_fields = ('chunk', 'article_reference', 'relevance_score', 'match_type', 'created_at')
    can_delete = False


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
        'intent_badge',
        'short_content',
        'confidence_badge',
        'unanswered_badge',
        'sources_count_badge',
        'rating_badge',
        'created_at',
    )
    list_filter = ('role', 'sender', 'intent', 'is_unanswered', 'is_resolved', 'rating', 'created_at')
    search_fields = ('content', 'rewritten_query', 'feedback_comment')
    list_select_related = ('session',)
    list_per_page = 25
    show_full_result_count = False
    inlines = [CitationInline]
    readonly_fields = (
        'session_link',
        'sender_badge',
        'content',
        'rewritten_query',
        'confidence_score',
        'is_unanswered',
        'is_resolved',
        'formatted_sources',
        'formatted_timing',
        'rating_badge',
        'feedback_comment',
        'created_at',
    )

    fieldsets = (
        ('Thông tin chung', {
            'fields': (
                ('session_link', 'sender_badge'),
                ('confidence_score', 'is_unanswered', 'is_resolved'),
                ('rating_badge', 'feedback_comment'),
                'created_at',
            )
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

    @admin.display(description='Bên gửi')
    def sender_badge(self, obj):
        role = obj.role or obj.sender
        if role == 'user':
            return format_html('<span style="background:#3b82f6; color:#fff; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">👤 Người dân</span>')
        return format_html('<span style="background:#8b5cf6; color:#fff; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">🤖 LawBot</span>')

    @admin.display(description='Ý định (Intent)')
    def intent_badge(self, obj):
        intent = getattr(obj, 'intent', '') or 'legal'
        color_map = {
            'legal': ('#dbeafe', '#1d4ed8', '⚖ Pháp lý'),
            'greeting': ('#dcfce7', '#15803d', '👋 Chào hỏi'),
            'thanks': ('#fef3c7', '#b45309', '🙏 Cảm ơn'),
            'bye': ('#f3e8ff', '#7e22ce', '🙋 Tạm biệt'),
            'about': ('#e0e7ff', '#4338ca', 'ℹ Giới thiệu'),
            'ack': ('#f1f5f9', '#475569', '👌 Xác nhận'),
        }
        bg, fg, label = color_map.get(intent, ('#f3f4f6', '#374151', intent))
        return format_html(f'<span style="background:{bg}; color:{fg}; padding:2px 8px; border-radius:10px; font-weight:600; font-size:11px;">{label}</span>')

    @admin.display(description='Nội dung tóm tắt')
    def short_content(self, obj):
        text = str(obj.content or "")
        return (text[:80] + '...') if len(text) > 80 else text

    @admin.display(description='Độ tin cậy')
    def confidence_badge(self, obj):
        score = obj.confidence_score
        if score >= 0.20:
            return format_html(f'<span style="color:#059669; font-weight:bold;">{score:.3f}</span>')
        elif score > 0:
            return format_html(f'<span style="color:#dc2626; font-weight:bold;">⚠ {score:.3f}</span>')
        return "—"

    @admin.display(description='Trạng thái trả lời')
    def unanswered_badge(self, obj):
        if obj.is_unanswered:
            status = '✔ Đã xử lý' if obj.is_resolved else '⚠ Chưa giải quyết'
            color = '#15803d' if obj.is_resolved else '#b91c1c'
            bg = '#dcfce7' if obj.is_resolved else '#fee2e2'
            return format_html(f'<span style="background:{bg}; color:{color}; padding:2px 6px; border-radius:6px; font-size:10px; font-weight:bold;">{status}</span>')
        return "—"

    @admin.display(description='Số căn cứ RAG')
    def sources_count_badge(self, obj):
        sources = obj.sources or []
        count = len(sources)
        if count > 0:
            return format_html(f'<span style="font-weight:bold; color:#2563eb;">📚 {count}</span>')
        return "—"

    @admin.display(description='Đánh giá')
    def rating_badge(self, obj):
        if obj.rating == 1:
            return format_html('<span style="background:#ecfdf5; color:#059669; padding:2px 8px; border-radius:12px; font-weight:600; font-size:11px;">👍 Hữu ích</span>')
        elif obj.rating == -1:
            return format_html('<span style="background:#fef2f2; color:#dc2626; padding:2px 8px; border-radius:12px; font-weight:600; font-size:11px;">👎 Chưa chính xác</span>')
        return format_html('<span style="color:#9ca3af; font-size:11px;">Chưa đánh giá</span>')

    @admin.display(description='Chi tiết Căn cứ pháp lý (JSON formatted)')
    def formatted_sources(self, obj):
        sources = obj.sources or []
        if not sources:
            return "Không có trích dẫn căn cứ."
        html_parts = ['<div style="display:flex; flex-direction:column; gap:8px;">']
        for s in sources:
            score = s.get('score', 0)
            ref = s.get('reference', '')
            title = s.get('source_title', '')
            snippet = s.get('snippet', '')
            html_parts.append(
                f'<div style="background:#f8fafc; border-left:3px solid #3b82f6; padding:8px 12px; border-radius:4px;">'
                f'<div style="font-weight:600; color:#1e293b;">{ref} — <span style="color:#64748b;">{title}</span> (Score: {score})</div>'
                f'<div style="color:#475569; font-size:12px; margin-top:4px;">{snippet}</div>'
                f'</div>'
            )
        html_parts.append('</div>')
        return format_html("".join(html_parts))

    @admin.display(description='Chi tiết Thời gian xử lý')
    def formatted_timing(self, obj):
        timing = obj.timing or {}
        if not timing:
            return "Chưa ghi nhận thời gian."
        return format_html(
            f'<table style="width:100%; max-width:400px; border-collapse:collapse; font-size:12px;">'
            f'<tr><td style="padding:4px; font-weight:600;">1. Query Rewriter:</td><td style="padding:4px;">{timing.get("rewriter_ms", 0)} ms</td></tr>'
            f'<tr><td style="padding:4px; font-weight:600;">2. Retriever (BGE-M3):</td><td style="padding:4px;">{timing.get("retriever_ms", 0)} ms</td></tr>'
            f'<tr><td style="padding:4px; font-weight:600;">3. Reranker (Cross-Encoder):</td><td style="padding:4px;">{timing.get("reranker_ms", 0)} ms</td></tr>'
            f'<tr><td style="padding:4px; font-weight:600;">4. LLM Generation:</td><td style="padding:4px;">{timing.get("llm_ms", 0)} ms</td></tr>'
            f'<tr style="border-top:1px solid #cbd5e1; font-weight:bold; color:#d97706;"><td style="padding:4px;">TỔNG THỜI GIAN:</td><td style="padding:4px;">{timing.get("total_ms", 0)} ms</td></tr>'
            f'</table>'
        )


@admin.register(Citation)
class CitationAdmin(admin.ModelAdmin):
    list_display = ('id', 'message_link', 'chunk_link', 'article_reference', 'relevance_score', 'match_type', 'created_at')
    search_fields = ('article_reference', 'message__content')
    list_filter = ('match_type', 'created_at')
    ordering = ('-created_at',)

    def message_link(self, obj):
        url = reverse('admin:chatbot_chatmessage_change', args=[obj.message_id])
        return format_html(f'<a href="{url}">Tin nhắn #{obj.message_id}</a>')
    message_link.short_description = 'Tin nhắn'

    def chunk_link(self, obj):
        if obj.chunk_id is None:
            return 'Đã xóa'
        url = reverse('admin:core_documentchunk_change', args=[obj.chunk_id])
        return format_html(f'<a href="{url}">Chunk #{obj.chunk_id}</a>')
    chunk_link.short_description = 'Chunk'


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('id', 'feedback_type', 'rating_badge', 'comment_preview', 'session_token_short', 'created_at')
    list_filter = ('feedback_type', 'rating', 'created_at')
    search_fields = ('comment', 'session_token')
    ordering = ('-created_at',)

    def rating_badge(self, obj):
        if obj.rating == 1:
            return format_html('<span style="color:#059669; font-weight:bold;">👍 Like</span>')
        elif obj.rating == -1:
            return format_html('<span style="color:#dc2626; font-weight:bold;">👎 Dislike</span>')
        return "—"
    rating_badge.short_description = 'Đánh giá'

    def comment_preview(self, obj):
        text = str(obj.comment or "")
        return (text[:60] + '...') if len(text) > 60 else text
    comment_preview.short_description = 'Nội dung góp ý'

    def session_token_short(self, obj):
        token = str(obj.session_token or "")
        return f"{token[:8]}..." if token else "—"
    session_token_short.short_description = 'Phiên'
