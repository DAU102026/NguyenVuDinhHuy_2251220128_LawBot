"""
Models cho ứng dụng Chatbot & Phản hồi — theo Sơ đồ ERD Hình 3.3.

- ChatSession (Alias: Conversation): Phiên trò chuyện của người dân (sử dụng session_token UUID)
- ChatMessage (Alias: Message): Tin nhắn trong phiên (role: user/assistant, confidence_score, is_unanswered)
- Citation: Căn cứ pháp lý trích dẫn cho từng câu trả lời (message <-> chunk)
- Feedback: Ý kiến phản hồi & Like/Dislike (ẩn danh, không thu thập dữ liệu cá nhân BR-06)
"""

import uuid
from django.db import models
from core.models import DocumentChunk, LegalDocument


def generate_session_token() -> str:
    """Sinh mã bí mật của phiên (UUID v4). Chỉ trình duyệt tạo phiên mới biết mã này."""
    return str(uuid.uuid4())


class ChatSession(models.Model):
    """Phiên trò chuyện của người dùng với LawBot AI — Chuẩn hóa ERD CONVERSATION."""
    objects = models.Manager()

    session_id = models.CharField(
        'Mã phiên', max_length=64, unique=True, default=uuid.uuid4, editable=False
    )
    # Mã bí mật gửi qua header X-Session-Token; tách khỏi session_id (mã công khai trên URL).
    session_token = models.CharField(
        'Mã bí mật của phiên', max_length=64, unique=True, default=generate_session_token, editable=False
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


# Alias Conversation -> ChatSession theo ERD Đề cương
Conversation = ChatSession


class ChatMessage(models.Model):
    """
    Tin nhắn trong phiên trò chuyện — Chuẩn hóa ERD MESSAGE.
    Hỗ trợ lưu vết căn cứ pháp lý, độ tin cậy RAG, và câu hỏi chưa trả lời được (Unanswered).
    """
    objects = models.Manager()

    ROLE_CHOICES = [
        ('user', 'Người dùng'),
        ('assistant', 'LawBot AI (Assistant)'),
    ]

    SENDER_CHOICES = [
        ('user', 'Người dùng'),
        ('bot', 'LawBot AI'),
        ('assistant', 'LawBot AI (Assistant)'),
    ]

    INTENT_CHOICES = [
        ('legal', 'Tư vấn pháp lý'),
        ('greeting', 'Chào hỏi'),
        ('thanks', 'Cảm ơn'),
        ('bye', 'Tạm biệt'),
        ('about', 'Giới thiệu / Về bot'),
        ('ack', 'Xác nhận / Tiếp tục'),
    ]

    session = models.ForeignKey(
        ChatSession, on_delete=models.CASCADE, related_name='messages', verbose_name='Phiên chat'
    )
    sender = models.CharField('Người gửi', max_length=20, choices=SENDER_CHOICES, default='user')
    role = models.CharField('Vai trò', max_length=20, choices=ROLE_CHOICES, default='user')
    intent = models.CharField('Ý định (Intent)', max_length=20, choices=INTENT_CHOICES, default='legal', blank=True)
    content = models.TextField('Nội dung')
    rewritten_query = models.TextField('Truy vấn chuẩn hóa', blank=True, null=True)
    sources = models.JSONField('Danh sách căn cứ pháp lý', default=list, blank=True)
    timing = models.JSONField('Thời gian xử lý (ms)', default=dict, blank=True)
    confidence_score = models.FloatField('Điểm tin cậy (Confidence Score)', default=0.0)
    is_unanswered = models.BooleanField('Chưa trả lời được', default=False)
    is_resolved = models.BooleanField('Đã giải quyết', default=False)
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
        role_label = self.role or self.sender
        return f"[{role_label}] {str(self.content)[:50]}..."

    def save(self, *args, **kwargs):
        # Đồng bộ giữa role (ERD chuẩn) và sender (code cũ)
        if self.role == 'assistant' and self.sender == 'user':
            self.sender = 'bot'
        elif self.sender in ('bot', 'assistant') and self.role == 'user':
            self.role = 'assistant'
        elif self.sender == 'user' and not self.role:
            self.role = 'user'
        super().save(*args, **kwargs)

    @property
    def conversation(self):
        return self.session

    @conversation.setter
    def conversation(self, value):
        self.session = value


# Alias Message -> ChatMessage theo ERD Đề cương
Message = ChatMessage


class Citation(models.Model):
    """
    Căn cứ pháp lý trích dẫn cho từng câu trả lời của trợ lý — Chuẩn hóa ERD CITATION.
    """
    objects = models.Manager()

    message = models.ForeignKey(
        ChatMessage, on_delete=models.CASCADE,
        related_name='citations', verbose_name='Tin nhắn'
    )
    # SET_NULL: khi chunk bị xóa (cắt lại văn bản, xóa văn bản) vẫn giữ dòng trích dẫn và article_reference
    # để thống kê Citation Accuracy / match_type của các câu trả lời đã có không bị mất
    chunk = models.ForeignKey(
        DocumentChunk, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='citations', verbose_name='Đoạn trích dẫn'
    )
    article_reference = models.CharField('Tham chiếu điều khoản', max_length=255, blank=True)
    relevance_score = models.FloatField('Điểm tương quan (Relevance Score)', default=0.0)
    # marker: lấy từ ký hiệu [n] trong câu trả lời; article_match: đối chiếu dự phòng theo số Điều/Khoản (mục 3.6)
    MATCH_TYPE_CHOICES = [
        ('marker', 'Ký hiệu [n]'),
        ('article_match', 'Đối chiếu số Điều/Khoản'),
    ]
    match_type = models.CharField('Cách xác định căn cứ', max_length=20, choices=MATCH_TYPE_CHOICES, default='marker')
    created_at = models.DateTimeField('Thời điểm tạo', auto_now_add=True)

    class Meta:
        verbose_name = 'Trích dẫn căn cứ'
        verbose_name_plural = 'Các trích dẫn căn cứ'
        ordering = ['-relevance_score']

    def __str__(self):
        return f"Msg #{self.message_id} -> Chunk #{self.chunk_id} ({self.relevance_score:.4f})"


class Feedback(models.Model):
    """
    Ý kiến phản hồi và đánh giá từ công dân — Chuẩn hóa ERD FEEDBACK.
    Hỗ trợ cả MESSAGE_RATING và SYSTEM_FEEDBACK.
    Tuyệt đối không lưu dữ liệu định danh cá nhân (BR-06).
    """
    objects = models.Manager()

    FEEDBACK_TYPES = [
        ('MESSAGE_RATING', 'Đánh giá câu trả lời (Like/Dislike)'),
        ('SYSTEM_FEEDBACK', 'Góp ý hệ thống chung'),
    ]

    session_token = models.CharField('Mã phiên (liên kết mềm)', max_length=64, blank=True, default='')
    message = models.ForeignKey(
        ChatMessage, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='feedbacks', verbose_name='Tin nhắn được đánh giá'
    )
    feedback_type = models.CharField(
        'Loại góp ý', max_length=30, choices=FEEDBACK_TYPES, default='MESSAGE_RATING'
    )
    rating = models.SmallIntegerField(
        'Đánh giá', null=True, blank=True,
        choices=[(1, 'Hữu ích / Like'), (-1, 'Chưa chính xác / Dislike')]
    )
    comment = models.TextField('Ý kiến đóng góp', blank=True, default='')
    created_at = models.DateTimeField('Thời điểm gửi', auto_now_add=True)

    class Meta:
        verbose_name = 'Ý kiến phản hồi'
        verbose_name_plural = 'Các ý kiến phản hồi'
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.feedback_type}] Rating={self.rating} - {self.comment[:40]}"
