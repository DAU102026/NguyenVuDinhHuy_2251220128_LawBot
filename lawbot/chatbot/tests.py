import json
import re
from unittest.mock import patch, MagicMock
from django.test import TestCase, Client
from django.conf import settings
from django.core.cache import cache

from chatbot.models import ChatSession, ChatMessage, Citation
from core.models import DocumentChunk, LegalDocument


def parse_sse_events(response_content: str):
    """Tiện ích giải mã Server-Sent Events (SSE) thành danh sách (event_type, data_dict)."""
    events = []
    blocks = response_content.strip().split('\n\n')
    for block in blocks:
        if not block.strip():
            continue
        event_type = 'message'
        event_data = ''
        for line in block.split('\n'):
            if line.startswith('event: '):
                event_type = line[7:].strip()
            elif line.startswith('data: '):
                event_data = line[6:].strip()
        if event_data:
            try:
                events.append((event_type, json.loads(event_data)))
            except Exception:
                events.append((event_type, {'raw': event_data}))
    return events


class ChatbotStreamIntegrationTests(TestCase):
    """
    Integration tests cho luồng Chat SSE, Intent Routing, Citation Filtering và Gatekeeper.
    Mock toàn bộ các lời gọi mô hình nặng và Gemini API.
    """

    def setUp(self):
        cache.clear()  # bộ đếm giới hạn BR-04 dùng cache, không để dồn giữa các test
        self.client = Client()

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    @patch('chatbot.views.rewrite_and_classify_query')
    def test_smalltalk_shortcut_zero_llm(self, mock_rewrite, mock_retrieve, mock_rerank, mock_gemini):
        """
        Câu hỏi chào hỏi ("xin chào") phải đi tắt:
        - 0 cuộc gọi tới Rewriter, Retriever, Reranker, Gemini.
        - sources rỗng, token chứa lời chào, done có intent == 'greeting', used_sources == [].
        - ChatMessage được lưu với is_unanswered=False.
        """
        response = self.client.post(
            '/api/chat/stream/',
            data=json.dumps({'q': 'xin chào'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content).decode('utf-8')
        events = parse_sse_events(content)
        event_types = [e[0] for e in events]

        self.assertIn('session', event_types)
        self.assertIn('sources', event_types)
        self.assertIn('token', event_types)
        self.assertIn('done', event_types)

        # Kiểm tra payload sources
        sources_data = next(d for t, d in events if t == 'sources')
        self.assertEqual(sources_data.get('sources'), [])

        # Kiểm tra payload done
        done_data = next(d for t, d in events if t == 'done')
        self.assertEqual(done_data.get('intent'), 'greeting')
        self.assertEqual(done_data.get('used_sources'), [])
        self.assertIn('timing', done_data)
        self.assertIn('total_ms', done_data['timing'])

        # Xác minh KHÔNG gọi bất kỳ module AI nặng nào (0 lượt LLM)
        mock_rewrite.assert_not_called()
        mock_retrieve.assert_not_called()
        mock_rerank.assert_not_called()
        mock_gemini.assert_not_called()

        # Kiểm tra bản ghi trong DB
        session_id = done_data.get('session_id')
        session = ChatSession.objects.get(session_id=session_id)
        messages = list(session.messages.order_by('created_at'))
        self.assertEqual(len(messages), 2)
        user_msg, bot_msg = messages[0], messages[1]

        self.assertEqual(user_msg.content, 'xin chào')
        self.assertEqual(user_msg.role, 'user')
        self.assertEqual(user_msg.intent, 'greeting')
        self.assertEqual(bot_msg.role, 'assistant')
        self.assertEqual(bot_msg.intent, 'greeting')
        self.assertEqual(bot_msg.is_unanswered, False)
        self.assertEqual(bot_msg.sources, [])
        self.assertEqual(bot_msg.confidence_score, 0.0)

    def test_session_limit_blocks_21st_message(self):
        """
        Quy tắc BR-04: Giới hạn 20 câu hỏi/phiên. Câu thứ 21 phải bị chặn.
        """
        session = ChatSession.objects.create(title='Test Session Limit')
        for i in range(20):
            ChatMessage.objects.create(
                session=session,
                role='user',
                sender='user',
                content=f'Câu hỏi {i+1}',
            )

        # Gửi câu thứ 21 (kể cả smalltalk)
        response = self.client.post(
            '/api/chat/stream/',
            data=json.dumps({'session_id': str(session.session_id), 'q': 'xin chào'}),
            content_type='application/json',
            HTTP_X_SESSION_TOKEN=session.session_token,
        )
        # Mục 3.6 bước 1 & sơ đồ tuần tự (4a): vượt hạn mức phiên trả 429, không mở luồng SSE
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()['code'], 'SESSION_LIMIT_EXCEEDED')
        self.assertEqual(session.messages.count(), 20)

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    @patch('chatbot.views.rewrite_and_classify_query')
    def test_rewriter_chitchat_shortcut(self, mock_rewrite, mock_retrieve, mock_rerank, mock_gemini):
        """
        Khi câu hỏi tới Rewriter và được phân loại là 'chitchat' (Mục B):
        - Không gọi retrieve, rerank, và không gọi lượt Gemini sinh câu trả lời.
        - done có intent == 'chitchat'.
        """
        session = ChatSession.objects.create(title='Follow up session')
        ChatMessage.objects.create(session=session, role='user', sender='user', content='Quy định khai sinh')
        ChatMessage.objects.create(session=session, role='assistant', sender='bot', content='Trả lời khai sinh')

        mock_rewrite.return_value = {'intent': 'chitchat', 'query': ''}

        response = self.client.post(
            '/api/chat/stream/',
            data=json.dumps({'session_id': str(session.session_id), 'q': 'thế à bạn ơi tôi hiểu rồi nhé'}),
            content_type='application/json',
            HTTP_X_SESSION_TOKEN=session.session_token,
        )
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content).decode('utf-8')
        events = parse_sse_events(content)

        done_data = next(d for t, d in events if t == 'done')
        self.assertEqual(done_data.get('intent'), 'chitchat')
        self.assertEqual(done_data.get('used_sources'), [])

        mock_retrieve.assert_not_called()
        mock_rerank.assert_not_called()
        mock_gemini.assert_not_called()

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_legal_citations_filter_with_markers(self, mock_retrieve, mock_rerank, mock_gemini):
        """
        Câu hỏi pháp lý hợp lệ: LLM sinh câu trả lời có chứa [1] và [3]:
        - done.used_sources == [1, 3]
        - ChatMessage.sources chỉ lưu 2 nguồn này.
        """
        doc = LegalDocument.objects.create(
            document_number='01/2024/QH15',
            title='Luật Đất đai 2024',
            document_type='Luật',
            status='active'
        )
        c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 10', content='Nội dung Điều 10')
        c2 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 11', content='Nội dung Điều 11')
        c3 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 12', content='Nội dung Điều 12')

        mock_retrieve.return_value = [(c1, 0.8), (c2, 0.7), (c3, 0.6)]
        mock_rerank.return_value = [(c1, 0.90), (c2, 0.85), (c3, 0.80)]
        mock_gemini.return_value = iter([
            "Theo quy định tại Điều 10 [1], đất đai thuộc sở hữu toàn dân. ",
            "Đồng thời Điều 12 [3] quy định về thẩm quyền giao đất."
        ])

        response = self.client.post(
            '/api/chat/stream/',
            data=json.dumps({'q': 'Quy định giao đất'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content).decode('utf-8')
        events = parse_sse_events(content)

        done_data = next(d for t, d in events if t == 'done')
        self.assertEqual(done_data.get('used_sources'), [1, 3])

        session = ChatSession.objects.get(session_id=done_data.get('session_id'))
        bot_msg = session.messages.filter(role='assistant').first()
        self.assertIsNotNone(bot_msg)
        self.assertEqual(bot_msg.intent, 'legal')
        self.assertEqual(len(bot_msg.sources), 2)
        source_refs = [s['reference'] for s in bot_msg.sources]
        self.assertIn('Điều 10', source_refs)
        self.assertIn('Điều 12', source_refs)
        self.assertNotIn('Điều 11', source_refs)

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_legal_citation_unresolved_without_marker_or_article(self, mock_retrieve, mock_rerank, mock_gemini):
        """
        Mục 3.6: LLM không gắn [n] và không nêu số Điều nào:
        - Không gán căn cứ (không lấy nguồn có điểm Reranker cao nhất thay thế).
        - Không tạo dòng CITATION; câu trả lời vẫn được lưu bình thường (không phải từ chối).
        """
        doc = LegalDocument.objects.create(
            document_number='02/2024/QH15',
            title='Luật BHXH 2024',
            document_type='Luật',
            status='active'
        )
        chunks = [
            DocumentChunk.objects.create(legal_document=doc, reference=f'Điều {i}', content=f'Nội dung Điều {i}')
            for i in range(1, 6)
        ]
        mock_retrieve.return_value = [(c, 0.8) for c in chunks]
        mock_rerank.return_value = [(chunks[0], 0.95), (chunks[1], 0.90), (chunks[2], 0.85), (chunks[3], 0.80)]
        mock_gemini.return_value = iter([
            "Người lao động nghỉ việc được hưởng trợ cấp theo quy định của pháp luật."
        ])

        with self.assertLogs('chatbot.views', level='INFO') as cm:
            response = self.client.post(
                '/api/chat/stream/',
                data=json.dumps({'q': 'Nghỉ việc hưởng chế độ gì'}),
                content_type='application/json',
            )
            self.assertEqual(response.status_code, 200)
            content = b''.join(response.streaming_content).decode('utf-8')
            events = parse_sse_events(content)

        done_data = next(d for t, d in events if t == 'done')
        self.assertEqual(done_data.get('used_sources'), [])
        self.assertEqual(done_data.get('intent'), 'legal')
        self.assertFalse(done_data.get('llm_error'))
        self.assertTrue(any('citation_unresolved' in msg for msg in cm.output))

        bot_msg = ChatSession.objects.get(session_id=done_data['session_id']).messages.get(role='assistant')
        self.assertEqual(bot_msg.sources, [])
        self.assertFalse(bot_msg.is_unanswered)
        self.assertFalse(Citation.objects.filter(message=bot_msg).exists())

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_legal_citation_text_mention_fallback(self, mock_retrieve, mock_rerank, mock_gemini):
        """
        Quy tắc dự phòng thông minh: LLM quên gắn marker [n] nhưng trong câu trả lời có nêu tên Điều luật:
        - Tự động quét và khớp chính xác các nguồn có số hiệu Điều xuất hiện trong văn bản.
        """
        doc = LegalDocument.objects.create(
            document_number='03/2024/QH15',
            title='Luật Đất đai 2024',
            document_type='Luật',
            status='active'
        )
        c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 10', content='Nội dung Điều 10')
        c2 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 11', content='Nội dung Điều 11')
        c3 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 12', content='Nội dung Điều 12')

        mock_retrieve.return_value = [(c1, 0.8), (c2, 0.7), (c3, 0.6)]
        mock_rerank.return_value = [(c1, 0.95), (c2, 0.90), (c3, 0.85)]
        mock_gemini.return_value = iter([
            "Theo quy định tại Điều 10, người sử dụng đất có quyền chuyển đổi. Đồng thời Điều 12 quy định về thời hạn."
        ])

        response = self.client.post(
            '/api/chat/stream/',
            data=json.dumps({'q': 'Quyền và thời hạn chuyển đổi'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content).decode('utf-8')
        events = parse_sse_events(content)

        done_data = next(d for t, d in events if t == 'done')
        self.assertEqual(done_data.get('used_sources'), [1, 3])

        bot_msg = ChatSession.objects.get(session_id=done_data['session_id']).messages.get(role='assistant')
        rows = list(Citation.objects.filter(message=bot_msg).values_list('chunk_id', 'match_type'))
        self.assertCountEqual(rows, [(c1.id, 'article_match'), (c3.id, 'article_match')])

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_citation_rows_from_markers_have_marker_type(self, mock_retrieve, mock_rerank, mock_gemini):
        doc = LegalDocument.objects.create(document_number='05/2024/QH15', title='Luật X', document_type='Luật', status='active')
        c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 1', content='A')
        c2 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 2', content='B')
        mock_retrieve.return_value = [(c1, 0.8), (c2, 0.7)]
        mock_rerank.return_value = [(c1, 0.9), (c2, 0.85)]
        mock_gemini.return_value = iter(["Câu trả lời dựa trên [2]."])

        response = self.client.post('/api/chat/stream/', data=json.dumps({'q': 'hỏi luật X'}), content_type='application/json')
        events = parse_sse_events(b''.join(response.streaming_content).decode('utf-8'))
        done_data = next(d for t, d in events if t == 'done')
        self.assertEqual(done_data['used_sources'], [2])
        rows = list(Citation.objects.filter(message_id=done_data['message_id']).values_list('chunk_id', 'match_type', 'relevance_score'))
        self.assertEqual(rows, [(c2.id, 'marker', 0.85)])

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_gemini_failure_mid_stream(self, mock_retrieve, mock_rerank, mock_gemini):
        """
        Gemini bị ngắt sau khi đã stream một phần:
        - done.llm_error = True, done.answer là thông báo chuẩn; không có căn cứ, không có dòng CITATION.
        - Tin nhắn lưu đúng thông báo chuẩn (không dính phần chữ dở), is_unanswered = True.
        """
        from core.llm import GeminiUnavailableError, LLM_UNAVAILABLE_MESSAGE
        doc = LegalDocument.objects.create(document_number='06/2024/QH15', title='Luật Y', document_type='Luật', status='active')
        c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 3', content='A')
        mock_retrieve.return_value = [(c1, 0.8)]
        mock_rerank.return_value = [(c1, 0.9)]

        def broken_stream(**kwargs):
            yield "Theo Điều 3 [1], người dân"
            raise GeminiUnavailableError("503")
        mock_gemini.side_effect = broken_stream

        response = self.client.post('/api/chat/stream/', data=json.dumps({'q': 'hỏi luật Y'}), content_type='application/json')
        events = parse_sse_events(b''.join(response.streaming_content).decode('utf-8'))
        done_data = next(d for t, d in events if t == 'done')
        self.assertTrue(done_data['llm_error'])
        self.assertEqual(done_data['answer'], LLM_UNAVAILABLE_MESSAGE)
        self.assertEqual(done_data['used_sources'], [])
        self.assertFalse(any('Lỗi kết nối' in d.get('text', '') for t, d in events if t == 'token'))

        bot_msg = ChatMessage.objects.get(id=done_data['message_id'])
        self.assertEqual(bot_msg.content, LLM_UNAVAILABLE_MESSAGE)
        self.assertTrue(bot_msg.is_unanswered)
        self.assertFalse(bot_msg.is_resolved)
        self.assertEqual(bot_msg.sources, [])
        self.assertTrue(bot_msg.timing.get('llm_error'))
        self.assertFalse(Citation.objects.filter(message=bot_msg).exists())

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_gatekeeper_refusal_low_confidence(self, mock_retrieve, mock_rerank, mock_gemini):
        """
        Chốt chặn Gatekeeper: Điểm rerank < 0.20 -> từ chối an toàn, 0 lượt gọi LLM.
        """
        mock_retrieve.return_value = []
        mock_rerank.return_value = []

        response = self.client.post(
            '/api/chat/stream/',
            data=json.dumps({'q': 'mức phạt nồng độ cồn'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content).decode('utf-8')
        events = parse_sse_events(content)

        done_data = next(d for t, d in events if t == 'done')
        self.assertTrue(done_data.get('is_refused'))

        # Gemini không được gọi
        mock_gemini.assert_not_called()

        session = ChatSession.objects.get(session_id=done_data.get('session_id'))
        bot_msg = session.messages.filter(role='assistant').first()
        self.assertTrue(bot_msg.is_unanswered)


class RateLimitTests(TestCase):
    """BR-04: 5 phiên mới/giờ/IP, 30 câu hỏi/phút/IP, 5 lượt góp ý/giờ/IP, câu hỏi tối đa 500 ký tự."""

    def setUp(self):
        cache.clear()

    def _ask(self, q='xin chào', **extra):
        resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': q}), content_type='application/json', **extra)
        if hasattr(resp, 'streaming_content'):
            b''.join(resp.streaming_content)
        return resp

    def test_question_longer_than_500_chars_rejected(self):
        resp = self._ask('a' * 501)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['code'], 'QUESTION_TOO_LONG')
        self.assertEqual(ChatSession.objects.count(), 0)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_question_of_exactly_500_chars_accepted(self, _r, _rr):
        self.assertEqual(self._ask('a' * 500).status_code, 200)

    def test_new_sessions_via_chat_stream_limited_to_5_per_hour(self):
        for _ in range(5):
            self.assertEqual(self._ask().status_code, 200)
        resp = self._ask()
        self.assertEqual(resp.status_code, 429)
        body = resp.json()
        self.assertEqual(body['code'], 'SESSION_CREATE_LIMIT')
        self.assertIn('Vui lòng thử lại sau', body['error'])
        self.assertTrue(0 < int(resp['Retry-After']) <= 3600)
        self.assertEqual(ChatSession.objects.count(), 5)

    def test_api5_and_chat_stream_share_session_quota(self):
        for _ in range(3):
            self.assertEqual(self.client.post('/api/chat/sessions/new/', data='{}', content_type='application/json').status_code, 201)
        self.assertEqual(self._ask().status_code, 200)
        self.assertEqual(self._ask().status_code, 200)
        self.assertEqual(self.client.post('/api/chat/sessions/new/', data='{}', content_type='application/json').status_code, 429)

    def test_30_questions_per_minute(self):
        session = ChatSession.objects.create(title='rate')
        for _ in range(30):
            resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': 'xin chào', 'session_id': str(session.session_id)}),
                                    content_type='application/json', HTTP_X_SESSION_TOKEN=session.session_token)
            if hasattr(resp, 'streaming_content'):
                b''.join(resp.streaming_content)
        resp = self._ask()
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.json()['code'], 'RATE_LIMIT_EXCEEDED')

    def test_feedback_limited_to_5_per_hour(self):
        for _ in range(5):
            r = self.client.post('/api/feedback/', data=json.dumps({'content': 'góp ý thử'}), content_type='application/json')
            self.assertEqual(r.status_code, 201)
        r = self.client.post('/api/feedback/', data=json.dumps({'content': 'góp ý thử'}), content_type='application/json')
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()['code'], 'FEEDBACK_LIMIT')

    def test_spoofed_x_forwarded_for_does_not_bypass_limit(self):
        for i in range(5):
            self.assertEqual(self._ask(HTTP_X_FORWARDED_FOR=f'10.0.0.{i}').status_code, 200)
        self.assertEqual(self._ask(HTTP_X_FORWARDED_FOR='10.0.0.99').status_code, 429)

    def test_limits_are_per_real_ip_from_nginx(self):
        for _ in range(5):
            self.assertEqual(self._ask(HTTP_X_REAL_IP='203.0.113.1').status_code, 200)
        self.assertEqual(self._ask(HTTP_X_REAL_IP='203.0.113.1').status_code, 429)
        self.assertEqual(self._ask(HTTP_X_REAL_IP='203.0.113.2').status_code, 200)


class RetrieverTopKTests(TestCase):
    """Số ứng viên Bi-Encoder đưa vào Reranker: mặc định Top-20 (mục 3.5 & 5.2.2), trần 40."""

    def setUp(self):
        cache.clear()

    def _ask(self, url, payload):
        resp = self.client.post(url, data=json.dumps(payload), content_type='application/json')
        if hasattr(resp, 'streaming_content'):
            b''.join(resp.streaming_content)
        return resp

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_chat_stream_uses_top20_by_default(self, mock_retrieve, _mock_rerank):
        self._ask('/api/chat/stream/', {'q': 'thủ tục đăng ký khai sinh'})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 20)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_chat_stream_caps_requested_initial_k_at_40(self, mock_retrieve, _mock_rerank):
        self._ask('/api/chat/stream/', {'q': 'thủ tục đăng ký khai sinh', 'initial_k': 100})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 40)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_inspector_query_api_uses_top20_by_default(self, mock_retrieve, _mock_rerank):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        self._ask('/api/query/', {'q': 'thủ tục đăng ký khai sinh', 'use_rewrite': False})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 20)


# =====================================================================
# Bước 2: Mã bí mật của phiên (session_token) tách khỏi session_id
# =====================================================================
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from chatbot.models import Feedback


class SessionTokenTests(TestCase):
    def setUp(self):
        cache.clear()
        self.mine = ChatSession.objects.create(title='Phiên của tôi')
        self.other = ChatSession.objects.create(title='Phiên người khác')

    def _get(self, url, token=None):
        headers = {'HTTP_X_SESSION_TOKEN': token} if token is not None else {}
        return self.client.get(url, **headers)

    def _post(self, url, body, token=None):
        headers = {'HTTP_X_SESSION_TOKEN': token} if token is not None else {}
        return self.client.post(url, data=json.dumps(body), content_type='application/json', **headers)

    def test_token_is_separate_secret_from_session_id(self):
        resp = self._post('/api/chat/sessions/new/', {'title': 'Mới'})
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertNotEqual(body['session_id'], body['session_token'])
        self.assertEqual(ChatSession.objects.get(session_id=body['session_id']).session_token, body['session_token'])

    # API 4
    def test_list_without_token_returns_nothing(self):
        self.assertEqual(self._get('/api/chat/sessions/').json()['sessions'], [])

    def test_list_returns_only_sessions_matching_tokens(self):
        data = self._get('/api/chat/sessions/', self.mine.session_token).json()['sessions']
        self.assertEqual([s['session_id'] for s in data], [str(self.mine.session_id)])

    def test_list_accepts_several_comma_separated_tokens(self):
        third = ChatSession.objects.create(title='Phiên thứ ba')
        data = self._get('/api/chat/sessions/', f'{self.mine.session_token}, {third.session_token}').json()['sessions']
        self.assertEqual({s['session_id'] for s in data}, {str(self.mine.session_id), str(third.session_id)})

    # API 6
    def test_detail_requires_matching_token(self):
        url = f'/api/chat/sessions/{self.mine.session_id}/'
        self.assertEqual(self._get(url).status_code, 403)
        self.assertEqual(self._get(url, self.other.session_token).status_code, 403)
        self.assertEqual(self._get(url, str(self.mine.session_id)).status_code, 403)  # session_id không còn là token
        resp = self._get(url, self.mine.session_token)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('session_token', resp.json()['session'])

    # API 7
    def test_rename_requires_matching_token(self):
        url = f'/api/chat/sessions/{self.mine.session_id}/'
        self.assertEqual(self._post(url, {'title': 'Bị đổi'}, self.other.session_token).status_code, 403)
        self.assertEqual(self._post(url, {'title': 'Tên mới'}, self.mine.session_token).status_code, 200)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.title, 'Tên mới')

    # API 8
    def test_delete_requires_matching_token(self):
        url = f'/api/chat/sessions/{self.mine.session_id}/delete/'
        self.assertEqual(self._post(url, {}, self.other.session_token).status_code, 403)
        self.assertTrue(ChatSession.objects.filter(pk=self.mine.pk).exists())
        self.assertEqual(self._post(url, {}, self.mine.session_token).status_code, 200)
        self.assertFalse(ChatSession.objects.filter(pk=self.mine.pk).exists())

    # API 2
    def test_stream_into_existing_session_requires_token(self):
        body = {'session_id': str(self.mine.session_id), 'q': 'xin chào'}
        resp = self._post('/api/chat/stream/', body, self.other.session_token)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.mine.messages.count(), 0)

        resp = self._post('/api/chat/stream/', body, self.mine.session_token)
        self.assertEqual(resp.status_code, 200)
        b''.join(resp.streaming_content)
        self.assertEqual(self.mine.messages.count(), 2)

    def test_stream_new_session_returns_secret_token(self):
        resp = self._post('/api/chat/stream/', {'q': 'xin chào'})
        events = parse_sse_events(b''.join(resp.streaming_content).decode('utf-8'))
        sess = next(d for t, d in events if t == 'session')
        db_sess = ChatSession.objects.get(session_id=sess['session_id'])
        self.assertEqual(sess['session_token'], db_sess.session_token)
        self.assertNotEqual(sess['session_token'], sess['session_id'])

    # API 10
    def test_feedback_requires_token_of_message_session(self):
        msg = ChatMessage.objects.create(session=self.mine, role='assistant', sender='bot', content='Trả lời')
        url = f'/api/chat/messages/{msg.id}/feedback/'
        self.assertEqual(self._post(url, {'rating': 1}, self.other.session_token).status_code, 403)
        self.assertEqual(self._post(url, {'rating': 1}, self.mine.session_token).status_code, 200)
        fb = Feedback.objects.get(message=msg)
        self.assertEqual(fb.session_token, str(self.mine.session_id))  # chỉ lưu mã công khai

    # API 13
    def test_general_feedback_never_stores_secret_token(self):
        self._post('/api/feedback/', {'content': 'Góp ý thử nghiệm'}, self.mine.session_token)
        fb = Feedback.objects.get(feedback_type='SYSTEM_FEEDBACK')
        self.assertEqual(fb.session_token, str(self.mine.session_id))
        self.assertNotEqual(fb.session_token, self.mine.session_token)


class SessionTokenMigrationTests(TransactionTestCase):
    """Migration 0006 phải cấp cho mỗi phiên cũ một token riêng, khác session_id."""

    def test_existing_sessions_get_distinct_tokens(self):
        executor = MigrationExecutor(connection)
        executor.migrate([('chatbot', '0005_chatmessage_intent')])
        old_apps = executor.loader.project_state([('chatbot', '0005_chatmessage_intent')]).apps
        OldSession = old_apps.get_model('chatbot', 'ChatSession')
        ids = [str(OldSession.objects.create(title=f'Cũ {i}').session_id) for i in range(3)]

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([('chatbot', '0006_chatsession_session_token')])

        tokens = list(ChatSession.objects.filter(session_id__in=ids).values_list('session_token', flat=True))
        self.assertEqual(len(tokens), 3)
        self.assertEqual(len(set(tokens)), 3)
        self.assertTrue(all(t and t not in ids for t in tokens))


class CleanupExpiredSessionsTests(TestCase):
    """BR-06: xóa vĩnh viễn phiên không hoạt động quá 30 ngày."""

    def _make(self, title, days_ago, msg_days_ago=None):
        from django.utils import timezone
        from datetime import timedelta
        s = ChatSession.objects.create(title=title)
        old = timezone.now() - timedelta(days=days_ago)
        ChatSession.objects.filter(pk=s.pk).update(created_at=old, updated_at=old)
        if msg_days_ago is not None:
            m = ChatMessage.objects.create(session=s, role='user', sender='user', content='q')
            ChatMessage.objects.filter(pk=m.pk).update(created_at=timezone.now() - timedelta(days=msg_days_ago))
        return s

    def _run(self, *args):
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        call_command('cleanup_expired_sessions', *args, stdout=out)
        return out.getvalue()

    def test_deletes_only_inactive_sessions_with_messages_and_citations(self):
        from chatbot.models import Feedback
        old = self._make('cũ', 31, msg_days_ago=31)
        recent = self._make('mới', 2, msg_days_ago=2)
        # updated_at cũ nhưng vẫn có tin nhắn gần đây (nhánh xã giao không cập nhật updated_at): phải giữ
        active = self._make('đang dùng', 40, msg_days_ago=1)
        empty_old = self._make('rỗng', 45)

        doc = LegalDocument.objects.create(document_number='9/2024/QH15', title='L', document_type='Luật', status='active')
        chunk = DocumentChunk.objects.create(legal_document=doc, reference='Điều 1', content='x')
        bot = ChatMessage.objects.create(session=old, role='assistant', sender='bot', content='a')
        from django.utils import timezone
        from datetime import timedelta
        ChatMessage.objects.filter(pk=bot.pk).update(created_at=timezone.now() - timedelta(days=31))
        Citation.objects.create(message=bot, chunk=chunk, article_reference='Điều 1')
        fb = Feedback.objects.create(message=bot, feedback_type='MESSAGE_RATING', rating=1)

        out = self._run()
        self.assertIn('Đã xóa 2 phiên, 2 tin nhắn, 1 căn cứ', out)
        remaining = set(ChatSession.objects.values_list('pk', flat=True))
        self.assertEqual(remaining, {recent.pk, active.pk})
        self.assertFalse(ChatMessage.objects.filter(session_id=old.pk).exists())
        self.assertFalse(Citation.objects.filter(message_id=bot.pk).exists())
        self.assertFalse(ChatSession.objects.filter(pk=empty_old.pk).exists())
        fb.refresh_from_db()
        self.assertIsNone(fb.message_id)
        self.assertTrue(DocumentChunk.objects.filter(pk=chunk.pk).exists())

    def test_dry_run_deletes_nothing(self):
        self._make('cũ', 31, msg_days_ago=31)
        out = self._run('--dry-run')
        self.assertIn('[dry-run] Sẽ xóa 1 phiên', out)
        self.assertEqual(ChatSession.objects.count(), 1)

    def test_custom_days(self):
        self._make('10 ngày', 10, msg_days_ago=10)
        self._run()
        self.assertEqual(ChatSession.objects.count(), 1)
        self._run('--days', '7')
        self.assertEqual(ChatSession.objects.count(), 0)
