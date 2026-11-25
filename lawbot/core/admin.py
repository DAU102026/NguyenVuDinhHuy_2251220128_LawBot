"""
Cấu hình giao diện Quản trị Django Admin cho LawBot AI (Core App).
Bao gồm:
- Quản lý Văn bản Pháp luật (LegalDocument) + Tự động băm đoạn (Chunking) & Sinh Vector (Embedding).
- Quản lý Thủ tục Dịch vụ công (Procedure), Bước thực hiện (ProcedureStep), Căn cứ pháp lý (ProcedureDocument).
- Quản lý Kho Vector & Đoạn trích (DocumentChunk).
"""

import logging
import time

from django.contrib import admin, messages
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils import timezone
from django.urls import reverse
from django.db import models
from .models import LegalDocument, Procedure, ProcedureStep, ProcedureDocument, DocumentChunk
from .chunking import chunk_procedure
from .indexing import rebuild_document_chunks, rebuild_procedure_chunks

logger = logging.getLogger(__name__)


class ProcedureStepInline(admin.TabularInline):
    """Trình tự các bước thực hiện TTHC."""
    model = ProcedureStep
    extra = 1
    fields = ('step_order', 'title', 'description', 'note')


class ProcedureDocumentInline(admin.TabularInline):
    """Căn cứ pháp lý của TTHC."""
    model = ProcedureDocument
    extra = 1
    fields = ('document', 'note')
    autocomplete_fields = ('document',)


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = (
        'document_number',
        'title_display',
        'document_type_badge',
        'status_badge',
        'chunk_count_badge',
        'effective_date',
        'last_checked_display',
        'created_at',
    )
    list_filter = ('status', 'document_type', 'effective_date', 'last_checked_at', 'created_at')
    search_fields = ('document_number', 'title', 'content')
    readonly_fields = ('created_at', 'updated_at', 'chunk_count_badge', 'chunk_list_link')
    list_per_page = 25
    show_full_result_count = False
    actions = ['action_mark_active', 'action_mark_expired', 'action_chunk_and_embed']

    fieldsets = (
        ('Thông tin định danh văn bản', {
            'fields': (
                ('document_number', 'document_type'),
                'title',
                ('status', 'effective_date', 'issued_date'),
                ('uploaded_by', 'replaced_by'),
                'last_checked_at',
                'source_url',
            )
        }),
        ('Nội dung toàn văn', {
            'fields': ('content',),
            'classes': ('collapse',),
        }),
        ('Thống kê & Quản lý Chunks', {
            'fields': (('chunk_count_badge', 'chunk_list_link'), ('created_at', 'updated_at')),
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(chunk_count=models.Count('chunks'))

    def last_checked_display(self, obj):
        if not obj.last_checked_at:
            return mark_safe('<span style="color:#ef4444; font-weight:bold;">⚠ Chưa rà soát</span>')
        days = (timezone.now() - obj.last_checked_at).days
        date_str = obj.last_checked_at.strftime('%d/%m/%Y')
        if days > 90:
            return format_html(
                '<span style="background:#fef3c7; color:#b45309; border:1px solid #fcd34d; padding:2px 6px; border-radius:4px; font-weight:600;" title="{} ngày chưa rà soát">'
                '⚠ Cần rà soát (&gt;90 ngày)</span><br><small style="color:#6b7280;">{}</small>',
                days, date_str,
            )
        return format_html('<span style="color:#059669;">✔ {}</span>', date_str)
    last_checked_display.short_description = 'Lần rà soát'

    def title_display(self, obj):
        return (obj.title[:75] + '...') if len(obj.title) > 75 else obj.title
    title_display.short_description = 'Tên văn bản'

    def document_type_badge(self, obj):
        colors = {
            'Luật': '#3b82f6',
            'Nghị định': '#8b5cf6',
            'Thông tư': '#06b6d4',
            'Quyết định': '#64748b',
        }
        bg = colors.get(obj.document_type, '#6b7280')
        return format_html(
            '<span style="background:{}; color:#fff; padding:3px 8px; border-radius:12px; font-size:11px; font-weight:600;">'
            '{}</span>',
            bg, obj.document_type,
        )
    document_type_badge.short_description = 'Loại VB'

    def status_badge(self, obj):
        colors = {
            'active': ('#ecfdf5', '#059669', '✔ Còn hiệu lực'),
            'partially_expired': ('#fffbeb', '#d97706', '⚠ Hết HL một phần'),
            'expired': ('#fef2f2', '#dc2626', '✖ Hết hiệu lực'),
            'Còn hiệu lực': ('#ecfdf5', '#059669', '✔ Còn hiệu lực'),
            'Hết hiệu lực': ('#fef2f2', '#dc2626', '✖ Hết hiệu lực'),
            'Sắp hết hiệu lực': ('#fffbeb', '#d97706', '⚠ Sắp hết HL'),
        }
        bg, fg, label = colors.get(obj.status, ('#f3f4f6', '#4b5563', obj.status))
        return format_html(
            '<span style="background:{}; color:{}; border:1px solid {}; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600;">'
            '{}</span>',
            bg, fg, fg, label,
        )
    status_badge.short_description = 'Hiệu lực'

    def chunk_count_badge(self, obj):
        count = getattr(obj, 'chunk_count', 0)
        if count > 0:
            return format_html(
                '<span style="background:#e0e7ff; color:#3730a3; padding:2px 8px; border-radius:10px; font-weight:bold; font-size:11px;">'
                '{} Chunks</span>',
                count,
            )
        return mark_safe(
            '<span style="background:#fee2e2; color:#991b1b; padding:2px 8px; border-radius:10px; font-size:11px;">'
            '0 Chunk</span>'
        )
    chunk_count_badge.short_description = 'Số Chunks'

    def chunk_list_link(self, obj):
        if not obj.pk:
            return "—"
        count = getattr(obj, 'chunk_count', 0)
        url = reverse('admin:core_documentchunk_changelist') + f'?legal_document__id__exact={obj.id}'
        return format_html(
            '<a href="{}" style="background:#2563eb; color:#fff; padding:6px 14px; border-radius:6px; font-weight:600; text-decoration:none; display:inline-block;">'
            '🔍 Xem &amp; Quản lý toàn bộ {} Chunks của văn bản này ➔</a>',
            url, count,
        )
    chunk_list_link.short_description = 'Kho Chunks văn bản'

    # ------------------ Custom Actions ------------------
    @admin.action(description='✔ Đánh dấu: Còn hiệu lực (active)')
    def action_mark_active(self, request, queryset):
        updated = queryset.update(status='active')
        self.message_user(request, f'Đã cập nhật trạng thái "active" cho {updated} văn bản.', messages.SUCCESS)

    @admin.action(description='✖ Đánh dấu: Hết hiệu lực (expired)')
    def action_mark_expired(self, request, queryset):
        updated = queryset.update(status='expired')
        self.message_user(request, f'Đã cập nhật trạng thái "expired" cho {updated} văn bản.', messages.WARNING)

    @admin.action(description='⚡ Tự động Cắt đoạn (Chunking) & Sinh Vector Embedding')
    def action_chunk_and_embed(self, request, queryset):
        start = time.time()
        total_created = 0
        for doc in queryset:
            def log_progress(batch, total_batches, done, number=doc.document_number):
                logger.info('[%s] [Batch %d/%d - Đã sinh vector %d chunks]', number, batch, total_batches, done)

            total_created += rebuild_document_chunks(doc, progress=log_progress)
        elapsed = round(time.time() - start, 1)
        self.message_user(
            request,
            f'Đã cắt và nhúng vector {total_created} chunks cho {queryset.count()} văn bản '
            f'trong {elapsed} giây và lưu vào pgvector (chunk cũ của các văn bản này đã được thay thế).',
            messages.SUCCESS
        )


@admin.register(Procedure)
class ProcedureAdmin(admin.ModelAdmin):
    list_display = (
        'name_display',
        'procedure_code',
        'category_badge',
        'level_badge',
        'steps_count_badge',
        'created_at',
    )
    list_filter = ('category', 'level', 'created_at')
    search_fields = ('name', 'procedure_code', 'submission_place', 'fee')
    list_per_page = 25
    inlines = [ProcedureStepInline, ProcedureDocumentInline]

    fieldsets = (
        ('Thông tin định danh', {
            'fields': (('name', 'procedure_code'), ('category', 'level'), 'created_by')
        }),
        ('Mô tả & Thành phần hồ sơ', {
            'fields': ('description', 'required_docs', 'required_documents')
        }),
        ('Thực hiện & Lệ phí', {
            'fields': (('submission_place', 'fee'), 'processing_time')
        }),
        ('Trình tự & Căn cứ', {
            'fields': ('steps', 'legal_basis', 'raw_text')
        }),
        ('Nguồn dữ liệu', {
            'fields': (('source_url', 'source_file'),)
        }),
    )

    def save_related(self, request, form, formsets, change):
        """
        Sau khi lưu thủ tục (kể cả các bước ở inline), dựng lại chunk RAG để chatbot dùng ngay nội dung mới
        (FR-10). Chunk cùng phần được cập nhật tại chỗ nên trích dẫn cũ không bị mất.
        """
        super().save_related(request, form, formsets, change)
        proc = form.instance
        try:
            total = rebuild_procedure_chunks(proc)
            self.message_user(request, f'Đã cập nhật dữ liệu tra cứu cho thủ tục: {total} đoạn (chunk).', messages.SUCCESS)
        except Exception as e:
            logger.error("Không dựng lại được chunk cho TTHC %s: %s", proc.pk, e)
            self.message_user(
                request,
                'Đã lưu thủ tục nhưng chưa cập nhật được dữ liệu tra cứu (lỗi sinh vector). Vui lòng bấm Lưu lại sau.',
                messages.WARNING,
            )

    def name_display(self, obj):
        return (obj.name[:65] + '...') if len(obj.name) > 65 else obj.name
    name_display.short_description = 'Tên thủ tục hành chính'

    def category_badge(self, obj):
        colors = {
            'Hộ tịch': '#059669',
            'Đất đai': '#d97706',
            'Lao động': '#2563eb',
            'Bảo hiểm': '#7c3aed',
        }
        bg = colors.get(obj.category, '#4b5563')
        return format_html(
            '<span style="background:{}; color:#fff; padding:2px 8px; border-radius:10px; font-size:11px; font-weight:600;">'
            '{}</span>',
            bg, obj.category,
        )
    category_badge.short_description = 'Lĩnh vực'

    def level_badge(self, obj):
        lvl = str(obj.level or "—")
        return format_html('<span style="color:#374151; font-weight:500;">{}</span>', lvl)
    level_badge.short_description = 'Cấp thực hiện'

    def steps_count_badge(self, obj):
        count = obj.step_items.count()
        return format_html('<span style="font-weight:600;">{} bước</span>', count)
    steps_count_badge.short_description = 'Quy trình'


@admin.register(ProcedureStep)
class ProcedureStepAdmin(admin.ModelAdmin):
    list_display = ('procedure', 'step_order', 'title', 'note')
    list_filter = ('procedure__category',)
    search_fields = ('title', 'description', 'procedure__name')
    ordering = ('procedure', 'step_order')


@admin.register(ProcedureDocument)
class ProcedureDocumentAdmin(admin.ModelAdmin):
    list_display = ('procedure', 'document', 'note')
    search_fields = ('procedure__name', 'document__title', 'document__document_number')


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'source_link',
        'chunk_type_badge',
        'reference',
        'content_preview',
        'validity_badge',
        'embedding_status',
    )
    list_filter = ('chunk_type', 'created_at')
    search_fields = ('reference', 'content')
    list_per_page = 30
    show_full_result_count = False

    def source_link(self, obj):
        if obj.legal_document:
            url = reverse('admin:core_legaldocument_change', args=[obj.legal_document.id])
            title = obj.legal_document.document_number
            return format_html('<a href="{}" style="color:#2563eb; font-weight:600;">📜 {}</a>', url, title)
        elif obj.procedure:
            url = reverse('admin:core_procedure_change', args=[obj.procedure.id])
            title = obj.procedure.name[:35]
            return format_html('<a href="{}" style="color:#059669; font-weight:600;">📋 {}...</a>', url, title)
        return "—"
    source_link.short_description = 'Nguồn gốc'

    def chunk_type_badge(self, obj):
        if obj.chunk_type == 'law':
            return mark_safe('<span style="background:#dbeafe; color:#1e40af; padding:2px 6px; border-radius:8px; font-size:10px; font-weight:600;">LUẬT</span>')
        return mark_safe('<span style="background:#dcfce7; color:#166534; padding:2px 6px; border-radius:8px; font-size:10px; font-weight:600;">TTHC</span>')
    chunk_type_badge.short_description = 'Loại'

    def content_preview(self, obj):
        text = str(obj.content or "")
        return (text[:80] + '...') if len(text) > 80 else text
    content_preview.short_description = 'Nội dung trích đoạn'

    def validity_badge(self, obj):
        val = (obj.metadata or {}).get('validity_status', 'active')
        if val == 'repealed':
            return mark_safe('<span style="background:#fee2e2; color:#991b1b; padding:2px 6px; border-radius:8px; font-size:10px; font-weight:bold;">BÃI BỎ</span>')
        elif val == 'amended':
            return mark_safe('<span style="background:#fef3c7; color:#92400e; padding:2px 6px; border-radius:8px; font-size:10px; font-weight:bold;">SỬA ĐỔI</span>')
        return mark_safe('<span style="background:#f0fdf4; color:#166534; padding:2px 6px; border-radius:8px; font-size:10px;">HIỆU LỰC</span>')
    validity_badge.short_description = 'Hiệu lực điều khoản'

    def embedding_status(self, obj):
        if obj.embedding is not None:
            return mark_safe('<span style="color:#16a34a; font-weight:bold;">✔ 1024d</span>')
        return mark_safe('<span style="color:#dc2626; font-weight:bold;">✖ Chưa nhúng</span>')
    embedding_status.short_description = 'Vector pgvector'
