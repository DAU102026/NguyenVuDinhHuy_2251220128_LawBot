from django.contrib import admin
from chatbot.models import ChatSession, ChatMessage


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    readonly_fields = ('sender', 'content', 'rewritten_query', 'sources', 'timing', 'created_at')
    can_delete = True


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ('title', 'session_id', 'created_at', 'updated_at')
    search_fields = ('title', 'session_id')
    readonly_fields = ('session_id', 'created_at', 'updated_at')
    inlines = [ChatMessageInline]


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'session', 'sender', 'short_content', 'created_at')
    list_filter = ('sender', 'created_at')
    search_fields = ('content', 'rewritten_query')
    readonly_fields = ('created_at',)

    def short_content(self, obj):
        return obj.content[:60] + '...' if len(obj.content) > 60 else obj.content
    short_content.short_description = 'Nội dung tóm tắt'
