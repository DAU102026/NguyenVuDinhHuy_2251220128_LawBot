"""
Models chính cho ứng dụng Lawbot (Core App) — theo Sơ đồ ERD Hình 3.3.

- LegalDocument: Văn bản pháp luật (Luật, Nghị định, Thông tư...)
- Procedure: Thủ tục hành chính (TTHC)
- ProcedureStep: Trình tự các bước thực hiện TTHC (1-N với Procedure)
- ProcedureDocument: Căn cứ pháp lý của TTHC (N-N Procedure <-> LegalDocument)
- DocumentChunk: Đoạn trích đã cắt + embedding vector (dùng cho RAG)
"""

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from pgvector.django import VectorField, HnswIndex


class LegalDocument(models.Model):
    """Văn bản pháp luật (Luật, Nghị định, Thông tư...) — Chuẩn hóa ERD LEGAL_DOCUMENT."""

    objects = models.Manager()

    DOCUMENT_TYPE_CHOICES = [
        ('Luật', 'Luật'),
        ('Bộ luật', 'Bộ luật'),  # vd. Bộ luật Lao động 45/2019/QH14
        ('Nghị định', 'Nghị định'),
        ('Thông tư', 'Thông tư'),
        ('Quyết định', 'Quyết định'),
    ]

    STATUS_CHOICES = [
        ('active', 'Còn hiệu lực'),
        ('partially_expired', 'Hết hiệu lực một phần'),
        ('expired', 'Hết hiệu lực'),
        # Giữ tương thích ngược với dữ liệu cũ
        ('Còn hiệu lực', 'Còn hiệu lực'),
        ('Hết hiệu lực', 'Hết hiệu lực'),
        ('Sắp hết hiệu lực', 'Sắp hết hiệu lực'),
    ]

    uploaded_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='uploaded_documents', verbose_name='Người tải lên'
    )
    title = models.CharField('Tên văn bản', max_length=500)
    document_number = models.CharField('Số hiệu', max_length=100, unique=True)
    document_type = models.CharField(
        'Loại văn bản', max_length=50, choices=DOCUMENT_TYPE_CHOICES
    )
    content = models.TextField('Nội dung đầy đủ')
    issued_date = models.DateField('Ngày ban hành', null=True, blank=True)
    effective_date = models.DateField('Ngày có hiệu lực', null=True, blank=True)
    last_checked_at = models.DateTimeField('Lần rà soát gần nhất', default=timezone.now)
    status = models.CharField(
        'Trạng thái', max_length=30, default='active',
        choices=STATUS_CHOICES
    )
    source_url = models.URLField('Nguồn', blank=True)
    # Lĩnh vực chính của văn bản (theo Bảng PL.1), dùng cho bộ lọc phạm vi tra cứu trên giao diện.
    # Văn bản "liên quan" (Luật Hôn nhân và gia đình, Luật Nhà ở...) xếp vào lĩnh vực chính tương ứng.
    # Để trống: chưa phân loại, vẫn được tìm ở mọi phạm vi để không bị bỏ sót.
    category = models.CharField(
        'Lĩnh vực', max_length=100, blank=True, default='',
        choices=[('Hộ tịch', 'Hộ tịch'), ('Đất đai', 'Đất đai'), ('Lao động', 'Lao động – BHXH')],
    )
    replaced_by = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='replaces', verbose_name='Văn bản thay thế'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Văn bản pháp luật'
        verbose_name_plural = 'Văn bản pháp luật'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.document_number} - {self.title}"


class Procedure(models.Model):
    """Thủ tục hành chính (TTHC) — Chuẩn hóa ERD PROCEDURE."""

    objects = models.Manager()

    CATEGORY_CHOICES = [
        ('Hộ tịch', 'Hộ tịch'),
        ('Đất đai', 'Đất đai'),
        ('Lao động', 'Lao động'),
        ('Bảo hiểm', 'Bảo hiểm'),
        ('Khác', 'Khác'),
    ]

    LEVEL_CHOICES = [
        ('Cấp Tỉnh', 'Cấp Tỉnh'),
        ('Cấp Xã', 'Cấp Xã'),
        ('Cấp Huyện', 'Cấp Huyện (cũ)'),
        ('Cấp Trung ương', 'Cấp Trung ương'),
    ]

    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_procedures', verbose_name='Người tạo'
    )
    name = models.CharField('Tên thủ tục', max_length=500)
    procedure_code = models.CharField(
        'Mã thủ tục', max_length=100, blank=True, unique=True
    )
    category = models.CharField(
        'Lĩnh vực', max_length=100, choices=CATEGORY_CHOICES
    )
    level = models.CharField('Cấp thực hiện', max_length=200, blank=True)
    description = models.TextField('Mô tả tóm tắt', blank=True)
    required_docs = models.JSONField(
        'Thành phần hồ sơ (JSON)', default=list, blank=True,
        help_text='[{"name": "...", "original_qty": 1, "copy_qty": 0, "is_mandatory": true}]'
    )
    required_documents = models.TextField('Thành phần hồ sơ (văn bản)', blank=True)
    submission_place = models.TextField('Cơ quan thực hiện', blank=True)
    # TextField: bảng phí / thời hạn của TTHC cấp tỉnh trên Cổng DVC dài tới ~15.000 ký tự
    fee = models.TextField('Lệ phí', blank=True)
    processing_time = models.TextField('Thời hạn giải quyết', blank=True)
    steps = models.TextField('Trình tự thực hiện (văn bản)', blank=True)
    legal_basis = models.TextField('Căn cứ pháp lý', blank=True)
    raw_text = models.TextField('Nội dung gốc (toàn bộ)', blank=True)
    source_url = models.URLField('Nguồn', blank=True)
    source_file = models.CharField('File gốc', max_length=500, blank=True)
    issuing_authority = models.CharField(
        'Cơ quan công bố', max_length=255, blank=True,
        help_text='Theo Cổng DVC. Thủ tục do UBND tỉnh/thành công bố chỉ áp dụng tại địa phương đó.'
    )
    is_local = models.BooleanField(
        'Thủ tục riêng của địa phương', default=False,
        help_text='True khi Cổng DVC ghi thủ tục là loại riêng (SPECIFIC) do một tỉnh/thành công bố.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Thủ tục hành chính'
        verbose_name_plural = 'Thủ tục hành chính'
        ordering = ['category', 'name']

    def __str__(self):
        return f"[{self.category}] {self.name}"

    @property
    def title(self) -> str:
        return self.name

    @title.setter
    def title(self, value: str):
        self.name = value


class ProcedureStep(models.Model):
    """Trình tự các bước thực hiện thủ tục hành chính (1-N với Procedure) — Chuẩn hóa ERD PROCEDURE_STEP."""

    objects = models.Manager()

    procedure = models.ForeignKey(
        Procedure, on_delete=models.CASCADE,
        related_name='step_items', verbose_name='Thủ tục hành chính'
    )
    step_order = models.PositiveIntegerField('Thứ tự bước', default=1)
    title = models.CharField('Tiêu đề bước', max_length=500)
    description = models.TextField('Nội dung chi tiết', blank=True)
    note = models.TextField('Ghi chú', blank=True)

    class Meta:
        verbose_name = 'Bước thực hiện TTHC'
        verbose_name_plural = 'Các bước thực hiện TTHC'
        ordering = ['procedure', 'step_order']

    def __str__(self):
        return f"Bước {self.step_order}: {self.title} ({self.procedure.name[:30]})"


class ProcedureDocument(models.Model):
    """Bảng trung gian liên kết Thủ tục và Căn cứ văn bản pháp luật — Chuẩn hóa ERD PROCEDURE_DOCUMENT."""

    objects = models.Manager()

    procedure = models.ForeignKey(
        Procedure, on_delete=models.CASCADE,
        related_name='procedure_documents', verbose_name='Thủ tục hành chính'
    )
    document = models.ForeignKey(
        LegalDocument, on_delete=models.CASCADE,
        related_name='document_procedures', verbose_name='Văn bản pháp luật'
    )
    note = models.TextField('Ghi chú căn cứ áp dụng', blank=True)

    class Meta:
        verbose_name = 'Căn cứ pháp lý TTHC'
        verbose_name_plural = 'Các căn cứ pháp lý TTHC'
        unique_together = ('procedure', 'document')

    def __str__(self):
        return f"{self.procedure.name[:30]} <-> {self.document.document_number}"


class DocumentChunk(models.Model):
    """
    Đoạn trích đã cắt (chunk) + embedding vector.
    Dùng cho truy vấn ngữ nghĩa (semantic search) trong RAG pipeline — Chuẩn hóa ERD DOCUMENT_CHUNK.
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

    @property
    def article_ref(self) -> str:
        return self.reference

    @article_ref.setter
    def article_ref(self, value: str):
        self.reference = value

    @property
    def document(self):
        return self.legal_document
