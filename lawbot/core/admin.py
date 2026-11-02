"""
Cấu hình giao diện Quản trị Django Admin cho LawBot AI (Core App).
Bao gồm:
- Quản lý Văn bản Pháp luật (LegalDocument) + Tự động băm đoạn (Chunking) & Sinh Vector (Embedding).
- Quản lý Thủ tục Dịch vụ công (Procedure).
- Quản lý Kho Vector & Đoạn trích (DocumentChunk).
"""

from django.contrib import admin, messages
from django.utils.html import format_html
from django.urls import reverse
from django.db import models
from .models import LegalDocument, Procedure, DocumentChunk
from .chunking import chunk_legal_document, chunk_procedure


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = (
        'document_number',
        'title_display',
        'document_type_badge',
        'status_badge',
        'chunk_count_badge',
        'effective_date',
        'created_at',
    )
    list_filter = ('status', 'document_type', 'effective_date', 'created_at')
    search_fields = ('document_number', 'title', 'content')
    readonly_fields = ('created_at', 'updated_at', 'chunk_count_badge', 'chunk_list_link')
    list_per_page = 25
    show_full_result_count = False
    actions = ['action_mark_active', 'action_mark_expired', 'action_chunk_and_embed']

    fieldsets = (
        ('Thông tin định danh văn bản', {
            'fields': (('document_number', 'document_type'), 'title', ('status', 'effective_date'), 'source_url')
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
            f'<span style="background:{bg}; color:#fff; padding:3px 8px; border-radius:12px; font-size:11px; font-weight:600;">'
            f'{obj.document_type}</span>'
        )
    document_type_badge.short_description = 'Loại VB'

    def status_badge(self, obj):
        colors = {
            'Còn hiệu lực': ('#ecfdf5', '#059669', '✔ Còn hiệu lực'),
            'Hết hiệu lực': ('#fef2f2', '#dc2626', '✖ Hết hiệu lực'),
            'Sắp hết hiệu lực': ('#fffbeb', '#d97706', '⚠ Sắp hết HL'),
        }
        bg, fg, label = colors.get(obj.status, ('#f3f4f6', '#4b5563', obj.status))
        return format_html(
            f'<span style="background:{bg}; color:{fg}; border:1px solid {fg}; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600;">'
            f'{label}</span>'
        )
    status_badge.short_description = 'Hiệu lực'

    def chunk_count_badge(self, obj):
        count = getattr(obj, 'chunk_count', 0)
        if count > 0:
            return format_html(
                f'<span style="background:#e0e7ff; color:#3730a3; padding:2px 8px; border-radius:10px; font-weight:bold; font-size:11px;">'
                f'{count} Chunks</span>'
            )
        return format_html(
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
            f'<a href="{url}" style="background:#2563eb; color:#fff; padding:6px 14px; border-radius:6px; font-weight:600; text-decoration:none; display:inline-block;">'
            f'🔍 Xem & Quản lý toàn bộ {count} Chunks của văn bản này ➔</a>'
        )
    chunk_list_link.short_description = 'Kho Chunks văn bản'

    # ------------------ Custom Actions ------------------
    @admin.action(description='✔ Đánh dấu: Còn hiệu lực')
    def action_mark_active(self, request, queryset):
        updated = queryset.update(status='Còn hiệu lực')
        self.message_user(request, f'Đã cập nhật trạng thái "Còn hiệu lực" cho {updated} văn bản.', messages.SUCCESS)

    @admin.action(description='✖ Đánh dấu: Hết hiệu lực')
    def action_mark_expired(self, request, queryset):
        updated = queryset.update(status='Hết hiệu lực')
        self.message_user(request, f'Đã cập nhật trạng thái "Hết hiệu lực" cho {updated} văn bản.', messages.WARNING)

    @admin.action(description='⚡ Tự động Cắt đoạn (Chunking) & Sinh Vector Embedding')
    def action_chunk_and_embed(self, request, queryset):
        from .embedding import get_embeddings_batch
        total_created = 0
        for doc in queryset:
            doc.chunks.all().delete()
            chunks_data = chunk_legal_document(doc.content, doc.id)
            if not chunks_data:
                continue
            texts = [c['content'] for c in chunks_data]
            embeddings = get_embeddings_batch(texts, batch_size=32)
            chunk_objs = []
            for c_data, emb in zip(chunks_data, embeddings):
                chunk_objs.append(DocumentChunk(
                    legal_document=doc,
                    chunk_type='law',
                    content=c_data['content'],
                    reference=c_data['reference'],
                    embedding=emb,
                    metadata=c_data.get('metadata', {})
                ))
            DocumentChunk.objects.bulk_create(chunk_objs)
            total_created += len(chunk_objs)
        self.message_user(
            request,
            f'Thành công phân đoạn và sinh vector cho {queryset.count()} văn bản ({total_created} chunks mới lưu vào Supabase pgvector)!',
            messages.SUCCESS
        )


@admin.register(Procedure)
class ProcedureAdmin(admin.ModelAdmin):
    list_display = (
        'procedure_code',
        'name_display',
        'category_badge',
        'level',
        'fee_display',
        'processing_time',
        'chunk_count_badge',
        'updated_at',
    )
    list_filter = ('category', 'level', 'updated_at')
    search_fields = ('procedure_code', 'name', 'required_documents', 'steps')
    readonly_fields = ('created_at', 'updated_at', 'chunk_count_badge', 'chunk_list_link')
    list_per_page = 25
    show_full_result_count = False
    actions = ['action_chunk_and_embed_procedure']

    fieldsets = (
        ('Thông tin chung', {
            'fields': (('procedure_code', 'category'), 'name', ('level', 'submission_place'))
        }),
        ('Hồ sơ & Thời gian', {
            'fields': (('processing_time', 'fee'), 'required_documents', 'steps', 'legal_basis')
        }),
        ('Tài liệu đính kèm & Metadata', {
            'fields': ('source_file', 'source_url', ('chunk_count_badge', 'chunk_list_link'), ('created_at', 'updated_at')),
            'classes': ('collapse',),
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(chunk_count=models.Count('chunks'))

    def name_display(self, obj):
        return (obj.name[:70] + '...') if len(obj.name) > 70 else obj.name
    name_display.short_description = 'Tên thủ tục hành chính'

    def fee_display(self, obj):
        return (obj.fee[:30] + '...') if len(obj.fee) > 30 else (obj.fee or 'Miễn phí')
    fee_display.short_description = 'Lệ phí'

    def category_badge(self, obj):
        colors = {
            'Hộ tịch': '#0d9488',
            'Đất đai': '#b45309',
            'Lao động': '#4338ca',
            'Bảo hiểm': '#15803d',
        }
        bg = colors.get(obj.category, '#64748b')
        return format_html(
            f'<span style="background:{bg}; color:#fff; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600;">'
            f'{obj.category}</span>'
        )
    category_badge.short_description = 'Lĩnh vực'

    def chunk_count_badge(self, obj):
        count = getattr(obj, 'chunk_count', 0)
        return format_html(
            f'<span style="background:#e0e7ff; color:#3730a3; padding:2px 8px; border-radius:10px; font-weight:bold; font-size:11px;">'
            f'{count} Chunks</span>'
        )
    chunk_count_badge.short_description = 'Số Chunks'

    def chunk_list_link(self, obj):
        if not obj.pk:
            return "—"
        count = getattr(obj, 'chunk_count', 0)
        url = reverse('admin:core_documentchunk_changelist') + f'?procedure__id__exact={obj.id}'
        return format_html(
            f'<a href="{url}" style="background:#0d9488; color:#fff; padding:6px 14px; border-radius:6px; font-weight:600; text-decoration:none; display:inline-block;">'
            f'🔍 Xem & Quản lý toàn bộ {count} Chunks của thủ tục này ➔</a>'
        )
    chunk_list_link.short_description = 'Kho Chunks thủ tục'

    @admin.action(description='⚡ Tự động Cắt đoạn (Chunking) & Sinh Vector Embedding')
    def action_chunk_and_embed_procedure(self, request, queryset):
        from .embedding import get_embeddings_batch
        total_created = 0
        for proc in queryset:
            proc.chunks.all().delete()
            chunks_data = chunk_procedure(proc)
            if not chunks_data:
                continue
            texts = [c['content'] for c in chunks_data]
            embeddings = get_embeddings_batch(texts, batch_size=32)
            chunk_objs = []
            for c_data, emb in zip(chunks_data, embeddings):
                chunk_objs.append(DocumentChunk(
                    procedure=proc,
                    chunk_type='procedure',
                    content=c_data['content'],
                    reference=c_data['reference'],
                    embedding=emb,
                    metadata=c_data.get('metadata', {})
                ))
            DocumentChunk.objects.bulk_create(chunk_objs)
            total_created += len(chunk_objs)
        self.message_user(
            request,
            f'Thành công phân đoạn và sinh vector cho {queryset.count()} thủ tục ({total_created} chunks mới lưu vào pgvector)!',
            messages.SUCCESS
        )


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'reference_display',
        'chunk_type_badge',
        'source_link',
        'embedding_status',
        'short_content',
        'created_at',
    )
    list_filter = ('chunk_type', 'created_at')
    search_fields = ('reference', 'content', 'legal_document__title', 'procedure__name')
    readonly_fields = ('created_at', 'embedding_dimensions', 'source_link')
    list_select_related = ('legal_document', 'procedure')
    list_per_page = 25
    show_full_result_count = False

    def get_queryset(self, request):
        return super().get_queryset(request).defer('embedding').annotate(
            is_embedded=models.Case(
                models.When(embedding__isnull=False, then=models.Value(True)),
                default=models.Value(False),
                output_field=models.BooleanField()
            )
        )

    def reference_display(self, obj):
        return format_html(f'<strong>{obj.reference or "Đoạn trích"}</strong>')
    reference_display.short_description = 'Tham chiếu'

    def chunk_type_badge(self, obj):
        if obj.chunk_type == 'law':
            return format_html('<span style="background:#dbeafe; color:#1e40af; padding:2px 6px; border-radius:10px; font-size:11px;">Văn bản luật</span>')
        return format_html('<span style="background:#f3e8ff; color:#6b21a8; padding:2px 6px; border-radius:10px; font-size:11px;">Thủ tục DVC</span>')
    chunk_type_badge.short_description = 'Loại'

    def source_link(self, obj):
        if obj.legal_document_id:
            url = reverse('admin:core_legaldocument_change', args=[obj.legal_document_id])
            title = obj.legal_document.document_number or obj.legal_document.title[:30]
            return format_html(f'<a href="{url}" style="font-weight:600; color:#2563eb;">📜 {title}</a>')
        elif obj.procedure_id:
            url = reverse('admin:core_procedure_change', args=[obj.procedure_id])
            title = obj.procedure.name[:35]
            return format_html(f'<a href="{url}" style="font-weight:600; color:#0d9488;">📋 {title}...</a>')
        return "—"
    source_link.short_description = 'Nguồn văn bản'

    def embedding_status(self, obj):
        is_embedded = getattr(obj, 'is_embedded', False)
        if is_embedded:
            return format_html(
                '<span style="background:#10b981; color:#fff; padding:2px 6px; border-radius:10px; font-size:11px; font-weight:600;">'
                '✔ Đã nhúng (1024d)</span>'
            )
        return format_html(
            '<span style="background:#ef4444; color:#fff; padding:2px 6px; border-radius:10px; font-size:11px; font-weight:600;">'
            '✘ Chưa nhúng</span>'
        )
    embedding_status.short_description = 'Vector pgvector'

    def short_content(self, obj):
        text = obj.content or ""
        return (text[:90] + '...') if len(text) > 90 else text
    short_content.short_description = 'Nội dung trích đoạn'

    def embedding_dimensions(self, obj):
        if obj.embedding is not None:
            return "1024 chiều (BGE-M3)"
        return "Chưa có vector"
    embedding_dimensions.short_description = 'Kích thước vector'

