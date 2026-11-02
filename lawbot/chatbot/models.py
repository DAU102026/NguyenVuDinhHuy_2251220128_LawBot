import uuid
from django.db import models
from core.models import DocumentChunk


class ChatSession(models.Model):
    """Phiên trò chuyện của người dùng với LawBot AI."""
    objects = models.Manager()
    session_id = models.CharField(
        'Mã phiên', max_length=64, unique=True, default=uuid.uuid4, editable=False
    )
    title = models.CharField(
        'Tiêu đề hội thoại', max_length=255, default='Cuộc trò chuyện mới'
    )
    created_at = models.DateTimeField('Thời điểm tạo', auto_now_add=True)
    updated_at = models.DateTimeField('Thời điểm cập nhật', auto_now=True)

    class Meta:
        verbose_name = 'Phiên trò chuyện'
        verbose_name_plural = 'Các phiên trò chuyện'
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.title} ({str(self.session_id)[:8]})"


class ChatMessage(models.Model):
    """Tin nhắn trong phiên trò chuyện (hỗ trợ lưu vết căn cứ pháp lý & truy vấn chuẩn hóa)."""
    objects = models.Manager()
    SENDER_CHOICES = [
        ('user', 'Người dùng'),
        ('bot', 'LawBot AI'),
    ]

    session = models.ForeignKey(
        ChatSession, on_delete=models.CASCADE, related_name='messages', verbose_name='Phiên chat'
    )
    sender = models.CharField('Người gửi', max_length=20, choices=SENDER_CHOICES)
    content = models.TextField('Nội dung')
    rewritten_query = models.TextField('Truy vấn chuẩn hóa', blank=True, null=True)
    sources = models.JSONField('Danh sách căn cứ pháp lý', default=list, blank=True)
    timing = models.JSONField('Thời gian xử lý (ms)', default=dict, blank=True)
    rating = models.SmallIntegerField(
        'Đánh giá phản hồi', null=True, blank=True,
        choices=[(1, 'Hữu ích / Like'), (-1, 'Chưa chính xác / Dislike')]
    )
    feedback_comment = models.TextField('Ý kiến đóng góp', blank=True, default='')
    created_at = models.DateTimeField('Thời điểm gửi', auto_now_add=True)

    class Meta:
        verbose_name = 'Tin nhắn'
        verbose_name_plural = 'Các tin nhắn'
        ordering = ['created_at']

    def __str__(self):
        return f"[{self.sender}] {str(self.content)[:50]}..."
