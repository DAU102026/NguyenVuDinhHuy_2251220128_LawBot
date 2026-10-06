"""Admin configuration cho Lawbot models."""

from django.contrib import admin
from .models import LegalDocument, Procedure, DocumentChunk


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = ['document_number', 'title', 'document_type', 'status', 'created_at']
    list_filter = ['document_type', 'status']
    search_fields = ['title', 'document_number', 'content']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(Procedure)
class ProcedureAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'level', 'processing_time', 'fee']
    list_filter = ['category', 'level']
    search_fields = ['name', 'procedure_code', 'required_documents']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = ['reference', 'chunk_type', 'get_source', 'created_at']
    list_filter = ['chunk_type']
    search_fields = ['content', 'reference']

    def get_source(self, obj):
        return obj.legal_document or obj.procedure
    get_source.short_description = 'Nguồn'
