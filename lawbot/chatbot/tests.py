import json
import re
from unittest.mock import patch, MagicMock
from django.test import TestCase, Client
from django.conf import settings
from django.core.cache import cache

from chatbot.models import ChatSession, ChatMessage, Citation
from core.models import DocumentChunk, LegalDocument


def api_login(client, user):
    """Gắn Bearer JWT cho mọi yêu cầu của client (API quản trị không nhận cookie phiên)."""
    from rest_framework_simplejwt.tokens import AccessToken
    client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {AccessToken.for_user(user)}'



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
        - done có intent == 'greeting' (cùng giá trị lưu trong ChatMessage.intent).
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
        self.assertEqual(done_data.get('intent'), 'greeting')
        bot_msg = ChatMessage.objects.get(id=done_data['message_id'])
        self.assertEqual(bot_msg.intent, 'greeting')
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

        # Sự kiện progress (giao diện bước "Xếp hạng lại") nằm giữa lúc tìm kiếm xong và lúc có căn cứ
        event_types = [t for t, _ in events]
        self.assertIn('progress', event_types)
        self.assertLess(event_types.index('progress'), event_types.index('sources'))
        progress_data = next(d for t, d in events if t == 'progress')
        self.assertEqual(progress_data.get('stage'), 'rerank')
        self.assertIn('retriever_ms', progress_data)

        session = ChatSession.objects.get(session_id=done_data.get('session_id'))
        bot_msg = session.messages.filter(role='assistant').first()
        self.assertIsNotNone(bot_msg)
        self.assertEqual(bot_msg.intent, 'legal')
        self.assertEqual(len(bot_msg.sources), 2)
        source_refs = [s['reference'] for s in bot_msg.sources]
        self.assertIn('Điều 10', source_refs)
        self.assertIn('Điều 12', source_refs)
        self.assertNotIn('Điều 11', source_refs)
        # Nguồn đã lưu giữ số [n] gốc để giao diện ghép ký hiệu [1], [3] khi nạp lại lịch sử
        self.assertEqual({s['reference']: s.get('marker') for s in bot_msg.sources}, {'Điều 10': 1, 'Điều 12': 3})

    @patch('chatbot.views.release_turn')
    @patch('chatbot.views.wait_for_turn', side_effect=lambda: iter([2]))
    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_stream_reports_queue_while_waiting_for_rerank_turn(self, mock_retrieve, mock_rerank, mock_gemini,
                                                                 _mock_wait, mock_release):
        """Góp ý lần 23 mục 3: câu phải chờ lượt xếp hạng lại thì gửi progress 'queue' (số câu khác đang xử lý),
        tới lượt thì gửi lại 'rerank' kèm thời gian chờ; luôn trả lượt."""
        doc = LegalDocument.objects.create(document_number='01/2024/QH15', title='Luật Đất đai 2024',
                                           document_type='Luật', status='active')
        c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 10', content='Nội dung Điều 10')
        mock_retrieve.return_value = [(c1, 0.8)]
        mock_rerank.return_value = [(c1, 0.90)]
        mock_gemini.return_value = iter(['Theo Điều 10 [1], đất đai thuộc sở hữu toàn dân.'])

        response = self.client.post('/api/chat/stream/', data=json.dumps({'q': 'Quy định giao đất'}),
                                    content_type='application/json')
        events = parse_sse_events(b''.join(response.streaming_content).decode('utf-8'))
        progress = [d for t, d in events if t == 'progress']
        self.assertEqual([p.get('stage') for p in progress], ['rerank', 'queue', 'rerank'])
        self.assertEqual(progress[1].get('others'), 2)
        self.assertIn('queue_ms', progress[2])
        types = [t for t, _ in events]
        self.assertLess(len(types) - 1 - types[::-1].index('progress'), types.index('sources'))
        mock_rerank.assert_called_once()
        self.assertTrue(mock_release.called)

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_local_procedure_source_carries_scope_label(self, mock_retrieve, mock_rerank, mock_gemini):
        # Mục 6.1.2: nguồn là thủ tục bản địa phương mang theo nhãn phạm vi (cả lúc stream và khi nạp lại lịch sử)
        local = Procedure.objects.create(name='Đăng ký đất đai lần đầu', procedure_code='1.116609', category='Đất đai',
                                         is_local=True, issuing_authority='UBND tỉnh Quảng Ngãi')
        national = Procedure.objects.create(name='Đăng ký khai sinh', procedure_code='1.001193', category='Hộ tịch',
                                            issuing_authority='Bộ Tư pháp')
        c1 = DocumentChunk.objects.create(procedure=local, chunk_type='procedure', reference='Trình tự thực hiện', content='Nộp tại cấp xã')
        c2 = DocumentChunk.objects.create(procedure=national, chunk_type='procedure', reference='Trình tự thực hiện', content='Nộp tờ khai')
        mock_retrieve.return_value = [(c1, 0.8), (c2, 0.7)]
        mock_rerank.return_value = [(c1, 0.9), (c2, 0.85)]
        mock_gemini.return_value = iter(['Nộp hồ sơ tại cấp xã [1], còn khai sinh xem [2].'])
        resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': 'Thủ tục đăng ký đất đai lần đầu'}),
                                content_type='application/json')
        events = parse_sse_events(b''.join(resp.streaming_content).decode('utf-8'))
        srcs = {s['id']: s for s in next(d for t, d in events if t == 'sources')['sources']}
        self.assertEqual((srcs[c1.id]['is_local'], srcs[c1.id]['issuing_authority']), (True, 'UBND tỉnh Quảng Ngãi'))
        self.assertEqual((srcs[c2.id]['is_local'], srcs[c2.id]['issuing_authority']), (False, ''))
        done = next(d for t, d in events if t == 'done')
        saved = ChatSession.objects.get(session_id=done['session_id']).messages.get(role='assistant').sources
        self.assertTrue(next(s for s in saved if s['id'] == c1.id)['is_local'])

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
            self.assertIn('feedback_id', r.json())  # Bảng 3.3 API 13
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
    def test_chat_stream_ignores_client_initial_k(self, mock_retrieve, _mock_rerank):
        # Người dùng công khai không được tăng số ứng viên rerank (CPU, 1 worker)
        self._ask('/api/chat/stream/', {'q': 'thủ tục đăng ký khai sinh', 'initial_k': 100})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 20)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_chat_stream_caps_top_k_at_5_without_rerank(self, mock_retrieve, _mock_rerank):
        # Tắt rerank thì top_k đi thẳng vào truy xuất và prompt Gemini: không được vượt Top-5
        self._ask('/api/chat/stream/', {'q': 'thủ tục đăng ký khai sinh', 'top_k': 5000, 'rerank': False})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 5)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_chat_stream_raises_non_positive_top_k_to_1(self, mock_retrieve, _mock_rerank):
        self._ask('/api/chat/stream/', {'q': 'thủ tục đăng ký khai sinh', 'top_k': -3, 'rerank': False})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 1)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_inspector_query_api_caps_requested_initial_k_at_40(self, mock_retrieve, _mock_rerank):
        from django.contrib.auth.models import User
        api_login(self.client, User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        self._ask('/api/query/', {'q': 'thủ tục đăng ký khai sinh', 'use_rewrite': False, 'initial_k': 100})
        self.assertEqual(mock_retrieve.call_args.kwargs['top_k'], 40)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_inspector_query_api_uses_top20_by_default(self, mock_retrieve, _mock_rerank):
        from django.contrib.auth.models import User
        api_login(self.client, User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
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

    def test_feedback_only_once_per_message(self):
        msg = ChatMessage.objects.create(session=self.mine, role='assistant', sender='bot', content='Trả lời')
        url = f'/api/chat/messages/{msg.id}/feedback/'
        self.assertEqual(self._post(url, {'rating': None}, self.mine.session_token).status_code, 400)
        self.assertEqual(self._post(url, {'rating': -1, 'comment': '[Thiếu thông tin]'}, self.mine.session_token).status_code, 200)
        again = self._post(url, {'rating': 1}, self.mine.session_token)
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json()['code'], 'ALREADY_RATED')
        msg.refresh_from_db()
        self.assertEqual(msg.rating, -1)
        self.assertEqual(Feedback.objects.filter(message=msg).count(), 1)

    def test_session_messages_use_local_time(self):
        from datetime import datetime, timezone as dt_tz
        msg = ChatMessage.objects.create(session=self.mine, role='user', sender='user', content='Hỏi')
        # 17:30 UTC ngày 17/11 = 00:30 ngày 18/11 giờ Việt Nam
        ChatMessage.objects.filter(pk=msg.pk).update(created_at=datetime(2026, 11, 17, 17, 30, tzinfo=dt_tz.utc))
        r = self.client.get(f'/api/chat/sessions/{self.mine.session_id}/', HTTP_X_SESSION_TOKEN=self.mine.session_token)
        self.assertEqual(r.status_code, 200)
        times = [m['created_at'] for m in r.json()['messages']]
        self.assertIn('00:30 18/11/2026', times)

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


# =====================================================================
# API 18/19 (TTHC), API 20 (câu hỏi chưa trả lời được), API 21 (thống kê) — Bảng 3.3
# =====================================================================
from django.contrib.auth.models import User as _User
from core.models import Procedure, ProcedureStep


def _fake_embeddings(texts, batch_size=32):
    return [[0.0] * 1024 for _ in texts]


@patch('core.embedding.get_embeddings_batch', side_effect=_fake_embeddings)
class AdminProcedureApiTests(TestCase):
    def setUp(self):
        api_login(self.client, _User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        self.proc = Procedure.objects.create(
            name='Đăng ký khai sinh', procedure_code='HT-01', category='Hộ tịch',
            fee='Miễn phí', processing_time='Trong ngày', submission_place='Ủy ban nhân dân cấp xã nơi cư trú của người cha hoặc mẹ',
            steps='Bước 1: Nộp tờ khai tại UBND cấp xã.\nBước 2: Nhận giấy khai sinh.',
            required_documents='- Tờ khai đăng ký khai sinh',
        )

    def _put(self, payload, pid=None):
        return self.client.put(f'/api/admin/procedures/{pid or self.proc.id}/', data=json.dumps(payload),
                               content_type='application/json')

    def test_api19_updates_fields_steps_docs_and_reindexes_chunks(self, _emb):
        resp = self._put({
            'fee': '8.000 đồng/lần đăng ký (miễn cho hộ nghèo, người có công)',
            'processing_time': '03 ngày làm việc kể từ khi nhận đủ hồ sơ hợp lệ',
            'steps': 'Bước 1: Nộp hồ sơ trực tuyến trên Cổng Dịch vụ công.\nBước 2: Nhận kết quả qua bưu chính.',
            'required_docs': [{'name': 'Tờ khai', 'type': 'Bản chính', 'quantity': 1}, 'Giấy chứng sinh'],
        })
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body['procedure_id'], body['status'], body['index_status']), (self.proc.id, 'updated', 'embedded_success'))
        self.assertIn('updated_at', body)

        self.proc.refresh_from_db()
        self.assertEqual(self.proc.fee, '8.000 đồng/lần đăng ký (miễn cho hộ nghèo, người có công)')
        self.assertEqual(self.proc.required_documents, '- Tờ khai (Bản chính)\n- Giấy chứng sinh')
        self.assertTrue(self.proc.steps.startswith('Bước 1: Nộp hồ sơ trực tuyến'))
        steps = list(ProcedureStep.objects.filter(procedure=self.proc).order_by('step_order').values_list('step_order', 'description'))
        self.assertEqual(steps[1], (2, 'Nhận kết quả qua bưu chính.'))

        # Chunk RAG phản ánh nội dung mới
        fee_chunk = DocumentChunk.objects.get(procedure=self.proc, reference='Lệ phí')
        self.assertIn('8.000 đồng/lần đăng ký', fee_chunk.content)
        self.assertEqual(body['total_chunks'], DocumentChunk.objects.filter(procedure=self.proc).count())

    def test_api19_keeps_admin_validity_labels_on_reindex(self, _emb):
        from core.indexing import rebuild_procedure_chunks
        rebuild_procedure_chunks(self.proc)
        c = DocumentChunk.objects.get(procedure=self.proc, reference='Cơ quan thực hiện')
        c.metadata = {**c.metadata, 'validity_status': 'amended', 'amended_by': '151/2025/NĐ-CP'}
        c.save()
        self.assertEqual(self._put({'fee': '10.000 đồng cho mỗi lần cấp bản sao trích lục'}).status_code, 200)
        c = DocumentChunk.objects.get(procedure=self.proc, reference='Cơ quan thực hiện')
        self.assertEqual(c.metadata.get('validity_status'), 'amended')

    def test_api19_validation(self, _emb):
        self.assertEqual(self.client.post(f'/api/admin/procedures/{self.proc.id}/', data='{}', content_type='application/json').status_code, 405)
        self.assertEqual(self.client.put(f'/api/admin/procedures/{self.proc.id}/', data='{bad', content_type='application/json').status_code, 400)
        self.assertEqual(self._put({'required_docs': 'không phải danh sách'}).status_code, 400)
        self.assertEqual(self._put({'category': 'Hình sự'}).status_code, 400)
        self.assertEqual(self._put({'fee': 'x' * 20001}).status_code, 400)   # bảng phí thật trên Cổng DVC tới ~15.000 ký tự
        self.assertEqual(self._put({'fee': '1'}, pid=999999).status_code, 404)
        self.proc.refresh_from_db()
        self.assertEqual(self.proc.fee, 'Miễn phí')

    def test_api19_requires_admin(self, _emb):
        del self.client.defaults['HTTP_AUTHORIZATION']
        self.assertIn(self._put({'fee': '1'}).status_code, (401, 403))

    def test_api18_creates_procedure_with_steps_and_chunks(self, _emb):
        resp = self.client.post('/api/admin/procedures/', data=json.dumps({
            'name': 'Đăng ký kết hôn', 'procedure_code': 'HT-02', 'category': 'Hộ tịch', 'fee': 'Miễn phí',
            'processing_time': 'Ngay trong ngày', 'submission_place': 'UBND cấp xã',
            'steps': [{'title': 'Nộp hồ sơ', 'description': 'Hai bên nộp tờ khai tại UBND cấp xã.'}],
            'required_docs': [{'name': 'Tờ khai đăng ký kết hôn', 'type': 'Bản chính'}],
        }), content_type='application/json')
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        proc = Procedure.objects.get(id=body['id'])
        self.assertEqual(proc.steps, 'Bước 1: Hai bên nộp tờ khai tại UBND cấp xã.')
        self.assertEqual(proc.required_documents, '- Tờ khai đăng ký kết hôn (Bản chính)')
        self.assertEqual(ProcedureStep.objects.filter(procedure=proc).count(), 1)
        self.assertGreater(body['total_chunks'], 0)
        self.assertTrue(DocumentChunk.objects.filter(procedure=proc, reference='Trình tự thực hiện').exists())

    def test_api18_duplicate_or_missing_code_is_400_not_500(self, _emb):
        def create(code):
            return self.client.post('/api/admin/procedures/', data=json.dumps({'name': 'Thủ tục X', 'procedure_code': code, 'category': 'Hộ tịch'}),
                                    content_type='application/json').status_code
        self.assertEqual(create('HT-01'), 400)   # trùng mã đã có
        self.assertEqual(create(''), 201)        # lần đầu để trống mã vẫn tạo được
        self.assertEqual(create(''), 400)        # lần thứ hai: 400 thay vì lỗi 500 do ràng buộc unique

    def test_api18_reports_embedding_failure_without_losing_data(self, emb):
        emb.side_effect = RuntimeError('model chưa sẵn sàng')
        resp = self.client.post('/api/admin/procedures/', data=json.dumps({'name': 'Thủ tục Y', 'procedure_code': 'HT-09', 'category': 'Hộ tịch', 'fee': 'Miễn lệ phí đăng ký đối với mọi trường hợp theo quy định'}),
                                content_type='application/json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['index_status'], 'embedding_failed')
        self.assertTrue(Procedure.objects.filter(procedure_code='HT-09').exists())


class AdminQuestionsAndStatsApiTests(TestCase):
    def setUp(self):
        api_login(self.client, _User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        self.session = ChatSession.objects.create(title='s')

        def pair(question, answer, **bot):
            ChatMessage.objects.create(session=self.session, role='user', sender='user', content=question)
            return ChatMessage.objects.create(session=self.session, role='assistant', sender='bot', content=answer, **bot)

        self.refused = pair('mức phạt nồng độ cồn', 'Hệ thống chưa tìm thấy căn cứ...', is_unanswered=True,
                            is_resolved=False, confidence_score=0.12, intent='legal')
        self.llm_err = pair('thủ tục kết hôn', 'Hệ thống đang quá tải...', is_unanswered=True, is_resolved=False,
                            confidence_score=0.9, intent='legal', timing={'total_ms': 99999.0, 'llm_error': True})
        self.ok1 = pair('khai sinh', 'Trả lời [1]', intent='legal', is_resolved=True, timing={'total_ms': 1000.0}, rating=1)
        self.ok2 = pair('kết hôn', 'Trả lời [1]', intent='legal', is_resolved=True, timing={'total_ms': 3000.0}, rating=-1)
        pair('xin chào', 'Chào bạn', intent='greeting', is_resolved=True, timing={'total_ms': 5.0})

    def test_api20_lists_unanswered_with_original_question_and_pagination(self):
        resp = self.client.get('/api/admin/unanswered-questions/?page=1&limit=1&is_resolved=false')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual((body['total'], len(body['items'])), (2, 1))
        first = body['items'][0]
        self.assertEqual(first['query'], 'thủ tục kết hôn')
        self.assertEqual(first['reason'], 'llm_error')
        second = self.client.get('/api/admin/unanswered-questions/?page=2&limit=1&is_resolved=false').json()['items'][0]
        self.assertEqual((second['query'], second['confidence_score'], second['reason']), ('mức phạt nồng độ cồn', 0.12, 'low_confidence'))

    def test_api20_includes_disliked_answers_with_comment(self):
        # FR-11: câu bị đánh giá Dislike cũng vào hàng đợi, kèm ý kiến người dùng; Like thì không
        ChatMessage.objects.filter(pk=self.ok2.pk).update(is_resolved=False, feedback_comment='Sai thời hạn')
        items = {i['id']: i for i in self.client.get('/api/admin/unanswered-questions/?is_resolved=false').json()['items']}
        self.assertEqual(set(items), {self.refused.id, self.llm_err.id, self.ok2.id})
        self.assertEqual((items[self.ok2.id]['reason'], items[self.ok2.id]['is_disliked'], items[self.ok2.id]['feedback_comment']),
                         ('disliked', True, 'Sai thời hạn'))
        self.assertEqual((items[self.refused.id]['is_disliked'], items[self.refused.id]['feedback_comment']), (False, ''))
        self.assertNotIn(self.ok1.id, items)
        # Huy hiệu sidebar (API 21) đếm cùng hàng đợi
        self.assertEqual(self.client.get('/api/admin/system-stats/').json()['details']['unanswered_unresolved'], 3)
        # Đánh dấu xử lý câu bị Dislike được
        resp = self.client.patch(f'/api/admin/unanswered-questions/{self.ok2.id}/', data=json.dumps({'is_resolved': True}),
                                 content_type='application/json')
        self.assertEqual(resp.status_code, 200)

    def test_api20_patch_marks_resolved(self):
        url = f'/api/admin/unanswered-questions/{self.refused.id}/'
        resp = self.client.patch(url, data=json.dumps({'is_resolved': True}), content_type='application/json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.refused.refresh_from_db()
        self.assertTrue(self.refused.is_resolved)
        self.assertEqual(self.client.get('/api/admin/unanswered-questions/?is_resolved=false').json()['total'], 1)
        self.assertEqual(self.client.patch(url, data='{}', content_type='application/json').status_code, 400)
        # Câu trả lời bình thường không phải "câu hỏi chưa trả lời được"
        self.assertEqual(self.client.patch(f'/api/admin/unanswered-questions/{self.ok1.id}/', data=json.dumps({'is_resolved': True}),
                                           content_type='application/json').status_code, 404)

    def test_api21_stats_follow_spec_keys_and_real_values(self):
        DocumentChunk.objects.create(legal_document=LegalDocument.objects.create(document_number='1/2024/QH15', title='L', document_type='Luật'),
                                     reference='Điều 1', content='x')
        # Bấm like nhiều lần chỉ tạo thêm dòng Feedback, không được làm tăng số like
        from chatbot.models import Feedback
        for _ in range(3):
            Feedback.objects.create(message=self.ok1, feedback_type='MESSAGE_RATING', rating=1)
        body = self.client.get('/api/admin/system-stats/').json()
        self.assertEqual((body['total_docs'], body['total_procedures'], body['total_chunks']), (1, 0, 1))
        self.assertEqual(body['avg_latency_ms'], 2000.0)  # chỉ 2 câu pháp lý đã trả lời
        d = body['details']
        self.assertEqual((d['latency_sample_size'], d['unanswered_questions'], d['unanswered_unresolved']), (2, 2, 2))
        self.assertEqual((d['feedback_summary']['likes'], d['feedback_summary']['dislikes']), (1, 1))

    def test_api21_analytics_period_counts_rates_and_domains(self):
        # Gắn căn cứ cho 2 câu đã trả lời: một thủ tục Hộ tịch, một luật Đất đai
        ChatMessage.objects.filter(pk=self.ok1.pk).update(sources=[{'rank': 1, 'source_type': 'procedure', 'category': 'Hộ tịch'}], confidence_score=0.9)
        ChatMessage.objects.filter(pk=self.ok2.pk).update(sources=[{'rank': 1, 'source_type': 'law', 'source_title': 'Luật Đất đai số 31/2024/QH15'}], confidence_score=0.7)
        a = self.client.get('/api/admin/system-stats/?days=7').json()['analytics']
        self.assertEqual(a['period']['days'], 7)
        self.assertEqual(a['questions']['total'], 5)  # 5 câu người dùng trong setUp, đều hôm nay
        self.assertEqual(len(a['questions']['per_day']), 7)
        self.assertEqual(a['questions']['per_day'][-1]['count'], 5)
        ans = a['answers']
        self.assertEqual((ans['legal_total'], ans['grounded'], ans['refused'], ans['llm_errors']), (4, 2, 1, 1))
        self.assertEqual(ans['grounded_rate'], 66.7)  # 2/3, không tính lượt Gemini lỗi
        self.assertEqual(a['latency']['median_total_ms'], 2000.0)
        self.assertEqual(a['confidence']['mean'], 0.8)
        doms = {d['name']: d['count'] for d in a['domains']}
        self.assertEqual((doms['Hộ tịch'], doms['Đất đai'], doms['Lao động']), (1, 1, 0))
        self.assertEqual((a['ratings']['likes'], a['ratings']['dislikes']), (1, 1))
        # Kỳ không hợp lệ quay về 30 ngày
        self.assertEqual(self.client.get('/api/admin/system-stats/?days=5').json()['analytics']['period']['days'], 30)

    def test_api21_empty_database_has_no_fake_numbers(self):
        ChatMessage.objects.all().delete()
        body = self.client.get('/api/admin/system-stats/').json()
        self.assertEqual((body['total_docs'], body['total_chunks'], body['avg_latency_ms']), (0, 0, None))

    def test_admin_endpoints_require_admin(self):
        del self.client.defaults['HTTP_AUTHORIZATION']
        for url in ('/api/admin/unanswered-questions/', '/api/admin/system-stats/'):
            self.assertIn(self.client.get(url).status_code, (401, 403))


# =====================================================================
# API 3, 14, 15, 16, 23, 24 — Bảng 3.3
# =====================================================================
from django.core.files.uploadedfile import SimpleUploadedFile

_LAW_TEXT = (
    "Điều 1. Phạm vi điều chỉnh\nLuật này quy định về việc thử nghiệm hệ thống tra cứu pháp luật tự động.\n\n"
    "Điều 2. Đối tượng áp dụng\nLuật này áp dụng đối với cơ quan, tổ chức, cá nhân có liên quan đến thử nghiệm."
)


@patch('core.embedding.get_embeddings_batch', side_effect=_fake_embeddings)
class AdminDocumentApiTests(TestCase):
    def setUp(self):
        cache.clear()
        api_login(self.client, _User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        self.doc = LegalDocument.objects.create(document_number='60/2014/QH13', title='Luật Hộ tịch',
                                                document_type='Luật', status='active', content=_LAW_TEXT)

    def _upload(self, **fields):
        return self.client.post('/api/admin/documents/upload/', fields)

    def test_api15_spec_field_names_html_file_and_status(self, _emb):
        html = ('<html><body><script>x()</script><h1>Luật</h1><p>' + _LAW_TEXT.replace('\n', '</p><p>') + '</p></body></html>').encode('utf8')
        resp = self._upload(title='Luật Thử', doc_type='Luật', number='99/2026/QH15',
                            file=SimpleUploadedFile('luat.html', html, content_type='text/html'))
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual((body['status'], body['total_chunks']), ('embedded_success', 2))
        doc = LegalDocument.objects.get(id=body['document_id'])
        self.assertNotIn('x()', doc.content)

    def test_api15_existing_number_is_409_and_keeps_status(self, _emb):
        self.doc.status = 'expired'
        self.doc.save()
        resp = self._upload(title='Ghi đè', doc_type='Luật', number='60/2014/QH13', content=_LAW_TEXT)
        self.assertEqual(resp.status_code, 409)
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.title), ('expired', 'Luật Hộ tịch'))

    def test_api15_accepts_bo_luat_type(self, _emb):
        resp = self._upload(title='Bộ luật Thử', doc_type='Bộ luật', number='98/2026/QH15', content=_LAW_TEXT)
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(LegalDocument.objects.get(document_number='98/2026/QH15').document_type, 'Bộ luật')

    def test_api15_rejects_bad_type_and_unsupported_file(self, _emb):
        self.assertEqual(self._upload(title='X', doc_type='Hiến pháp', number='1/X', content=_LAW_TEXT).status_code, 400)
        resp = self._upload(title='X', doc_type='Luật', number='2/X', file=SimpleUploadedFile('a.docx', b'xx'))
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(LegalDocument.objects.filter(document_number__in=['1/X', '2/X']).exists())

    def test_api15_22_23_dates_source_and_domain(self, _emb):
        resp = self._upload(title='Luật Đất đai', doc_type='Luật', number='31/2024/QH15', content=_LAW_TEXT,
                            issued_date='2024-01-18', effective_date='2024-08-01', source_url='https://vbpl.vn/dd')
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(self._upload(title='Z', doc_type='Luật', number='4/Z', content=_LAW_TEXT,
                                      issued_date='18/01/2024').status_code, 400)
        rows = {d['document_number']: d for d in self.client.get('/api/admin/documents/?page_size=100').json()['documents']}
        dd = rows['31/2024/QH15']
        self.assertEqual((dd['domain'], dd['issued_date'], dd['effective_date'], dd['source_url']),
                         ('Đất đai', '18/01/2024', '01/08/2024', 'https://vbpl.vn/dd'))
        self.assertEqual(rows['60/2014/QH13']['domain'], 'Hộ tịch')
        doc_id = dd['id']
        put = self.client.put(f'/api/admin/documents/{doc_id}/', data=json.dumps({'effective_date': '', 'source_url': 'https://vbpl.vn/x'}),
                              content_type='application/json')
        self.assertEqual(put.status_code, 200, put.content)
        doc = LegalDocument.objects.get(id=doc_id)
        self.assertEqual((doc.effective_date, doc.source_url), (None, 'https://vbpl.vn/x'))

    def test_api22_lists_review_date_and_replacement(self, _emb):
        new = LegalDocument.objects.create(document_number='74/2025/QH15', title='Luật Việc làm mới', document_type='Luật')
        self.assertEqual(self._patch({'status': 'expired', 'replaced_by_id': new.id, 'last_checked_at': '2026-01-05'}).status_code, 200)
        rows = {d['document_number']: d for d in self.client.get('/api/admin/documents/?page_size=100').json()['documents']}
        old = rows['60/2014/QH13']
        self.assertEqual((old['status'], old['replaced_by_id'], old['replaced_by_number'], old['last_checked_iso']),
                         ('expired', new.id, '74/2025/QH15', '2026-01-05'))
        self.assertIsNone(rows['74/2025/QH15']['replaced_by_number'])

    def test_api15_embedding_failure_leaves_no_half_saved_document(self, emb):
        emb.side_effect = RuntimeError('model lỗi')
        resp = self._upload(title='Y', doc_type='Luật', number='3/Y', content=_LAW_TEXT)
        self.assertEqual(resp.status_code, 503)
        self.assertFalse(LegalDocument.objects.filter(document_number='3/Y').exists())

    def _patch(self, payload):
        return self.client.patch(f'/api/admin/documents/{self.doc.id}/validity/', data=json.dumps(payload),
                                 content_type='application/json')

    def test_api16_updates_status_date_and_replacement(self, _emb):
        new = LegalDocument.objects.create(document_number='99/2025/QH15', title='Luật mới', document_type='Luật')
        resp = self._patch({'status': 'expired', 'last_checked_at': '2026-11-01', 'replaced_by_id': new.id})
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body['status'], body['replaced_by_id']), ('expired', new.id))
        self.assertIn('updated_at', body)
        self.doc.refresh_from_db()
        self.assertEqual(timezone_local_date(self.doc.last_checked_at), '2026-11-01')

    def test_api16_validation(self, _emb):
        for payload in ({'status': 'Hết hiệu lực'}, {'replaced_by_id': 999999}, {'replaced_by_id': self.doc.id},
                        {'last_checked_at': '01/11/2026'}, {'last_checked_at': '2999-01-01'}, {'replaced_by_id': 'abc'}):
            self.assertEqual(self._patch(payload).status_code, 400, payload)
        self.assertEqual(self.client.post(f'/api/admin/documents/{self.doc.id}/validity/', data='{}',
                                          content_type='application/json').status_code, 405)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'active')

    def test_api23_content_change_rechunks_and_api24_reports_deleted_chunks(self, _emb):
        resp = self.client.put(f'/api/admin/documents/{self.doc.id}/', data=json.dumps({'content': _LAW_TEXT + '\n\nĐiều 3. Hiệu lực\nLuật này có hiệu lực từ ngày ký ban hành.'}),
                               content_type='application/json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(resp.json()['rechunked'])
        self.assertEqual(DocumentChunk.objects.filter(legal_document=self.doc).count(), 3)
        self.assertEqual(self.client.put(f'/api/admin/documents/{self.doc.id}/', data=json.dumps({'status': 'xyz'}),
                                         content_type='application/json').status_code, 400)

        resp = self.client.delete(f'/api/admin/documents/{self.doc.id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual((resp.json()['document_id'], resp.json()['deleted_chunks']), (self.doc.id, 3))
        self.assertFalse(DocumentChunk.objects.filter(legal_document_id=self.doc.id).exists())


def timezone_local_date(value):
    from django.utils import timezone
    return timezone.localtime(value).date().isoformat()


class AdminLoginApiTests(TestCase):
    def setUp(self):
        cache.clear()
        _User.objects.create_superuser('admin', 'a@example.com', ' pw with spaces ')

    def _login(self, pw, ip='198.51.100.7'):
        return self.client.post('/api/admin/login/', data=json.dumps({'username': 'admin', 'password': pw}),
                                content_type='application/json', HTTP_X_REAL_IP=ip)

    def test_login_returns_tokens_and_expires_in(self):
        resp = self._login(' pw with spaces ')
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertTrue(body['access'] and body['refresh'])
        self.assertEqual(body['expires_in'], 3600)  # Bảng 3.3

    def test_bruteforce_locked_after_5_failures_per_ip(self):
        for _ in range(5):
            self.assertEqual(self._login('sai').status_code, 401)
        resp = self._login(' pw with spaces ')   # đúng mật khẩu nhưng IP đang bị khóa
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.json()['code'], 'LOGIN_LOCKED')
        self.assertEqual(self._login(' pw with spaces ', ip='198.51.100.8').status_code, 200)

    def test_successful_login_resets_failure_counter(self):
        for _ in range(4):
            self._login('sai')
        self.assertEqual(self._login(' pw with spaces ').status_code, 200)
        for _ in range(4):
            self.assertEqual(self._login('sai').status_code, 401)


class DjangoAdminLoginGuardTests(TestCase):
    """/admin/login/ của Django khóa IP sau 5 lần sai, dùng chung bộ đếm với /api/admin/login/."""

    def setUp(self):
        cache.clear()
        _User.objects.create_superuser('admin', 'a@example.com', 'pw-dung-123')

    def _admin_login(self, pw, ip='198.51.100.7'):
        return self.client.post('/admin/login/', {'username': 'admin', 'password': pw, 'next': '/admin/'},
                                HTTP_X_REAL_IP=ip)

    def test_locked_after_5_failures_per_ip(self):
        for _ in range(5):
            self.assertEqual(self._admin_login('sai').status_code, 200)   # form báo sai mật khẩu
        resp = self._admin_login('pw-dung-123')                          # đúng mật khẩu nhưng IP đang bị khóa
        self.assertEqual(resp.status_code, 429)
        self.assertTrue(resp['Retry-After'])
        self.assertEqual(self._admin_login('pw-dung-123', ip='198.51.100.8').status_code, 302)

    def test_success_resets_counter(self):
        for _ in range(4):
            self._admin_login('sai')
        self.assertEqual(self._admin_login('pw-dung-123').status_code, 302)
        self.client.logout()
        for _ in range(4):
            self.assertEqual(self._admin_login('sai').status_code, 200)

    def test_counter_shared_with_api_login(self):
        for _ in range(3):
            self._admin_login('sai')
        for _ in range(2):
            self.client.post('/api/admin/login/', data=json.dumps({'username': 'admin', 'password': 'sai'}),
                             content_type='application/json', HTTP_X_REAL_IP='198.51.100.7')
        self.assertEqual(self._admin_login('pw-dung-123').status_code, 429)

    def test_get_login_page_not_counted(self):
        for _ in range(10):
            self.assertEqual(self.client.get('/admin/login/', HTTP_X_REAL_IP='198.51.100.7').status_code, 200)
        self.assertEqual(self._admin_login('pw-dung-123').status_code, 302)


class InspectorQueryApiTests(TestCase):
    def setUp(self):
        cache.clear()
        api_login(self.client, _User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        doc = LegalDocument.objects.create(document_number='60/2014/QH13', title='Luật Hộ tịch', document_type='Luật', status='active')
        self.c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 16', content='Thủ tục đăng ký khai sinh')
        self.c2 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 13', content='Thẩm quyền đăng ký khai sinh')

    def _q(self, **extra):
        payload = {'q': 'đăng ký khai sinh', 'top_k': 5, 'rerank': True, 'use_llm': True, 'use_rewrite': False}
        payload.update(extra)
        return self.client.post('/api/query/', data=json.dumps(payload), content_type='application/json')

    @patch('chatbot.views.ask_gemini_stream', return_value=iter(['Theo Điều 13 [2], UBND cấp xã đăng ký khai sinh.']))
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_api3_spec_keys_and_llm_answer(self, mock_ret, mock_rr, mock_llm):
        mock_ret.return_value = [(self.c1, 0.8), (self.c2, 0.7)]
        mock_rr.return_value = [(self.c1, 0.9), (self.c2, 0.85)]
        resp = self._q()
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        for key in ('rewritten_q', 'initial_chunks', 'reranked_chunks', 'llm_answer'):
            self.assertIn(key, body)
        self.assertEqual(len(body['initial_chunks']), 2)
        self.assertIn('UBND cấp xã', body['llm_answer'])
        self.assertEqual(body['llm_status'], 'answered')
        self.assertEqual(body['used_sources'], [{'index': 2, 'chunk_id': self.c2.id, 'match_type': 'marker'}])
        self.assertIn('llm_ms', body['timing'])

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_api3_no_llm_when_disabled_or_below_threshold(self, mock_ret, mock_rr, mock_llm):
        mock_ret.return_value = [(self.c1, 0.8)]
        mock_rr.return_value = [(self.c1, 0.9)]
        body = self._q(use_llm=False).json()
        self.assertEqual((body['llm_answer'], body['llm_status']), (None, 'skipped'))
        mock_rr.return_value = [(self.c1, 0.05)]
        body = self._q().json()
        self.assertEqual((body['llm_answer'], body['llm_status']), (None, 'refused_low_confidence'))
        mock_llm.assert_not_called()

    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_api3_gemini_failure_reported(self, mock_ret, mock_rr):
        from core.llm import GeminiUnavailableError
        mock_ret.return_value = [(self.c1, 0.8)]
        mock_rr.return_value = [(self.c1, 0.9)]
        with patch('chatbot.views.ask_gemini_stream', side_effect=GeminiUnavailableError('503')):
            body = self._q().json()
        self.assertEqual((body['llm_answer'], body['llm_status']), (None, 'llm_error'))

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_api3_returns_doc_status_threshold_and_prompt_payload(self, mock_ret, mock_rr, mock_llm):
        new_doc = LegalDocument.objects.create(document_number='99/2025/QH15', title='Luật mới', document_type='Luật')
        old = self.c1.legal_document
        old.status, old.replaced_by = 'partially_expired', new_doc
        old.save()
        mock_ret.return_value = [(self.c1, 0.8)]
        mock_rr.return_value = [(self.c1, 0.05)]   # dưới ngưỡng: không gọi Gemini nhưng vẫn trả payload
        body = self._q().json()
        mock_llm.assert_not_called()
        self.assertEqual(body['confidence_threshold'], 0.20)
        self.assertEqual(body['context_chunk_ids'], [self.c1.id])
        self.assertIn('Thủ tục đăng ký khai sinh', body['prompt_payload'])
        self.assertIn('đăng ký khai sinh', body['prompt_payload'].split('[CÂU HỎI CỦA NGƯỜI DÙNG]')[1])
        self.assertTrue(body['system_instruction'])
        for item in (body['initial_chunks'][0], body['reranked_chunks'][0]):
            self.assertEqual(item['doc_status'], 'partially_expired')
            self.assertEqual(item['doc_status_label'], 'Hết hiệu lực một phần')
            self.assertEqual(item['replaced_by_number'], '99/2025/QH15')
            self.assertEqual(item['char_count'], len('Thủ tục đăng ký khai sinh'))

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_api3_accepts_jwt_post_from_frontend_without_csrf_token(self, _ret, _rr):
        # Frontend (Vite/nginx) gọi bằng JWT ở header, không có CSRF token: không được trả 403
        from django.test import Client
        from rest_framework_simplejwt.tokens import RefreshToken
        token = RefreshToken.for_user(_User.objects.get(username='admin')).access_token
        client = Client(enforce_csrf_checks=True)
        resp = client.post('/api/query/', data=json.dumps({'q': 'đăng ký khai sinh', 'use_rewrite': False, 'use_llm': False}),
                           content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {token}',
                           HTTP_ORIGIN='http://localhost:5173')
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_api3_requires_post_and_valid_json(self):
        self.assertEqual(self.client.get('/api/query/?q=x').status_code, 405)
        self.assertEqual(self.client.post('/api/query/', data='{bad', content_type='application/json').status_code, 400)


# =====================================================================
# Input Sanitization, CORS Whitelist (mục 3.8) và OCR (mục 4.1.2)
# =====================================================================
from django.test import SimpleTestCase as _SimpleTestCase, override_settings as _override_settings


class InputSanitizationTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_html_and_script_removed_before_processing(self):
        resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': '<script>alert(1)</script><b>xin chào</b>'}),
                                content_type='application/json')
        events = parse_sse_events(b''.join(resp.streaming_content).decode('utf-8'))
        done = next(d for t, d in events if t == 'done')
        self.assertEqual(done['intent'], 'greeting')   # sau khi lọc còn "xin chào" -> đi tắt xã giao
        user_msg = ChatMessage.objects.get(session__session_id=done['session_id'], role='user')
        self.assertEqual(user_msg.content, 'xin chào')

    def test_only_tags_is_rejected_and_comparisons_kept(self):
        from chatbot.views import sanitize_question
        resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': '<img src=x onerror=alert(1)>'}),
                                content_type='application/json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(sanitize_question('lương < 5 triệu và > 3 triệu'), 'lương < 5 triệu và > 3 triệu')
        self.assertEqual(sanitize_question('<p onclick="x">hỏi\n  luật</p>'), 'hỏi luật')

    def test_oversized_raw_payload_rejected(self):
        resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': '<b>' * 3000}), content_type='application/json')
        self.assertEqual(resp.status_code, 400)


@_override_settings(CORS_ALLOWED_ORIGINS=['http://localhost:5173'])
class CorsWhitelistTests(TestCase):
    def test_allowed_origin_gets_cors_headers_including_session_token(self):
        resp = self.client.options('/api/chat/sessions/', HTTP_ORIGIN='http://localhost:5173',
                                   HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
                                   HTTP_ACCESS_CONTROL_REQUEST_HEADERS='x-session-token')
        self.assertEqual(resp['Access-Control-Allow-Origin'], 'http://localhost:5173')
        self.assertIn('x-session-token', resp['Access-Control-Allow-Headers'].lower())

    def test_other_origin_gets_no_cors_headers(self):
        resp = self.client.get('/api/chat/sessions/', HTTP_ORIGIN='https://evil.example', HTTP_X_SESSION_TOKEN='x')
        self.assertNotIn('Access-Control-Allow-Origin', resp)


class PostOcrCorrectionTests(_SimpleTestCase):
    def test_heading_normalisation_and_false_positives(self):
        from core.ocr import post_ocr_correct
        text = ('Ðiều l. Phạm vi điều chỉnh\nNội dung.\nĐiều 2 Đối tượng áp dụng\nĐiều lệ công ty không áp dụng.\n'
                'Điều 5 của Luật này được hiểu như sau\nĐiều 3: Giải thích từ ngữ\nĐiều 4O. Hiệu lực')
        fixed, warnings = post_ocr_correct(text)
        lines = fixed.splitlines()
        self.assertEqual(lines[0], 'Điều 1. Phạm vi điều chỉnh')
        self.assertEqual(lines[2], 'Điều 2. Đối tượng áp dụng')
        self.assertEqual(lines[3], 'Điều lệ công ty không áp dụng.')
        self.assertEqual(lines[4], 'Điều 5 của Luật này được hiểu như sau')
        self.assertEqual(lines[5], 'Điều 3. Giải thích từ ngữ')
        self.assertEqual(lines[6], 'Điều 40. Hiệu lực')
        self.assertEqual(warnings, ['Thiếu Điều 4–39 (nhảy từ Điều 3 sang Điều 40).'])

    def test_sequence_warnings(self):
        from core.ocr import check_article_sequence
        self.assertEqual(check_article_sequence('Điều 1. A\nĐiều 2. B\nĐiều 2a. C\nĐiều 3. D'), [])
        w = check_article_sequence('Điều 2. A\nĐiều 4. B\nĐiều 4. C\nĐiều 1. D')
        self.assertIn('Dãy Điều bắt đầu từ Điều 2 (không phải Điều 1).', w)
        self.assertIn('Thiếu Điều 3 (nhảy từ Điều 2 sang Điều 4).', w)
        self.assertIn('Điều 4 xuất hiện lặp lại.', w)
        self.assertIn('Thứ tự Điều bị đảo: Điều 4 đứng trước Điều 1.', w)
        self.assertTrue(check_article_sequence('không có điều nào')[0].startswith('Không nhận diện được'))

    def test_needs_ocr(self):
        from core.ocr import needs_ocr
        self.assertTrue(needs_ocr('', 3))
        self.assertTrue(needs_ocr('12 34', 1))
        self.assertFalse(needs_ocr('Điều 1. Phạm vi điều chỉnh của luật về đăng ký hộ tịch cho công dân', 1))

    def test_deskew_recovers_rotation(self):
        from PIL import Image, ImageDraw
        from core.ocr import estimate_skew
        img = Image.new('L', (1200, 900), 255)
        draw = ImageDraw.Draw(img)
        for y in range(80, 860, 40):
            draw.rectangle([100, y, 1100, y + 12], fill=0)   # các "dòng chữ"
        skewed = img.rotate(-3, expand=True, fillcolor=255)
        self.assertAlmostEqual(estimate_skew(skewed), 3.0, delta=0.5)


@patch('core.embedding.get_embeddings_batch', side_effect=_fake_embeddings)
class UploadScannedPdfTests(TestCase):
    def setUp(self):
        api_login(self.client, _User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))

    def _upload(self):
        return self.client.post('/api/admin/documents/upload/', {
            'title': 'Luật scan', 'doc_type': 'Luật', 'number': '77/2026/QH15',
            'file': SimpleUploadedFile('scan.pdf', b'%PDF-1.4 fake', content_type='application/pdf'),
        })

    def test_scanned_pdf_goes_through_ocr_and_returns_warnings(self, _emb):
        with patch('core.ocr.extract_pdf_text', return_value={
                'text': _LAW_TEXT, 'pages': 2, 'method': 'ocr', 'warnings': ['Thiếu Điều 3 (nhảy từ Điều 2 sang Điều 4).']}):
            resp = self._upload()
        self.assertEqual(resp.status_code, 201, resp.content)
        ext = resp.json()['extraction']
        self.assertEqual((ext['method'], ext['pages']), ('ocr', 2))
        self.assertEqual(ext['ocr_warnings'], ['Thiếu Điều 3 (nhảy từ Điều 2 sang Điều 4).'])
        self.assertEqual(resp.json()['total_chunks'], 2)

    def test_ocr_failure_is_reported_and_nothing_saved(self, _emb):
        from core.ocr import OcrError
        with patch('core.ocr.extract_pdf_text', side_effect=OcrError('Máy chủ chưa cài Tesseract OCR.')):
            resp = self._upload()
        self.assertEqual(resp.status_code, 422)
        self.assertIn('Tesseract', resp.json()['error'])
        self.assertFalse(LegalDocument.objects.filter(document_number='77/2026/QH15').exists())


class BenchmarkPacingTests(_SimpleTestCase):
    def test_llm_error_is_flagged_not_scored_and_calls_are_spaced(self):
        from core import benchmark_eval
        from core.llm import GeminiUnavailableError
        sleeps = []
        with patch.object(benchmark_eval, 'LLM_MIN_INTERVAL_SEC', 4.5), \
             patch.object(benchmark_eval, '_last_llm_call', 0.0), \
             patch('core.benchmark_eval.time.sleep', side_effect=sleeps.append), \
             patch('core.benchmark_eval.time.monotonic', side_effect=[100.0, 100.0, 101.0, 101.0]), \
             patch('core.llm.answer_legal_question', side_effect=['Trả lời [1]', GeminiUnavailableError('503')]):
            ok = benchmark_eval.call_llm_paced('q', 'ctx')
            bad = benchmark_eval.call_llm_paced('q', 'ctx')
        self.assertEqual((ok['answer'], ok['error']), ('Trả lời [1]', None))
        self.assertIsNone(bad['answer'])
        self.assertIn('503', bad['error'])
        self.assertEqual(sleeps, [3.5])   # lượt 2 cách lượt 1 chỉ 1 giây -> chờ thêm 3,5 giây


class AskGeminiFailureTests(_SimpleTestCase):
    def test_all_models_failing_raises_instead_of_returning_message(self):
        from core import llm
        client = MagicMock()
        client.models.generate_content.side_effect = RuntimeError('503 UNAVAILABLE')
        with patch.object(llm, 'get_gemini_client', return_value=client), \
             patch.object(llm, 'DEFAULT_MODEL', 'm1'), patch.object(llm, 'FALLBACK_MODELS', ['m2']):
            with self.assertRaises(llm.GeminiUnavailableError):
                llm.ask_gemini('q')
        self.assertEqual(client.models.generate_content.call_count, 2)


class HealthCheckTests(TestCase):
    def test_reports_real_count_and_degraded_when_db_fails(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual((resp.json()['status'], resp.json()['total_chunks']), ('online', DocumentChunk.objects.count()))
        with patch('chatbot.views.DocumentChunk.objects.count', side_effect=RuntimeError('db down')):
            resp = self.client.get('/')
        self.assertEqual(resp.status_code, 503)
        self.assertEqual((resp.json()['status'], resp.json()['total_chunks']), ('degraded', None))


class PublicProcedureListApiTests(TestCase):
    """API 11: thẻ danh sách cần mô tả, nhãn bản địa phương và ngày cập nhật (Figma 58:2)."""

    def test_list_includes_card_fields(self):
        Procedure.objects.create(
            name='Ninh Bình_Đính chính Giấy chứng nhận', procedure_code='LOCAL-01', category='Đất đai',
            description='Đối tượng thực hiện: Công dân Việt Nam', is_local=True, issuing_authority='UBND tỉnh Ninh Bình',
        )
        r = self.client.get('/api/procedures/?page_size=100')
        self.assertEqual(r.status_code, 200)
        item = next(p for p in r.json()['procedures'] if p['procedure_code'] == 'LOCAL-01')
        self.assertTrue(item['is_local'])
        self.assertEqual(item['issuing_authority'], 'UBND tỉnh Ninh Bình')
        self.assertTrue(item['description'].startswith('Đối tượng thực hiện'))
        self.assertRegex(item['updated_at'], r'^\d{2}:\d{2} \d{2}/\d{2}/\d{4}$')

    def test_detail_legal_documents_include_type_dates_and_source(self):
        from datetime import date
        from core.models import ProcedureDocument
        proc = Procedure.objects.create(name='Đăng ký kết hôn', procedure_code='HT-KH', category='Hộ tịch')
        doc = LegalDocument.objects.create(
            title='Luật Hộ tịch', document_number='60/2014/QH13', document_type='Luật', content='...',
            effective_date=date(2016, 1, 1), source_url='https://vbpl.vn/x', status='active',
        )
        ProcedureDocument.objects.create(procedure=proc, document=doc, note='Căn cứ pháp lý theo Cổng DVC')
        r = self.client.get(f'/api/procedures/{proc.id}/')
        self.assertEqual(r.status_code, 200)
        ld = r.json()['procedure']['legal_documents'][0]
        self.assertEqual((ld['document_type'], ld['effective_date'], ld['issued_date'], ld['source_url']),
                         ('Luật', '01/01/2016', None, 'https://vbpl.vn/x'))


# =====================================================================
# API trạng thái cho nút "Trực tuyến" (/api/health/)
# =====================================================================
class HealthApiTests(TestCase):
    """Báo máy chủ, CSDL và Gemini; trạng thái Gemini lấy từ lần gọi gần nhất, không gọi thử Gemini."""

    def setUp(self):
        cache.clear()

    def test_ok_and_llm_unknown_before_any_gemini_call(self):
        r = self.client.get('/api/health/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Cache-Control'], 'no-store')
        body = r.json()
        self.assertEqual((body['status'], body['database'], body['llm']), ('ok', 'ok', 'unknown'))

    def test_degraded_when_all_gemini_models_failed(self):
        from core import llm
        with patch.object(llm, 'get_gemini_client') as client:
            client.return_value.models.generate_content.side_effect = RuntimeError('503 UNAVAILABLE')
            with self.assertRaises(llm.GeminiUnavailableError):
                llm.ask_gemini('xin chào')
        body = self.client.get('/api/health/').json()
        self.assertEqual((body['status'], body['llm']), ('degraded', 'overloaded'))
        self.assertIsNotNone(body['llm_last_unavailable_at'])

    def test_back_to_ok_after_a_successful_gemini_call(self):
        from core import llm
        llm._mark_llm(False)
        with patch.object(llm, 'get_gemini_client') as client:
            client.return_value.models.generate_content.return_value = MagicMock(text='trả lời')
            llm.ask_gemini('xin chào')
        body = self.client.get('/api/health/').json()
        self.assertEqual((body['status'], body['llm']), ('ok', 'ok'))

    def test_stream_interrupted_marks_gemini_unavailable(self):
        from core import llm

        def broken_stream(**_kwargs):
            yield MagicMock(text='một phần')
            raise RuntimeError('503 UNAVAILABLE')

        with patch.object(llm, 'get_gemini_client') as client:
            client.return_value.models.generate_content_stream.side_effect = broken_stream
            with self.assertRaises(llm.GeminiUnavailableError):
                list(llm.ask_gemini_stream('câu hỏi'))
        self.assertEqual(self.client.get('/api/health/').json()['llm'], 'overloaded')

    def test_old_failure_no_longer_reported_as_overloaded(self):
        import time
        from core import llm
        cache.set(llm.LLM_LAST_UNAVAILABLE_KEY, time.time() - llm.LLM_UNAVAILABLE_WINDOW_SEC - 60)
        self.assertEqual(self.client.get('/api/health/').json()['status'], 'ok')

    def test_down_with_503_when_database_unavailable(self):
        with patch('chatbot.views.connection') as conn:
            conn.cursor.side_effect = Exception('connection refused')
            r = self.client.get('/api/health/')
        self.assertEqual(r.status_code, 503)
        self.assertEqual((r.json()['status'], r.json()['database']), ('down', 'unavailable'))

    def test_only_get_allowed(self):
        self.assertEqual(self.client.post('/api/health/').status_code, 405)


# =====================================================================
# Phạm vi tra cứu theo lĩnh vực (bộ chọn "Toàn bộ / Hộ tịch / Đất đai / Lao động – BHXH")
# =====================================================================
class ScopeFilterTests(TestCase):
    """Lọc chunk theo lĩnh vực: văn bản luật theo LegalDocument.category, thủ tục theo Procedure.category;
    văn bản chưa phân loại vẫn được tìm ở mọi phạm vi."""

    def setUp(self):
        cache.clear()
        mk_doc = lambda num, cat: LegalDocument.objects.create(
            title=f'Văn bản {num}', document_number=num, document_type='Luật', content='x', category=cat)
        mk_chunk = lambda **kw: DocumentChunk.objects.create(reference='Điều 1', content='x', embedding=[0.1] * 1024, **kw)
        self.c_hotich = mk_chunk(legal_document=mk_doc('1/HT', 'Hộ tịch'))
        self.c_datdai = mk_chunk(legal_document=mk_doc('2/DD', 'Đất đai'))
        self.c_chua_phan_loai = mk_chunk(legal_document=mk_doc('3/X', ''))
        mk_proc = lambda code, cat: Procedure.objects.create(name=f'Thủ tục {code}', procedure_code=code, category=cat)
        self.p_laodong = mk_chunk(procedure=mk_proc('LD', 'Lao động'), chunk_type='procedure')
        self.p_baohiem = mk_chunk(procedure=mk_proc('BH', 'Bảo hiểm'), chunk_type='procedure')
        self.p_datdai = mk_chunk(procedure=mk_proc('DD', 'Đất đai'), chunk_type='procedure')

    def _ids(self, category):
        from core.retriever import retrieve_with_scores
        with patch('core.retriever.get_embedding', return_value=[0.1] * 1024):
            return {c.id for c, _ in retrieve_with_scores('câu hỏi', top_k=50, category=category)}

    def test_no_scope_returns_everything(self):
        self.assertEqual(len(self._ids(None)), 6)

    def test_dat_dai_keeps_land_laws_procedures_and_uncategorized(self):
        self.assertEqual(self._ids('Đất đai'), {self.c_datdai.id, self.p_datdai.id, self.c_chua_phan_loai.id})

    def test_lao_dong_includes_insurance_procedures(self):
        self.assertEqual(self._ids('Lao động'), {self.p_laodong.id, self.p_baohiem.id, self.c_chua_phan_loai.id})

    def test_unknown_scope_is_ignored(self):
        self.assertEqual(len(self._ids('Hình sự')), 6)

    def test_migration_maps_all_29_documents_to_valid_scopes(self):
        import importlib
        from core.retriever import RETRIEVAL_SCOPES
        mig = importlib.import_module('core.migrations.0007_legaldocument_category')
        self.assertEqual(len(mig.CATEGORY_BY_NUMBER), 29)
        self.assertTrue(set(mig.CATEGORY_BY_NUMBER.values()) <= set(RETRIEVAL_SCOPES))


class ChatStreamScopeTests(TestCase):
    """API chat nhận category, chỉ truyền phạm vi hợp lệ xuống bộ truy xuất; từ chối trong một lĩnh vực thì nhắc chọn Toàn bộ."""

    def setUp(self):
        cache.clear()

    def _ask(self, payload):
        resp = self.client.post('/api/chat/stream/', data=json.dumps(payload), content_type='application/json')
        return b''.join(resp.streaming_content).decode('utf-8')

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_valid_scope_passed_and_refusal_mentions_it(self, mock_retrieve, _rerank):
        body = self._ask({'q': 'thủ tục đăng ký khai sinh', 'category': 'Đất đai', 'use_rewrite': False})
        self.assertEqual(mock_retrieve.call_args.kwargs['category'], 'Đất đai')
        self.assertIn('trong lĩnh vực Đất đai mà bạn đã chọn', body)
        self.assertIn('"scope": "Đất đai"', body)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_invalid_or_missing_scope_means_everything(self, mock_retrieve, _rerank):
        body = self._ask({'q': 'thủ tục đăng ký khai sinh', 'category': 'Hình sự', 'use_rewrite': False})
        self.assertIsNone(mock_retrieve.call_args.kwargs['category'])
        self.assertIn('trong phạm vi cơ sở dữ liệu hiện tại', body)


@patch('core.embedding.get_embeddings_batch', side_effect=_fake_embeddings)
class AdminDocumentCategoryTests(TestCase):
    def setUp(self):
        api_login(self.client, _User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))

    def _upload(self, **extra):
        return self.client.post('/api/admin/documents/upload/', {
            'title': 'Luật thử', 'doc_type': 'Luật', 'number': '88/2026/QH15', 'content': _LAW_TEXT, **extra})

    def test_upload_saves_category(self, _emb):
        resp = self._upload(category='Hộ tịch')
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(LegalDocument.objects.get(document_number='88/2026/QH15').category, 'Hộ tịch')

    def test_upload_rejects_unknown_category(self, _emb):
        self.assertEqual(self._upload(category='Hình sự').status_code, 400)
        self.assertFalse(LegalDocument.objects.filter(document_number='88/2026/QH15').exists())

    def test_edit_changes_and_clears_category(self, _emb):
        self._upload(category='Đất đai')
        doc = LegalDocument.objects.get(document_number='88/2026/QH15')
        put = lambda data: self.client.put(f'/api/admin/documents/{doc.id}/', data=json.dumps(data), content_type='application/json')
        self.assertEqual(put({'category': 'Lao động'}).status_code, 200)
        doc.refresh_from_db()
        self.assertEqual(doc.category, 'Lao động')
        self.assertEqual(put({'category': ''}).status_code, 200)
        doc.refresh_from_db()
        self.assertEqual(doc.category, '')
        self.assertEqual(put({'category': 'Hình sự'}).status_code, 400)


# =====================================================================
# Hội thoại nhiều lượt: prompt trả lời thấy câu hỏi trước; lượt đầu không đổi
# =====================================================================
class MultiTurnPromptTests(TestCase):
    def setUp(self):
        cache.clear()
        doc = LegalDocument.objects.create(document_number='45/2019/QH14', title='Bộ luật Lao động', document_type='Bộ luật', status='active')
        self.chunk = DocumentChunk.objects.create(legal_document=doc, reference='Điều 35', content='Báo trước ít nhất 45 ngày')
        self.prompts = []

    def _run(self, questions):
        """Chạy lần lượt các câu qua API chat thật (giả lập mô hình); trả prompt gửi Gemini của từng câu pháp lý."""
        def fake_stream(**kwargs):
            self.prompts.append(kwargs['prompt'])
            return iter(['Theo Điều 35 [1].'])

        sid, token = None, None
        with patch('chatbot.views.ask_gemini_stream', side_effect=fake_stream), \
                patch('chatbot.views.retrieve_with_scores', return_value=[(self.chunk, 0.8)]), \
                patch('chatbot.views.rerank', return_value=[(self.chunk, 0.9)]), \
                patch('chatbot.views.rewrite_and_classify_query',
                      side_effect=lambda q, chat_history=None: {'intent': 'legal', 'query': f'diễn giải của {q}'}):
            for q in questions:
                headers = {'HTTP_X_SESSION_TOKEN': token} if token else {}
                resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': q, **({'session_id': sid} if sid else {})}),
                                        content_type='application/json', **headers)
                events = parse_sse_events(b''.join(resp.streaming_content).decode('utf-8'))
                first = next(d for t, d in events if t == 'session')
                sid, token = first['session_id'], first.get('session_token') or token
        return self.prompts

    def test_first_turn_prompt_is_unchanged(self):
        from core.retriever import format_context_for_llm
        q = 'Người lao động nghỉ việc phải báo trước bao nhiêu ngày?'
        expected = f"""[NGỮ CẢNH TÀI LIỆU PHÁP LUẬT VÀ THỦ TỤC ĐÃ ĐƯỢC TRA CỨU]:
{format_context_for_llm([self.chunk])}

---
[CÂU HỎI CỦA NGƯỜI DÙNG]:
{q}

---
Hãy căn cứ nghiêm ngặt vào các thông tin trong phần [NGỮ CẢNH TÀI LIỆU] ở trên để trả lời đầy đủ, chính xác, có trích dẫn điều khoản luật rõ ràng cho người dùng:"""
        self.assertEqual(self._run([q]), [expected])

    def test_second_turn_keeps_raw_question_and_previous_question(self):
        q1, q2 = 'Người lao động nghỉ việc phải báo trước bao nhiêu ngày?', 'không xác định thời hạn'
        p = self._run([q1, q2])[1]
        self.assertIn(f'- {q1}\n', p)
        self.assertIn(f'[CÂU HỎI HIỆN TẠI - trả lời câu này]:\n{q2}\n', p)
        self.assertIn(f'chỉ tham khảo]:\ndiễn giải của {q2}', p)

    def test_third_turn_still_sees_the_first_topic(self):
        qs = ['Người lao động nghỉ việc phải báo trước bao nhiêu ngày?', '12–36 tháng', 'vậy đang thử việc thì sao?']
        p = self._run(qs)[2]
        self.assertIn(f'- {qs[0]}\n- {qs[1]}\n', p)
        self.assertNotIn(f'- {qs[2]}', p)

    def test_fourth_turn_keeps_only_two_previous_questions(self):
        qs = ['câu hỏi luật số một', 'câu hỏi luật số hai', 'câu hỏi luật số ba', 'câu hỏi luật số bốn']
        p = self._run(qs)[3]
        self.assertNotIn(qs[0], p)
        self.assertIn(f'- {qs[1]}\n- {qs[2]}\n', p)

    def test_smalltalk_between_does_not_push_out_the_question(self):
        q1, q3 = 'Người lao động nghỉ việc phải báo trước bao nhiêu ngày?', 'không xác định thời hạn'
        p = self._run([q1, 'cảm ơn', q3])
        self.assertEqual(len(p), 2)
        self.assertIn(f'- {q1}\n', p[1])
        self.assertNotIn('- cảm ơn', p[1])

    def test_first_legal_question_after_smalltalk_is_unchanged(self):
        self.assertNotIn('CÁC CÂU HỎI TRƯỚC', self._run(['xin chào', 'nghỉ việc phải báo trước bao nhiêu ngày'])[0])

    def test_other_session_questions_do_not_leak(self):
        self._run(['câu hỏi riêng của phiên khác'])
        self.prompts.clear()
        self.assertNotIn('phiên khác', self._run(['câu một của phiên mới', 'câu hai của phiên mới'])[1])


class RewriterHistoryTests(TestCase):
    def test_bot_reply_keeps_head_and_tail(self):
        from core import llm
        reply = 'ĐẦU ' + 'x' * 900 + ' Bạn đang ký loại hợp đồng nào?'
        with patch.object(llm, 'ask_gemini', return_value='{"intent": "legal", "query": "q"}') as ask:
            llm.rewrite_and_classify_query('không xác định thời hạn', chat_history=[
                {'sender': 'user', 'content': 'nghỉ việc báo trước bao lâu'}, {'sender': 'assistant', 'content': reply}])
        prompt = ask.call_args.kwargs['prompt']
        self.assertIn('LawBot AI: ĐẦU', prompt)
        self.assertIn('Bạn đang ký loại hợp đồng nào?', prompt)
        self.assertNotIn('x' * 400, prompt)

    def test_short_reply_is_kept_whole(self):
        from core.llm import _shorten_bot_reply
        self.assertEqual(_shorten_bot_reply('a' * 300), 'a' * 300)


# =====================================================================
# Gemini bị ngắt giữa chừng: sinh lại từ đầu bằng mô hình dự phòng thay vì báo quá tải ngay
# =====================================================================
class StreamRestartTests(TestCase):
    def setUp(self):
        cache.clear()

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_reset_event_and_only_regenerated_answer_is_saved(self, mock_retrieve, mock_rerank, mock_gemini):
        from core.llm import STREAM_RESET
        doc = LegalDocument.objects.create(document_number='07/2024/QH15', title='Luật Z', document_type='Luật', status='active')
        c1 = DocumentChunk.objects.create(legal_document=doc, reference='Điều 4', content='A')
        mock_retrieve.return_value = [(c1, 0.8)]
        mock_rerank.return_value = [(c1, 0.9)]
        mock_gemini.return_value = iter(['Phần dở của mô hình chính', STREAM_RESET, 'Theo Điều 4 [1], câu trả lời đầy đủ.'])

        resp = self.client.post('/api/chat/stream/', data=json.dumps({'q': 'hỏi luật Z'}), content_type='application/json')
        events = parse_sse_events(b''.join(resp.streaming_content).decode('utf-8'))
        types = [t for t, _ in events]
        self.assertIn('reset', types)
        self.assertLess(types.index('reset'), len(types) - 1 - types[::-1].index('token'))  # có token sau reset
        done = next(d for t, d in events if t == 'done')
        self.assertFalse(done.get('llm_error'))
        self.assertTrue(mock_gemini.call_args.kwargs['restart_on_interrupt'])
        bot = ChatMessage.objects.get(id=done['message_id'])
        self.assertEqual(bot.content, 'Theo Điều 4 [1], câu trả lời đầy đủ.')
        self.assertFalse(bot.is_unanswered)


class AskGeminiStreamRestartTests(TestCase):
    def setUp(self):
        cache.clear()

    def _client(self, behaviours):
        """behaviours: danh sách theo thứ tự model; mỗi phần tử là list chunk, chuỗi 'BREAK' = ngắt tại đó."""
        calls = iter(behaviours)

        def stream(**_kwargs):
            for part in next(calls):
                if part == 'BREAK':
                    raise RuntimeError('503 UNAVAILABLE')
                yield MagicMock(text=part)

        client = MagicMock()
        client.models.generate_content_stream.side_effect = stream
        return client

    def test_interrupted_model_restarts_with_next_fallback(self):
        from core import llm
        with patch.object(llm, 'get_gemini_client', return_value=self._client([['phần dở', 'BREAK'], ['câu ', 'đầy đủ']])):
            out = list(llm.ask_gemini_stream('câu hỏi', restart_on_interrupt=True))
        self.assertEqual(out, ['phần dở', llm.STREAM_RESET, 'câu ', 'đầy đủ'])

    def test_all_models_interrupted_still_raises(self):
        from core import llm
        n = 1 + len([m for m in llm.FALLBACK_MODELS if m != llm.DEFAULT_MODEL])
        with patch.object(llm, 'get_gemini_client', return_value=self._client([['dở', 'BREAK']] * n)):
            with self.assertRaises(llm.GeminiUnavailableError):
                list(llm.ask_gemini_stream('câu hỏi', restart_on_interrupt=True))


class AdminEscapeTests(TestCase):
    """Dữ liệu người dùng ẩn danh nhập phải được escape trên Django Admin, và không làm sập trang."""

    PAYLOAD = '<script src=//a.bc></script>'

    def setUp(self):
        cache.clear()
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        # Ghi thẳng DB: mô phỏng dữ liệu đã lưu trước khi có lớp lọc ở API
        self.session = ChatSession.objects.create(title=self.PAYLOAD)

    def _message(self, **kw):
        return ChatMessage.objects.create(session=self.session, role='assistant', sender='bot', content='x', **kw)

    def _page(self, name, *args):
        from django.urls import reverse
        res = self.client.get(reverse(f'admin:{name}', args=args))
        self.assertEqual(res.status_code, 200)
        return res.content.decode('utf-8')

    def test_message_list_escapes_session_title(self):
        self._message()
        html = self._page('chatbot_chatmessage_changelist')
        self.assertNotIn(self.PAYLOAD, html)
        self.assertIn('&lt;script src=//a.bc&gt;', html)

    def test_braces_in_title_do_not_break_message_list(self):
        self._message()
        for title in ('Cho hỏi {x}', 'a } b', '{0.__class__}'):
            with self.subTest(title=title):
                ChatSession.objects.filter(pk=self.session.pk).update(title=title)
                self.assertIn(title, self._page('chatbot_chatmessage_changelist'))

    def test_session_page_escapes_rewritten_query(self):
        self._message(rewritten_query=self.PAYLOAD + ' {x}')
        html = self._page('chatbot_chatsession_change', self.session.pk)
        self.assertNotIn(self.PAYLOAD, html)
        self.assertIn('{x}', html)

    def test_message_page_escapes_sources_and_timing(self):
        msg = self._message(
            sources=[{'reference': self.PAYLOAD, 'source_title': '{x}', 'snippet': '<img src=x onerror=1>', 'score': 0.5}],
            timing={'total_ms': 1234, 'llm_ms': self.PAYLOAD})
        html = self._page('chatbot_chatmessage_change', msg.pk)
        self.assertNotIn(self.PAYLOAD, html)
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;img src=x onerror=1&gt;', html)
        self.assertIn('1234 ms', html)

    def test_message_page_shows_rewrite_time(self):
        msg = self._message(timing={'rewrite_ms': 1234.5, 'retriever_ms': 1, 'reranker_ms': 2, 'llm_ms': 3, 'total_ms': 1240.5})
        html = self._page('chatbot_chatmessage_change', msg.pk)
        self.assertRegex(html, r'Query Rewriter:</td><td[^>]*>1234\.5 ms')

    def test_core_admin_escapes_procedure_and_document(self):
        from core.models import Procedure
        Procedure.objects.create(procedure_code='T1', name='khac', category='Hộ tịch', level='<u>cap</u>')
        proc = Procedure.objects.create(procedure_code='T2', name='<b>TT</b> {x}', category='Hộ tịch')
        doc = LegalDocument.objects.create(title='t', document_number='<i>1</i> {x}', document_type='Luật')
        DocumentChunk.objects.create(procedure=proc, chunk_type='procedure', reference='r', content='c')
        DocumentChunk.objects.create(legal_document=doc, chunk_type='law', reference='r', content='c')
        chunks = self._page('core_documentchunk_changelist')
        self.assertIn('&lt;b&gt;TT&lt;/b&gt; {x}', chunks)
        self.assertIn('&lt;i&gt;1&lt;/i&gt; {x}', chunks)
        self.assertNotIn('<b>TT</b>', chunks)
        self.assertNotIn('<u>cap</u>', self._page('core_procedure_changelist'))
        self._page('core_legaldocument_changelist')
        self._page('core_legaldocument_change', doc.pk)

    def test_format_html_never_gets_an_fstring(self):
        """Chặn viết lại format_html(f'...'): f-string ghép dữ liệu trước nên không được escape."""
        from pathlib import Path
        for name in ('chatbot/admin.py', 'core/admin.py'):
            src = (Path(settings.BASE_DIR) / name).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r"(format_html|mark_safe)\(\s*f['\"]", src), name)

    def test_api_strips_tags_from_titles(self):
        def create(title):
            return self.client.post('/api/chat/sessions/new/', data=json.dumps({'title': title}),
                                    content_type='application/json')
        self.assertEqual(create('<script>x</script><b>Đất</b> đai').json()['title'], 'Đất đai')
        res = create(self.PAYLOAD)
        self.assertEqual((res.status_code, res.json()['title']), (201, 'Cuộc trò chuyện mới'))
        sid, tok = res.json()['session_id'], res.json()['session_token']
        res = self.client.post(f'/api/chat/sessions/{sid}/', data=json.dumps({'title': '<i>Hộ</i> tịch'}),
                               content_type='application/json', HTTP_X_SESSION_TOKEN=tok)
        self.assertEqual(res.json()['session']['title'], 'Hộ tịch')


class AdminApiAuthTests(TestCase):
    """API quản trị chỉ nhận Bearer JWT: cookie phiên Django Admin không đủ (chống CSRF)."""

    def setUp(self):
        from django.contrib.auth.models import User
        cache.clear()
        self.admin = User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123')
        doc = LegalDocument.objects.create(document_number='60/2014/QH13', title='Luật Hộ tịch',
                                           document_type='Luật', status='active')
        self.chunk = DocumentChunk.objects.create(legal_document=doc, reference='Điều 16', content='nội dung',
                                                  metadata={'validity_status': 'active'})
        self.url = f'/api/admin/chunks/{self.chunk.id}/validity/'

    def _send(self, method='patch', body='{"validity_status": "repealed"}'):
        return getattr(self.client, method)(self.url, data=body, content_type='application/json')

    def _status(self):
        self.chunk.refresh_from_db()
        return self.chunk.metadata['validity_status']

    def test_every_admin_api_rejects_session_cookie(self):
        from chatbot import urls
        self.client.force_login(self.admin)
        patterns = [p for p in urls.urlpatterns
                    if str(p.pattern).startswith(('api/admin/', 'api/query/')) and p.name != 'admin_login_api']
        self.assertGreaterEqual(len(patterns), 11)
        for p in patterns:
            url = '/' + re.sub(r'<[^>]+>', '1', str(p.pattern))
            with self.subTest(api=p.name):
                codes = {self.client.generic(m, url, '{}', content_type='application/json').status_code
                         for m in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')}
                self.assertIn(401, codes)
                self.assertLessEqual(codes, {401, 405})

    def test_cookie_cannot_change_chunk(self):
        self.client.force_login(self.admin)
        self.assertEqual(self._send().status_code, 401)
        self.assertEqual(self._status(), 'active')

    def test_bearer_still_works_and_staff_is_required(self):
        from django.contrib.auth.models import User
        api_login(self.client, self.admin)
        self.assertEqual(self._send().status_code, 200)
        self.assertEqual(self._status(), 'repealed')
        api_login(self.client, User.objects.create_user('thuong', password='pw-test-123'))
        self.assertEqual(self._send().status_code, 403)

    def test_staff_cookie_does_not_help_a_normal_user_token(self):
        from django.contrib.auth.models import User
        self.client.force_login(self.admin)
        api_login(self.client, User.objects.create_user('thuong', password='pw-test-123'))
        self.assertEqual(self._send().status_code, 403)
        self.assertEqual(self._status(), 'active')

    def test_chunk_validity_is_patch_only_and_needs_json_object(self):
        api_login(self.client, self.admin)
        for method in ('post', 'put', 'delete'):
            self.assertEqual(self._send(method).status_code, 405, method)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        for body in ('không phải json', '[1]', '"x"'):
            self.assertEqual(self._send(body=body).status_code, 400, body)
        self.assertEqual(self._status(), 'active')


class ChatPostOnlyTests(TestCase):
    """API 2 (hỏi đáp) và API 5 (tạo phiên) chỉ nhận POST: link hay thẻ <img> ở trang khác không gọi được."""

    def setUp(self):
        cache.clear()

    @patch('chatbot.views.retrieve_with_scores')
    def test_stream_rejects_other_methods_without_work_or_quota(self, mock_retrieve):
        for method in ('GET', 'PUT', 'PATCH', 'DELETE'):
            with self.subTest(method=method):
                res = self.client.generic(method, '/api/chat/stream/?q=th%E1%BB%A7+t%E1%BB%A5c+khai+sinh')
                self.assertEqual(res.status_code, 405)
                self.assertEqual(res['Allow'], 'POST')
        mock_retrieve.assert_not_called()
        self.assertEqual(ChatSession.objects.count(), 0)
        self.assertIsNone(cache.get('rl:req_rate:127.0.0.1'))

    def test_create_session_rejects_get_and_keeps_hourly_quota(self):
        for _ in range(6):
            self.assertEqual(self.client.get('/api/chat/sessions/new/').status_code, 405)
        self.assertEqual(ChatSession.objects.count(), 0)
        res = self.client.post('/api/chat/sessions/new/', data='{}', content_type='application/json')
        self.assertEqual(res.status_code, 201)

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_post_ignores_question_in_query_string(self, mock_retrieve, _rerank):
        res = self.client.post('/api/chat/stream/?q=th%E1%BB%A7+t%E1%BB%A5c', data='{}', content_type='application/json')
        self.assertEqual(res.status_code, 400)
        mock_retrieve.assert_not_called()

    @patch('chatbot.views.rerank', return_value=[])
    @patch('chatbot.views.retrieve_with_scores', return_value=[])
    def test_post_json_and_form_still_work(self, mock_retrieve, _rerank):
        for kw in ({'data': json.dumps({'q': 'thủ tục đăng ký khai sinh', 'use_rewrite': False}),
                    'content_type': 'application/json'},
                   {'data': {'q': 'thủ tục đăng ký khai sinh', 'use_rewrite': 'false'}}):
            res = self.client.post('/api/chat/stream/', **kw)
            self.assertEqual(res.status_code, 200)
            b''.join(res.streaming_content)
        self.assertEqual(mock_retrieve.call_count, 2)


class ProxyAndCacheSettingsTests(TestCase):
    def test_rate_limit_counter_survives_many_other_keys(self):
        from chatbot.views import hit_rate_limit
        cache.clear()
        for _ in range(3):
            hit_rate_limit('rl:req_rate:203.0.113.9', 30, 60)
        cache.set_many({f'rl:req_rate:10.0.{i // 250}.{i % 250}': 1 for i in range(2000)})
        self.assertEqual(cache.get('rl:req_rate:203.0.113.9'), 3)

    def test_forwarded_proto_is_ignored_unless_trusted(self):
        from django.test import RequestFactory, override_settings
        req = RequestFactory().get('/', HTTP_X_FORWARDED_PROTO='https')
        self.assertIsNone(getattr(settings, 'SECURE_PROXY_SSL_HEADER', None))
        self.assertFalse(req.is_secure())
        with override_settings(SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO', 'https')):
            self.assertTrue(req.is_secure())

    def test_trust_flag_is_read_from_environment(self):
        import subprocess
        import sys
        code = ('import django, os; django.setup(); from django.conf import settings; '
                'print(getattr(settings, "SECURE_PROXY_SSL_HEADER", None))')
        for flag, want in (('True', "('HTTP_X_FORWARDED_PROTO', 'https')"), ('False', 'None'), (None, 'None')):
            env = {k: v for k, v in __import__('os').environ.items() if k != 'TRUST_X_FORWARDED_PROTO'}
            env.update({'DJANGO_SETTINGS_MODULE': 'config.settings', 'DJANGO_SECRET_KEY': 'x'})
            if flag:
                env['TRUST_X_FORWARDED_PROTO'] = flag
            out = subprocess.run([sys.executable, '-c', code], env=env, cwd=settings.BASE_DIR,
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout.strip().splitlines()[-1], want, (flag, out.stderr[-500:]))


class SourceUrlAndFeedbackLimitTests(TestCase):
    """source_url chỉ nhận http/https (được đặt vào thẻ <a href>); góp ý ẩn danh có giới hạn độ dài."""

    def setUp(self):
        from django.contrib.auth.models import User
        cache.clear()
        self.doc = LegalDocument.objects.create(document_number='60/2014/QH13', title='Luật Hộ tịch',
                                                document_type='Luật', status='active', source_url='https://vbpl.vn/x')
        self.chunk = DocumentChunk.objects.create(legal_document=self.doc, reference='Điều 16', content='nội dung')
        self.admin = User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123')

    def _put_url(self, url):
        from rest_framework_simplejwt.tokens import AccessToken
        return self.client.put(f'/api/admin/documents/{self.doc.id}/', data=json.dumps({'source_url': url}),
                               content_type='application/json',
                               HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.admin)}')

    def test_admin_rejects_non_http_source_url(self):
        for bad in ('javascript:alert(1)', ' JavaScript:alert(1)', 'data:text/html,<b>x</b>', 'vbpl.vn/x',
                    'ftp://vbpl.vn/x', 'https://', 'https://[bad', 'https://vbpl.vn/' + 'a' * 200, 123):
            with self.subTest(url=bad):
                self.assertEqual(self._put_url(bad).status_code, 400)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.source_url, 'https://vbpl.vn/x')
        for good, saved in (('  HTTPS://vbpl.vn/van-ban/1  ', 'HTTPS://vbpl.vn/van-ban/1'), ('', '')):
            self.assertEqual(self._put_url(good).status_code, 200)
            self.doc.refresh_from_db()
            self.assertEqual(self.doc.source_url, saved)

    def test_public_api_hides_unsafe_url_already_in_database(self):
        LegalDocument.objects.filter(pk=self.doc.pk).update(source_url='javascript:alert(1)')
        body = json.dumps(self.client.get(f'/api/chat/chunks/{self.chunk.id}/').json(), ensure_ascii=False)
        self.assertIn('"source_url": ""', body)
        self.assertNotIn('javascript', body)

    def _rate(self, comment):
        s = ChatSession.objects.create(title='s')
        msg = ChatMessage.objects.create(session=s, role='assistant', sender='bot', content='x')
        return msg, self.client.post(f'/api/chat/messages/{msg.id}/feedback/', data=json.dumps({'rating': -1, 'comment': comment}),
                                     content_type='application/json', HTTP_X_SESSION_TOKEN=s.session_token)

    def test_feedback_length_is_limited(self):
        from chatbot.models import Feedback
        from chatbot.views import MAX_FEEDBACK_LENGTH
        msg, res = self._rate('x' * (MAX_FEEDBACK_LENGTH + 1))
        self.assertEqual(res.status_code, 400)
        msg.refresh_from_db()
        self.assertIsNone(msg.rating)
        msg, res = self._rate('  ' + 'x' * MAX_FEEDBACK_LENGTH + '  ')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(Feedback.objects.get(message=msg).comment), MAX_FEEDBACK_LENGTH)
        send = lambda text: self.client.post('/api/feedback/', data=json.dumps({'content': text}), content_type='application/json')
        self.assertEqual(send('y' * (MAX_FEEDBACK_LENGTH + 1)).status_code, 400)
        self.assertEqual(send('y' * MAX_FEEDBACK_LENGTH).status_code, 201)
        self.assertEqual(Feedback.objects.filter(feedback_type='SYSTEM_FEEDBACK').count(), 1)


class FiveLawScopeTests(TestCase):
    """Phạm vi 5 luật liên quan (core/law_scope.py, ý kiến thầy 25/11/2026)."""

    def setUp(self):
        cache.clear()
        mk = lambda num, title: LegalDocument.objects.create(document_number=num, title=title, document_type='Luật', status='active')
        nha_o, nuoi, dat = mk('27/2023/QH15', 'Luật Nhà ở'), mk('52/2010/QH12', 'Luật Nuôi con nuôi'), mk('31/2024/QH15', 'Luật Đất đai')
        ch = lambda doc, ref, text, **meta: DocumentChunk.objects.create(legal_document=doc, reference=ref, content=text, metadata=meta)
        self.d9 = ch(nha_o, 'Điều 9, Khoản 2', 'NOIDUNG_D9 cấp Giấy chứng nhận khi mua bán nhà ở có thời hạn')
        self.d166 = ch(nha_o, 'Điều 166', 'NOIDUNG_D166 xử lý mua bán nhà ở có thời hạn')
        self.d4 = ch(nha_o, 'Điều 4', 'NOIDUNG_D4 chính sách phát triển nhà ở', article='4')
        self.nuoi = ch(nuoi, 'Điều 14', 'NOIDUNG_NUOI điều kiện người nhận nuôi con nuôi')
        self.dat = ch(dat, 'Điều 148, Khoản 1', 'NOIDUNG_DAT cấp Giấy chứng nhận quyền sở hữu tài sản')

    def test_article_rules(self):
        from core.law_scope import out_of_scope_law, apply_law_scope
        self.assertIsNone(out_of_scope_law(self.d9))
        self.assertEqual(out_of_scope_law(self.d166), '27/2023/QH15')
        self.assertEqual(out_of_scope_law(self.d4), '27/2023/QH15')
        self.assertEqual(out_of_scope_law(self.nuoi), '52/2010/QH12')
        self.assertIsNone(out_of_scope_law(self.dat))                       # luật khác: không giới hạn
        self.d166.metadata = {'article': '9'}
        self.assertIsNone(out_of_scope_law(self.d166))                      # ưu tiên metadata.article
        kept, laws = apply_law_scope([(self.d9, .9), (self.d4, .8), (self.dat, .7)])
        self.assertEqual(([c for c, _ in kept], laws), ([self.d9, self.dat], ['27/2023/QH15']))
        self.assertEqual(apply_law_scope([(self.nuoi, .9)]), ([], ['52/2010/QH12']))

    def _ask(self, q, use_rewrite=False):
        res = self.client.post('/api/chat/stream/', data=json.dumps({'q': q, 'use_rewrite': use_rewrite}),
                               content_type='application/json')
        return b''.join(res.streaming_content).decode('utf-8')

    @patch('chatbot.views.ask_gemini_stream')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_out_of_scope_context_is_refused_without_substitute(self, mock_ret, mock_rr, mock_llm):
        mock_ret.return_value = [(self.nuoi, .8), (self.dat, .5)]
        # Đoạn Luật Đất đai qua ngưỡng 0,20 nhưng dưới 50% điểm cao nhất: không được lấy thế chỗ
        mock_rr.return_value = [(self.nuoi, .91), (self.dat, .34)]
        with patch('core.llm.restore_vietnamese_query', return_value='Người nhận nuôi con nuôi cần điều kiện gì?') as rw:
            body = self._ask('nguoi nhan nuoi con nuoi can dk gi', use_rewrite=True)   # gõ tắt, không dấu
        rw.assert_called_once()
        mock_llm.assert_not_called()
        self.assertIn('Luật Nuôi con nuôi', body)
        self.assertIn('"is_refused": true', body)
        msg = ChatMessage.objects.get(role='assistant')
        self.assertTrue(msg.is_unanswered)
        self.assertEqual(msg.sources, [])

    @patch('chatbot.views.ask_gemini_stream', return_value=iter(['Theo [1] ...']))
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_mixed_context_drops_only_out_of_scope_chunks(self, mock_ret, mock_rr, mock_llm):
        mock_ret.return_value = [(self.d166, .8), (self.d9, .8), (self.dat, .7)]
        mock_rr.return_value = [(self.d166, .999), (self.d9, .998), (self.dat, .95)]
        body = self._ask('Mua bán nhà ở có thời hạn thì bên mua được cấp Giấy chứng nhận thế nào?')
        call = mock_llm.call_args
        prompt = ' '.join(str(v) for v in [*call.args, *call.kwargs.values()])
        self.assertIn('NOIDUNG_D9', prompt)
        self.assertIn('NOIDUNG_DAT', prompt)
        self.assertNotIn('NOIDUNG_D166', prompt)
        self.assertNotIn('Điều 166', body)
        self.assertAlmostEqual(ChatMessage.objects.get(role='assistant').confidence_score, 0.998, places=3)

    @patch('chatbot.views.ask_gemini_stream', return_value=iter(['Theo [1] ...']))
    @patch('chatbot.views.resolve_cross_reference_chunks')
    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_cross_reference_cannot_pull_back_out_of_scope_chunk(self, mock_ret, mock_rr, mock_xref, mock_llm):
        DocumentChunk.objects.filter(pk=self.d9.pk).update(metadata={'cross_references': [{'article': '166'}]})
        self.d9.refresh_from_db()
        mock_ret.return_value = [(self.d9, .8)]
        mock_rr.return_value = [(self.d9, .99)]
        mock_xref.return_value = [self.d166, self.dat]
        self._ask('Giấy chứng nhận quyền sở hữu nhà ở được cấp thế nào?')
        call = mock_llm.call_args
        prompt = ' '.join(str(v) for v in [*call.args, *call.kwargs.values()])
        self.assertNotIn('NOIDUNG_D166', prompt)
        self.assertIn('NOIDUNG_DAT', prompt)

    def test_benchmark_runner_uses_same_rule(self):
        from core.benchmark_eval import scope_ranked
        self.assertEqual(scope_ranked([(self.nuoi, .91), (self.dat, .34)]), ([], ['52/2010/QH12']))
        kept, laws = scope_ranked([(self.d166, .999), (self.d9, .998), (self.dat, .95), (self.d4, .1)])
        self.assertEqual([c for c, _ in kept], [self.d9, self.dat, self.d4])   # dưới ngưỡng: không xét
        self.assertEqual(laws, ['27/2023/QH15'])
        self.assertEqual(scope_ranked([(self.dat, .1)]), ([(self.dat, .1)], []))


class InspectorLawScopeTests(TestCase):
    """Trang soi RAG giữ nguyên mọi đoạn và điểm, chỉ gắn cờ phạm vi 5 luật như trang chat sẽ xử lý."""

    def setUp(self):
        from django.contrib.auth.models import User
        cache.clear()
        api_login(self.client, User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123'))
        mk = lambda num, title: LegalDocument.objects.create(document_number=num, title=title, document_type='Luật', status='active')
        nuoi, dat = mk('52/2010/QH12', 'Luật Nuôi con nuôi'), mk('31/2024/QH15', 'Luật Đất đai')
        self.nuoi = DocumentChunk.objects.create(legal_document=nuoi, reference='Điều 14', content='điều kiện nhận nuôi con nuôi')
        self.dat = DocumentChunk.objects.create(legal_document=dat, reference='Điều 148', content='cấp Giấy chứng nhận')

    def _q(self):
        payload = {'q': 'điều kiện nhận nuôi con nuôi', 'use_rewrite': False, 'use_llm': False}
        return self.client.post('/api/query/', data=json.dumps(payload), content_type='application/json').json()

    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_flags_without_dropping(self, mock_ret, mock_rr):
        mock_ret.return_value = [(self.nuoi, .8), (self.dat, .5)]
        mock_rr.return_value = [(self.nuoi, .91), (self.dat, .34)]
        body = self._q()
        self.assertEqual([c['id'] for c in body['reranked_chunks']], [self.nuoi.id, self.dat.id])
        self.assertEqual([c['rerank_score'] for c in body['reranked_chunks']], [0.91, 0.34])
        flags = {c['id']: c['out_of_scope_law'] for c in body['reranked_chunks']}
        self.assertEqual(flags, {self.nuoi.id: '52/2010/QH12', self.dat.id: None})
        self.assertEqual(body['initial_chunks'][0]['out_of_scope_law_name'], 'Luật Nuôi con nuôi')
        self.assertEqual(body['law_scope'], {'refused': True, 'laws': ['52/2010/QH12'], 'law_names': ['Luật Nuôi con nuôi'],
                                             'dropped_chunk_ids': [self.nuoi.id]})

    @patch('chatbot.views.rerank')
    @patch('chatbot.views.retrieve_with_scores')
    def test_mixed_context_is_not_refused(self, mock_ret, mock_rr):
        mock_ret.return_value = [(self.nuoi, .8), (self.dat, .7)]
        mock_rr.return_value = [(self.nuoi, .9), (self.dat, .8)]
        scope = self._q()['law_scope']
        self.assertEqual((scope['refused'], scope['dropped_chunk_ids']), (False, [self.nuoi.id]))
