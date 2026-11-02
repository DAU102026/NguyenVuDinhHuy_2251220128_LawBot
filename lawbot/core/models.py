"""
Models chính cho ứng dụng Lawbot.

- LegalDocument: Văn bản pháp luật (Luật, Nghị định, Thông tư...)
- Procedure: Thủ tục hành chính (TTHC)
- DocumentChunk: Đoạn trích đã cắt + embedding vector (dùng cho RAG)
"""

from django.db import models
from pgvector.django import VectorField


class LegalDocument(models.Model):
    """Văn bản pháp luật (Luật, Nghị định, Thông tư...)"""

    objects = models.Manager()

    DOCUMENT_TYPE_CHOICES = [
        ('Luật', 'Luật'),
        ('Nghị định', 'Nghị định'),
        ('Thông tư', 'Thông tư'),
        ('Quyết định', 'Quyết định'),
    ]

    STATUS_CHOICES = [
        ('Còn hiệu lực', 'Còn hiệu lực'),
        ('Hết hiệu lực', 'Hết hiệu lực'),
        ('Sắp hết hiệu lực', 'Sắp hết hiệu lực'),
    ]

    title = models.CharField('Tên văn bản', max_length=500)
    document_number = models.CharField('Số hiệu', max_length=100, unique=True)
    document_type = models.CharField(
        'Loại văn bản', max_length=50, choices=DOCUMENT_TYPE_CHOICES
    )
    content = models.TextField('Nội dung đầy đủ')
    effective_date = models.DateField('Ngày có hiệu lực', null=True, blank=True)
    status = models.CharField(
        'Trạng thái', max_length=30, default='Còn hiệu lực',
        choices=STATUS_CHOICES
    )
    source_url = models.URLField('Nguồn', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Văn bản pháp luật'
        verbose_name_plural = 'Văn bản pháp luật'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.document_number} - {self.title}"


class Procedure(models.Model):
    """Thủ tục hành chính (TTHC)"""

    objects = models.Manager()

    CATEGORY_CHOICES = [
        ('Hộ tịch', 'Hộ tịch'),
        ('Đất đai', 'Đất đai'),
        ('Lao động', 'Lao động'),
        ('Bảo hiểm', 'Bảo hiểm'),
        ('Khác', 'Khác'),
    ]

    name = models.CharField('Tên thủ tục', max_length=500)
    procedure_code = models.CharField(
        'Mã thủ tục', max_length=100, blank=True, unique=True
    )
    category = models.CharField(
        'Lĩnh vực', max_length=100, choices=CATEGORY_CHOICES
    )
    level = models.CharField('Cấp thực hiện', max_length=200, blank=True)
    required_documents = models.TextField('Thành phần hồ sơ', blank=True)
    submission_place = models.TextField('Cơ quan thực hiện', blank=True)
    fee = models.CharField('Lệ phí', max_length=500, blank=True)
    processing_time = models.CharField('Thời hạn giải quyết', max_length=500, blank=True)
    steps = models.TextField('Trình tự thực hiện', blank=True)
    legal_basis = models.TextField('Căn cứ pháp lý', blank=True)
    raw_text = models.TextField('Nội dung gốc (toàn bộ)', blank=True)
    source_url = models.URLField('Nguồn', blank=True)
    source_file = models.CharField('File gốc', max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Thủ tục hành chính'
        verbose_name_plural = 'Thủ tục hành chính'
        ordering = ['category', 'name']

    def __str__(self):
        return f"[{self.category}] {self.name}"


class DocumentChunk(models.Model):
    """
    Đoạn trích đã cắt (chunk) + embedding vector.
    Dùng cho truy vấn ngữ nghĩa (semantic search) trong RAG pipeline.
    """

    objects = models.Manager()

    CHUNK_TYPE_CHOICES = [
        ('law', 'Văn bản luật'),
        ('procedure', 'Thủ tục hành chính'),
    ]

    # Liên kết tới nguồn gốc (1 trong 2, nullable)
    legal_document = models.ForeignKey(
        LegalDocument, on_delete=models.CASCADE,
        related_name='chunks', null=True, blank=True
    )
    procedure = models.ForeignKey(
        Procedure, on_delete=models.CASCADE,
        related_name='chunks', null=True, blank=True
    )

    chunk_type = models.CharField(
        'Loại chunk', max_length=20, choices=CHUNK_TYPE_CHOICES
    )
    content = models.TextField('Nội dung chunk')
    reference = models.CharField(
        'Tham chiếu', max_length=200, blank=True,
        help_text='VD: "Điều 8, Khoản 1" hoặc "Thành phần hồ sơ"'
    )
    embedding = VectorField(
        dimensions=1024, null=True, blank=True,
        help_text='Vector BGE-M3 (1024 chiều)'
    )
    metadata = models.JSONField('Metadata bổ sung', default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Chunk văn bản'
        verbose_name_plural = 'Chunks văn bản'

    def __str__(self):
        source = self.legal_document or self.procedure
        return f"{self.reference} — {source}"
