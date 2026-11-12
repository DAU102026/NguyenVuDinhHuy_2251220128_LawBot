"""
BR-06: Xóa vĩnh viễn các phiên trò chuyện ẩn danh quá hạn lưu trữ (mặc định 30 ngày).

Lần hoạt động cuối của phiên = thời điểm tin nhắn mới nhất (hoặc updated_at nếu phiên chưa có tin nhắn).
Xóa phiên sẽ xóa kèm tin nhắn và căn cứ trích dẫn (CASCADE). Đánh giá/góp ý (Feedback) được giữ lại
nhưng tách khỏi tin nhắn (SET_NULL), vì đó là dữ liệu đánh giá chất lượng chứ không phải lịch sử hội thoại.

Chạy tay:   python manage.py cleanup_expired_sessions [--days 30] [--dry-run]
Chạy tự động: service "cleanup" trong docker-compose.yml chạy lệnh này mỗi 24 giờ.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from chatbot.models import ChatMessage, ChatSession, Citation


class Command(BaseCommand):
    help = 'Xóa vĩnh viễn các phiên trò chuyện không hoạt động quá số ngày lưu trữ (BR-06).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days', type=int, default=None,
            help='Số ngày lưu trữ (mặc định lấy CHAT_RETENTION_DAYS trong settings, 30 ngày).',
        )
        parser.add_argument('--dry-run', action='store_true', help='Chỉ đếm, không xóa.')

    def handle(self, *args, **options):
        days = options['days'] if options['days'] is not None else getattr(settings, 'CHAT_RETENTION_DAYS', 30)
        if days < 1:
            raise CommandError('--days phải lớn hơn hoặc bằng 1.')
        cutoff = timezone.now() - timedelta(days=days)

        expired = (
            ChatSession.objects
            .annotate(last_activity=Greatest('updated_at', Coalesce(Max('messages__created_at'), 'updated_at')))
            .filter(last_activity__lt=cutoff)
        )
        session_ids = list(expired.values_list('pk', flat=True))
        n_messages = ChatMessage.objects.filter(session_id__in=session_ids).count()
        n_citations = Citation.objects.filter(message__session_id__in=session_ids).count()

        summary = (
            f'{len(session_ids)} phiên, {n_messages} tin nhắn, {n_citations} căn cứ trích dẫn '
            f'không hoạt động từ trước {timezone.localtime(cutoff):%d/%m/%Y %H:%M} ({days} ngày)'
        )
        if options['dry_run']:
            self.stdout.write(f'[dry-run] Sẽ xóa {summary}.')
            return

        with transaction.atomic():
            ChatSession.objects.filter(pk__in=session_ids).delete()
        self.stdout.write(self.style.SUCCESS(f'Đã xóa {summary}.'))
