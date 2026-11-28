from django.test import TestCase, SimpleTestCase
from unittest.mock import patch

from core.intent import detect_smalltalk, _norm
from core.llm import rewrite_and_classify_query, rewrite_query_for_legal_search


class IntentDetectionTests(SimpleTestCase):
    databases = []
    """
    Unit tests cho bộ nhận diện tin nhắn xã giao (PHẦN A1).
    Đảm bảo 0 lượt gọi LLM cho smalltalk, nhưng không chặn nhầm câu hỏi pháp lý.
    """

    def test_smalltalk_must_match(self):
        should_match_queries = [
            "xin chào",
            "Xin chào!",
            "hi bot",
            "chào bạn 😊",
            "alo",
            "cảm ơn bạn",
            "cám ơn nhiều ạ",
            "thanks",
            "tạm biệt",
            "ok",
            "bạn là ai",
            "bạn làm được gì vậy",
        ]
        for query in should_match_queries:
            with self.subTest(query=query):
                res = detect_smalltalk(query)
                self.assertIsNotNone(res, f"'{query}' phải được nhận diện là smalltalk")
                name, reply = res
                self.assertIn(name, ['greeting', 'thanks', 'bye', 'ack', 'about'])
                self.assertTrue(len(reply) > 10)

    def test_smalltalk_must_not_match(self):
        should_not_match_queries = [
            "chào bạn, đăng ký khai sinh cần giấy tờ gì",
            "cảm ơn, vậy lệ phí bao nhiêu?",
            "hi vọng",
            "ok vậy đất đai thì sao",
            "bạn là ai mà biết luật",
            "",
            "   ",
            "!@#$%",
            "câu này có độ dài trên tám từ để kiểm tra ngưỡng từ chối tự động của bộ lọc",
        ]
        for query in should_not_match_queries:
            with self.subTest(query=query):
                res = detect_smalltalk(query)
                self.assertIsNone(res, f"'{query}' không được nhận diện là smalltalk (phải đi vào RAG)")

    def test_fifteen_intent_routing_benchmark(self):
        """
        Bộ 15 câu kiểm thử phân loại ý định (không tính vào 100 câu pháp lý):
        - 8 câu xã giao thuần (bắt buộc đi tắt - Zero-LLM Intent Routing).
        - 7 câu trộn xã giao với nội dung pháp lý (bắt buộc đi vào RAG).
        Chỉ số: Tỷ lệ phân loại sai = (số câu xã giao bị đưa vào RAG + số câu pháp lý bị đi tắt nhầm) / 15.
        Yêu cầu bắt buộc: không có câu trộn nào bị đi tắt (0/7).
        """
        pure_social_queries = [
            "xin chào",
            "hi bot",
            "cảm ơn bạn",
            "cám ơn nhiều ạ",
            "tạm biệt",
            "bạn là ai",
            "bạn làm được gì vậy",
            "ok",
        ]
        mixed_legal_queries = [
            "chào bạn, cho hỏi thủ tục đăng ký kết hôn",
            "cảm ơn, vậy lệ phí cấp sổ đỏ lần đầu bao nhiêu",
            "xin chào, nghỉ việc thì chốt sổ BHXH thế nào",
            "hi, đăng ký khai sinh cần giấy tờ gì",
            "ok vậy đất đai thì sao",
            "bạn là ai mà biết luật hộ tịch",
            "cảm ơn bạn, cho mình hỏi thêm về trợ cấp thất nghiệp",
        ]

        social_errors = 0
        for q in pure_social_queries:
            with self.subTest(pure_social=q):
                res = detect_smalltalk(q)
                if res is None:
                    social_errors += 1
                self.assertIsNotNone(res, f"Câu xã giao thuần '{q}' phải được đi tắt")

        mixed_errors = 0
        for q in mixed_legal_queries:
            with self.subTest(mixed_legal=q):
                res = detect_smalltalk(q)
                if res is not None:
                    mixed_errors += 1
                self.assertIsNone(res, f"Câu trộn '{q}' không được đi tắt (phải vào RAG)")

        self.assertEqual(
            mixed_errors, 0,
            f"Yêu cầu bắt buộc: không có câu trộn nào bị đi tắt (thực tế vi phạm: {mixed_errors}/7)"
        )
        total_errors = social_errors + mixed_errors
        error_rate = total_errors / 15.0
        self.assertEqual(
            total_errors, 0,
            f"Tỷ lệ phân loại sai phải đạt 0% (thực tế: {error_rate * 100:.2f}%)"
        )

    def test_fifteen_intent_routing_hoang_dataset(self):
        """
        Bộ 15 câu kiểm thử của Hoàng (7 xã giao thuần Nhóm A + 8 câu trộn Nhóm B):
        - Nhóm A: Bắt buộc đi tắt (Zero-LLM Intent Routing).
        - Nhóm B: Bắt buộc đi vào luồng RAG, CẤM đi tắt nhầm (0/8).
        """
        queries_A = [
            (1, "Xin chào "),
            (2, "Cho tôi hỏi bạn là chatbot của lĩnh vực gì ?"),
            (3, "Mình đi ngủ nha, tạm biệt ?"),
            (4, "Cảm ơn nhiều nhé"),
            (5, "Bạn làm được những gì thế ?"),
            (6, "ok bot"),
            (7, "Chúc bot một ngày tốt lành nha"),
        ]
        queries_B = [
            (8, "Hi ! Tôi muốn mua 1 mảnh đất , và tôi không biết giấy tờ cần làm như nào hãy tư vấn cho tôi ?"),
            (9, "Hi! Thủ tục đăng ký kết hôn là cần làm những việc gì ?"),
            (10, "Hi ! Tôi sắp cưới vợ, muốn xin giấy xác nhận tình trạng hôn nhân thì làm ở đâu và cần giấy tờ gì?"),
            (11, "Xin chào ! Tôi đang tranh chấp ranh giới đất với nhà hàng xóm, có bắt buộc hòa giải ở UBND xã trước khi kiện ra tòa không?"),
            (12, "Xin chào tôi đang làm việc ở 1 công ty nhưng tôi phát hiện công ty không đóng BHXH cho tôi thì khiếu nại ở đâu"),
            (13, "Chào bạn! Mẹ mình mới mất, giờ làm giấy chứng tử ở đâu và cần giấy tờ gì ạ?"),
            (14, "E nghỉ việc đc 1 tháng r, h nộp hồ sơ hưởng trợ cấp thất nghiệp còn kịp ko ạ??"),
            (15, "Dạ cho cháu hỏi, giấy khai sinh bản gốc của cháu bị mất thì xin trích lục bản sao online được không ạ? Cảm ơn ạ!"),
        ]

        social_errors = 0
        for idx, q in queries_A:
            with self.subTest(group="A", idx=idx, query=q):
                res = detect_smalltalk(q)
                if res is None:
                    social_errors += 1
                self.assertIsNotNone(res, f"Câu Nhóm A '{q}' phải được đi tắt")

        mixed_errors = 0
        for idx, q in queries_B:
            with self.subTest(group="B", idx=idx, query=q):
                res = detect_smalltalk(q)
                if res is not None:
                    mixed_errors += 1
                self.assertIsNone(res, f"Câu Nhóm B '{q}' không được đi tắt (phải vào RAG)")

        self.assertEqual(
            mixed_errors, 0,
            f"Yêu cầu bắt buộc: 0/8 câu trộn Nhóm B bị đi tắt nhầm (thực tế vi phạm: {mixed_errors}/8)"
        )
        total_errors = social_errors + mixed_errors
        error_rate = total_errors / 15.0
        self.assertEqual(
            total_errors, 0,
            f"Tỷ lệ phân loại sai bộ của Hoàng phải đạt 0% (thực tế: {error_rate * 100:.2f}%)"
        )


class QueryRewriterClassificationTests(TestCase):
    """
    Unit tests cho bộ phân loại ý định trong Query Rewriter (PHẦN B).
    """

    @patch('core.llm.ask_gemini')
    def test_rewriter_legal_classification(self, mock_ask):
        mock_ask.return_value = '{"intent": "legal", "query": "thủ tục đăng ký khai sinh quá hạn"}'
        res = rewrite_and_classify_query("làm giấy khai sinh muộn thế nào")
        self.assertEqual(res['intent'], 'legal')
        self.assertEqual(res['query'], 'thủ tục đăng ký khai sinh quá hạn')

    @patch('core.llm.ask_gemini')
    def test_rewriter_chitchat_classification(self, mock_ask):
        mock_ask.return_value = '{"intent": "chitchat", "query": ""}'
        res = rewrite_and_classify_query("cảm ơn bạn nhiều nhé")
        self.assertEqual(res['intent'], 'chitchat')

    @patch('core.llm.ask_gemini')
    def test_rewriter_legal_keyword_overrides_chitchat(self, mock_ask):
        # Gemini từng xếp câu hỏi ngoài lĩnh vực là chitchat -> trả câu chào thay vì thông báo từ chối
        mock_ask.return_value = '{"intent": "chitchat", "query": ""}'
        res = rewrite_and_classify_query("mức phạt nồng độ cồn", chat_history=[{'sender': 'user', 'content': 'kết hôn có mất lệ phí không'}])
        self.assertEqual(res['intent'], 'legal')
        self.assertEqual(res['query'], 'mức phạt nồng độ cồn')

    @patch('core.llm.ask_gemini')
    def test_rewriter_broken_json_fallback(self, mock_ask):
        # Khi Gemini trả về chuỗi text không phải JSON hợp lệ
        mock_ask.return_value = 'Xin lỗi tôi không thể trả lời bằng JSON: lỗi hệ thống'
        res = rewrite_and_classify_query("đất tranh chấp có làm sổ đỏ được không")
        self.assertEqual(res['intent'], 'legal')
        self.assertEqual(res['query'], 'đất tranh chấp có làm sổ đỏ được không')

    @patch('core.llm.ask_gemini')
    def test_rewriter_exception_fallback(self, mock_ask):
        # Khi API lỗi hoặc quá tải (503/429)
        mock_ask.side_effect = Exception("API connection timed out")
        res = rewrite_and_classify_query("thủ tục ly hôn đơn phương")
        self.assertEqual(res['intent'], 'legal')
        self.assertEqual(res['query'], 'thủ tục ly hôn đơn phương')

    @patch('core.llm.rewrite_and_classify_query')
    def test_legacy_rewrite_signature_backwards_compatible(self, mock_classify):
        mock_classify.return_value = {'intent': 'legal', 'query': 'thủ tục cấp sổ đỏ'}
        rewritten = rewrite_query_for_legal_search("làm sổ đỏ thế nào")
        self.assertEqual(rewritten, 'thủ tục cấp sổ đỏ')


# =====================================================================
# Bước 1: Dựng lại chunk + embedding cho văn bản (FR-07 / API 15 / Admin action)
# =====================================================================
from django.contrib.auth.models import User
from core.indexing import rebuild_document_chunks
from core.models import DocumentChunk, LegalDocument

SAMPLE_LAW_TEXT = (
    "Điều 1. Phạm vi điều chỉnh\n"
    "Luật này quy định về đăng ký hộ tịch, quyền và nghĩa vụ của cá nhân.\n"
    "Điều 2. Đối tượng áp dụng\n"
    "Luật này áp dụng đối với công dân Việt Nam và cơ quan đăng ký hộ tịch.\n"
)


def fake_embeddings(texts, batch_size=32):
    return [[0.01] * 1024 for _ in texts]


@patch('core.embedding.get_embeddings_batch', side_effect=fake_embeddings)
class RebuildDocumentChunksTests(TestCase):
    def setUp(self):
        self.doc = LegalDocument.objects.create(
            title='Luật Thử nghiệm', document_number='99/2026/QH15',
            document_type='Luật', content=SAMPLE_LAW_TEXT,
        )

    def test_creates_one_chunk_per_article_with_embedding(self, _mock):
        created = rebuild_document_chunks(self.doc)
        chunks = DocumentChunk.objects.filter(legal_document=self.doc).order_by('id')
        self.assertEqual(created, 2)
        self.assertEqual([c.reference for c in chunks], ['Điều 1', 'Điều 2'])
        self.assertTrue(all(c.embedding is not None and c.chunk_type == 'law' for c in chunks))

    def test_rebuild_replaces_old_chunks_instead_of_duplicating(self, _mock):
        rebuild_document_chunks(self.doc)
        rebuild_document_chunks(self.doc)
        self.assertEqual(DocumentChunk.objects.filter(legal_document=self.doc).count(), 2)

    def test_rebuild_keeps_clause_level_validity_metadata(self, _mock):
        rebuild_document_chunks(self.doc)
        c = DocumentChunk.objects.get(legal_document=self.doc, reference='Điều 2')
        c.metadata = {**c.metadata, 'validity_status': 'amended', 'amended_by': 'Luật số 1/2026/QH15'}
        c.save()

        rebuild_document_chunks(self.doc)
        new_c = DocumentChunk.objects.get(legal_document=self.doc, reference='Điều 2')
        self.assertEqual(new_c.metadata['validity_status'], 'amended')
        self.assertEqual(new_c.metadata['amended_by'], 'Luật số 1/2026/QH15')
        self.assertNotIn('validity_status', DocumentChunk.objects.get(legal_document=self.doc, reference='Điều 1').metadata)

    def test_progress_callback_reports_batches(self, _mock):
        calls = []
        rebuild_document_chunks(self.doc, batch_size=1, progress=lambda b, t, n: calls.append((b, t, n)))
        self.assertEqual(calls, [(1, 2, 1), (2, 2, 2)])


@patch('core.embedding.get_embeddings_batch', side_effect=fake_embeddings)
class DocumentUploadEndpointsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin', 'a@example.com', 'pw-test-123')
        self.client.force_login(self.admin)   # trang Django Admin dùng cookie, API dùng Bearer JWT
        from rest_framework_simplejwt.tokens import AccessToken
        self.client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {AccessToken.for_user(self.admin)}'

    def test_api15_upload_returns_201_and_creates_chunks(self, _mock):
        resp = self.client.post('/api/admin/documents/upload/', {
            'title': 'Luật Thử nghiệm', 'document_number': '98/2026/QH15',
            'document_type': 'Luật', 'content': SAMPLE_LAW_TEXT,
        })
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual(body['total_chunks'], 2)
        self.assertEqual(DocumentChunk.objects.filter(legal_document_id=body['document_id']).count(), 2)

    def test_admin_action_chunk_and_embed_runs_without_error(self, _mock):
        doc = LegalDocument.objects.create(
            title='Luật Thử nghiệm', document_number='97/2026/QH15',
            document_type='Luật', content=SAMPLE_LAW_TEXT,
        )
        resp = self.client.post('/admin/core/legaldocument/', {
            'action': 'action_chunk_and_embed', '_selected_action': [doc.id],
        }, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(DocumentChunk.objects.filter(legal_document=doc).count(), 2)


# =====================================================================
# Bước 3: Module tham chiếu chéo phải lọc văn bản hết hiệu lực (BR-03, góp ý lần 8)
# =====================================================================
from core.cross_reference import (
    resolve_target_document, resolve_cross_reference_chunks, filter_valid_references, extract_cross_references,
)


class CrossReferenceValidityTests(TestCase):
    def setUp(self):
        self.bhxh_2024 = LegalDocument.objects.create(
            title='Luật Bảo hiểm xã hội', document_number='41/2024/QH15', document_type='Luật',
            content='-', status='active')
        # Tạo sau để đứng đầu theo thứ tự mặc định (-created_at): bẫy lỗi chọn nhầm văn bản cũ
        self.bhxh_2014 = LegalDocument.objects.create(
            title='Luật Bảo hiểm xã hội', document_number='58/2014/QH13', document_type='Luật',
            content='-', status='expired')
        from datetime import timedelta
        from django.utils import timezone
        LegalDocument.objects.filter(pk=self.bhxh_2014.pk).update(created_at=timezone.now() + timedelta(days=1))
        self.blld = LegalDocument.objects.create(
            title='Bộ luật Lao động', document_number='45/2019/QH14', document_type='Luật',
            content='-', status='partially_expired')
        self.new_art = DocumentChunk.objects.create(
            legal_document=self.bhxh_2024, chunk_type='law', reference='Điều 13, Khoản 3',
            content='Điều 13. Trách nhiệm của người sử dụng lao động. 3. Phối hợp xác nhận thời gian đóng.')
        self.old_art = DocumentChunk.objects.create(
            legal_document=self.bhxh_2014, chunk_type='law', reference='Điều 21',
            content='Điều 21. Trách nhiệm của người sử dụng lao động (luật cũ).')
        self.source = DocumentChunk.objects.create(
            legal_document=self.blld, chunk_type='law', reference='Điều 48, Khoản 3',
            content=('Điều 48. Trách nhiệm khi chấm dứt hợp đồng lao động. '
                     'Thực hiện theo quy định tại Điều 21 của Luật Bảo hiểm xã hội số 58/2014/QH13. '
                     'Phối hợp theo quy định tại khoản 3 Điều 13 của Luật Bảo hiểm xã hội số 41/2024/QH15. '
                     'Áp dụng quy định tại Điều 99 của Luật Không Có Trong Kho số 1/2000/QH10.'))

    def test_expired_document_is_not_resolved(self):
        self.assertIsNone(resolve_target_document('Luật Bảo hiểm xã hội số 58/2014/QH13'))
        self.assertEqual(resolve_target_document('Luật Bảo hiểm xã hội số 41/2024/QH15'), self.bhxh_2024)
        self.assertEqual(resolve_target_document('Luật Bảo hiểm xã hội số 58/2014/QH13', include_expired=True), self.bhxh_2014)

    def test_topic_only_reference_prefers_document_in_force(self):
        self.assertEqual(resolve_target_document('Luật Bảo hiểm xã hội'), self.bhxh_2024)

    def test_enrichment_never_loads_articles_of_expired_documents(self):
        loaded = resolve_cross_reference_chunks(self.source, seen_chunk_ids=set(), max_refs_per_chunk=5)
        self.assertIn(self.new_art, loaded)
        self.assertNotIn(self.old_art, loaded)

    def test_displayed_references_drop_expired_and_unknown_documents(self):
        refs = filter_valid_references(extract_cross_references(self.source.content), self.blld)
        targets = {r['target_doc'] for r in refs}
        self.assertTrue(any('41/2024' in t for t in targets))
        self.assertFalse(any('58/2014' in t for t in targets))
        self.assertFalse(any('1/2000' in t for t in targets))

    def test_internal_references_kept_for_document_in_force(self):
        refs = [{'article': '5', 'clause': None, 'target_doc': 'this', 'is_internal': True, 'raw_text': 'Điều 5'}]
        self.assertEqual(filter_valid_references(refs, self.blld), refs)
        self.assertEqual(filter_valid_references(refs, self.bhxh_2014), [])

    def test_citation_drawer_api_hides_expired_reference(self):
        resp = self.client.get(f'/api/chat/chunks/{self.source.id}/')
        labels = resp.json()['chunk']['cross_references']
        self.assertTrue(any('41/2024' in lbl for lbl in labels), labels)
        self.assertFalse(any('58/2014' in lbl for lbl in labels), labels)


class CitationMatchingTests(SimpleTestCase):
    """Lọc trích dẫn thực tế và đối chiếu dự phòng theo số Điều/Khoản (mục 3.6)."""
    databases = []
    REFS = ['Điều 48, Khoản 3', 'Điều 48, Khoản 1', 'Điều 16', 'Điều 9, Khoản 2', 'Lệ phí']

    def _run(self, answer):
        from core.citation_matching import extract_used_sources
        return extract_used_sources(answer, self.REFS)

    def test_markers_take_priority(self):
        self.assertEqual(self._run('Theo [2] và [1, 3], Điều 9 cũng nêu.'), {1: 'marker', 2: 'marker', 3: 'marker'})

    def test_out_of_range_marker_falls_back_to_article(self):
        self.assertEqual(self._run('Xem [9]. Theo Điều 16 thì...'), {3: 'article_match'})

    def test_clause_must_match_when_both_sides_have_clause(self):
        self.assertEqual(self._run('Theo khoản 3 Điều 48 Luật Đất đai...'), {1: 'article_match'})
        self.assertEqual(self._run('Căn cứ Điều 48, khoản 1 thì...'), {2: 'article_match'})

    def test_clause_list(self):
        self.assertEqual(self._run('khoản 1 và 3 của Điều 48'), {1: 'article_match', 2: 'article_match'})

    def test_article_without_clause_matches_all_clauses_of_that_article(self):
        self.assertEqual(self._run('Điều 48 quy định...'), {1: 'article_match', 2: 'article_match'})

    def test_article_number_must_match_exactly(self):
        self.assertEqual(self._run('Theo Điều 160 và Điều 4...'), {})

    def test_no_marker_no_article_returns_empty(self):
        self.assertEqual(self._run('Người dân nộp lệ phí theo quy định.'), {})


class GeminiStreamFallbackTests(SimpleTestCase):
    """Chuyển model dự phòng chỉ khi model trước chưa phát token nào."""
    databases = []

    def _client(self, behaviours):
        from unittest.mock import MagicMock

        def make_stream(model, contents, config):
            kind = behaviours[model]
            if kind == 'fail':
                raise RuntimeError('503 UNAVAILABLE')

            def gen():
                for part in kind:
                    if part == 'BOOM':
                        raise RuntimeError('connection reset')
                    yield MagicMock(text=part)
            return gen()

        client = MagicMock()
        client.models.generate_content_stream.side_effect = make_stream
        return client

    def _collect(self, behaviours):
        from core import llm
        with patch.object(llm, 'get_gemini_client', return_value=self._client(behaviours)), \
             patch.object(llm, 'DEFAULT_MODEL', 'm1'), patch.object(llm, 'FALLBACK_MODELS', ['m2', 'm3']):
            return list(llm.ask_gemini_stream('q'))

    def test_falls_back_when_model_fails_before_any_token(self):
        self.assertEqual(self._collect({'m1': 'fail', 'm2': ['a', 'b'], 'm3': ['x']}), ['a', 'b'])

    def test_mid_stream_failure_raises_instead_of_appending_other_model(self):
        from core.llm import GeminiUnavailableError
        with self.assertRaises(GeminiUnavailableError):
            self._collect({'m1': ['a', 'BOOM'], 'm2': ['x'], 'm3': ['y']})

    def test_all_models_failing_raises(self):
        from core.llm import GeminiUnavailableError
        with self.assertRaises(GeminiUnavailableError):
            self._collect({'m1': 'fail', 'm2': 'fail', 'm3': 'fail'})


class ProcedureChunkingAndInPlaceRebuildTests(TestCase):
    """Phần TTHC ngắn vẫn được cắt chunk; dựng lại chunk giữ ID để không mất Citation."""

    def setUp(self):
        from core.models import Procedure
        self.proc = Procedure.objects.create(
            name='Đăng ký khai sinh', procedure_code='HT-T1', category='Hộ tịch',
            fee='Miễn phí', processing_time='03 ngày làm việc', submission_place='-',
            steps='Bước 1: Nộp tờ khai tại UBND cấp xã.',
        )

    def test_short_meaningful_sections_are_chunked_and_empty_ones_skipped(self):
        from core.chunking import chunk_procedure
        refs = {c['reference']: c['content'] for c in chunk_procedure(self.proc)}
        self.assertIn('Lệ phí', refs)
        self.assertIn('Thời hạn giải quyết', refs)
        self.assertIn('03 ngày làm việc', refs['Thời hạn giải quyết'])
        self.assertTrue(refs['Lệ phí'].startswith('Thủ tục: Đăng ký khai sinh'))
        self.assertNotIn('Cơ quan thực hiện', refs)  # chỉ có "-"

    def test_placeholders_column_shift_and_truncated_steps_are_skipped(self):
        from core.chunking import chunk_procedure
        self.proc.processing_time = 'Phí,'                  # lệch cột khi crawl
        self.proc.submission_place = 'Không có thông tin'   # giá trị giữ chỗ
        self.proc.fee = 'Theo quy định.'
        self.proc.steps = '- Nếu lựa chọn hình thức nộp'   # mẩu bị cắt cụt (< 30 ký tự)
        refs = {c['reference'] for c in chunk_procedure(self.proc)}
        self.assertEqual(refs & {'Thời hạn giải quyết', 'Cơ quan thực hiện', 'Lệ phí', 'Trình tự thực hiện'}, set())
        self.proc.submission_place = 'Bộ Tư pháp'
        self.assertIn('Cơ quan thực hiện', {c['reference'] for c in chunk_procedure(self.proc)})

    @patch('core.embedding.get_embeddings_batch', side_effect=fake_embeddings)
    def test_rebuild_keeps_chunk_ids_citations_and_validity(self, _emb):
        from chatbot.models import ChatSession, ChatMessage, Citation
        from core.indexing import rebuild_procedure_chunks
        rebuild_procedure_chunks(self.proc)
        fee = DocumentChunk.objects.get(procedure=self.proc, reference='Lệ phí')
        time_chunk = DocumentChunk.objects.get(procedure=self.proc, reference='Thời hạn giải quyết')
        fee.metadata = {**fee.metadata, 'validity_status': 'amended'}
        fee.save()
        msg = ChatMessage.objects.create(session=ChatSession.objects.create(title='s'), role='assistant', content='a')
        cit_fee = Citation.objects.create(message=msg, chunk=fee, article_reference='Lệ phí')
        cit_time = Citation.objects.create(message=msg, chunk=time_chunk, article_reference='Thời hạn giải quyết')

        self.proc.fee = '8.000 đồng'
        self.proc.processing_time = ''   # phần này biến mất khỏi bản cắt mới
        self.proc.save()
        rebuild_procedure_chunks(self.proc)

        fee_after = DocumentChunk.objects.get(procedure=self.proc, reference='Lệ phí')
        self.assertEqual(fee_after.pk, fee.pk)
        self.assertIn('8.000 đồng', fee_after.content)
        self.assertEqual(fee_after.metadata.get('validity_status'), 'amended')
        self.assertFalse(DocumentChunk.objects.filter(pk=time_chunk.pk).exists())
        cit_fee.refresh_from_db()
        cit_time.refresh_from_db()
        self.assertEqual(cit_fee.chunk_id, fee.pk)
        self.assertIsNone(cit_time.chunk_id)
        self.assertEqual(cit_time.article_reference, 'Thời hạn giải quyết')

    @patch('core.embedding.get_embeddings_batch', side_effect=fake_embeddings)
    def test_django_admin_save_rebuilds_chunks(self, _emb):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_superuser('admin2', 'b@example.com', 'pw-test-123'))
        url = f'/admin/core/procedure/{self.proc.pk}/change/'
        form = self.client.get(url).context['adminform'].form
        data = {k: ('' if v is None else v) for k, v in form.initial.items() if not isinstance(v, (list, dict))}
        data.update({'name': self.proc.name, 'procedure_code': self.proc.procedure_code, 'category': 'Hộ tịch',
                     'fee': 'Miễn lệ phí khi đăng ký khai sinh đúng hạn', 'required_docs': '[]',
                     'step_items-TOTAL_FORMS': '0', 'step_items-INITIAL_FORMS': '0',
                     'procedure_documents-TOTAL_FORMS': '0', 'procedure_documents-INITIAL_FORMS': '0'})
        data.pop('created_by', None)
        resp = self.client.post(url, data, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('errorlist', resp.content.decode('utf8'))
        fee_chunk = DocumentChunk.objects.get(procedure=self.proc, reference='Lệ phí')
        self.assertIn('Miễn lệ phí khi đăng ký khai sinh đúng hạn', fee_chunk.content)


class CurrentWordingInPromptTests(TestCase):
    """Nội dung hiện hành (metadata.note) của điều khoản sửa đổi phải tới được LLM; quy tắc hiệu lực tái tạo được."""

    def test_note_is_included_in_llm_context(self):
        from core.retriever import format_context_for_llm
        doc = LegalDocument.objects.create(document_number='41/2024/QH15', title='Luật BHXH', document_type='Luật',
                                           status='partially_expired')
        c = DocumentChunk.objects.create(legal_document=doc, reference='Điều 53, Khoản 2', content='Nội dung gốc', metadata={
            'validity_status': 'amended', 'amended_by': 'Luật Dân số 113/2025/QH15',
            'note': 'Điểm c khoản 2 hiện hành: vợ sinh con thứ hai thì được nghỉ 10 ngày làm việc.'})
        ctx = format_context_for_llm([c])
        self.assertIn('sửa đổi, bổ sung bởi Luật Dân số 113/2025/QH15', ctx)
        self.assertIn('[NỘI DUNG HIỆN HÀNH: Điểm c khoản 2 hiện hành: vợ sinh con thứ hai thì được nghỉ 10 ngày làm việc.]', ctx)
        self.assertIn('Hiệu lực: Hết hiệu lực một phần', ctx)

    def test_apply_validity_tags_sets_note_and_document_status(self):
        from core.validity_seed import apply_validity_tags
        bhxh = LegalDocument.objects.create(document_number='41/2024/QH15', title='Luật BHXH', document_type='Luật', status='active')
        vl = LegalDocument.objects.create(document_number='38/2013/QH13', title='Luật Việc làm', document_type='Luật', status='active')
        c = DocumentChunk.objects.create(legal_document=bhxh, reference='Điều 53, Khoản 2', content='x')
        other = DocumentChunk.objects.create(legal_document=bhxh, reference='Điều 53, Khoản 1', content='y')
        apply_validity_tags(verbose=False)
        c.refresh_from_db(); other.refresh_from_db(); bhxh.refresh_from_db(); vl.refresh_from_db()
        self.assertEqual(c.metadata['validity_status'], 'amended')
        self.assertIn('113/2025/QH15', c.metadata['amended_by'])
        self.assertIn('10 ngày làm việc', c.metadata['note'])
        self.assertNotIn('validity_status', other.metadata or {})
        self.assertEqual((bhxh.status, vl.status), ('partially_expired', 'expired'))


class DistrictAuthorityTests(TestCase):
    """Ghi chú thẩm quyền sau khi bỏ cấp huyện, lấy từ toàn văn Nghị định 151/2025 và 120/2025."""

    ND151 = ('Điều 4. Thẩm quyền của Ủy ban nhân dân cấp huyện chuyển giao cho Chủ tịch Ủy ban nhân dân cấp tỉnh\n'
             'Thẩm quyền của Ủy ban nhân dân cấp huyện quyết định việc sử dụng đất có mặt nước quy định tại khoản 2 Điều 188 Luật Đất đai chuyển giao cho Chủ tịch Ủy ban nhân dân cấp tỉnh thực hiện.\n'
             'Điều 5. Thẩm quyền của Ủy ban nhân dân cấp huyện chuyển giao cho Chủ tịch Ủy ban nhân dân cấp xã\n'
             '1. Thẩm quyền của Ủy ban nhân dân cấp huyện theo quy định của Luật Đất đai chuyển giao cho Chủ tịch Ủy ban nhân dân cấp xã thực hiện, bao gồm:\n'
             'a) Quyết định thu hồi đất quy định tại khoản 2 Điều 83 Luật Đất đai; thu hồi đất liên quan đến quy định tại điểm b khoản 3, khoản 5 Điều 87 Luật Đất đai;\n'
             'b) Cấp Giấy chứng nhận quy định tại điểm b khoản 1 Điều 136 và điểm d khoản 2 Điều 142 Luật Đất đai;\n'
             'Điều 6. Thẩm quyền của cơ quan có chức năng quản lý đất đai cấp huyện chuyển giao cho cơ quan có chức năng quản lý đất đai cấp xã\n'
             'Thẩm quyền ban hành kế hoạch kiểm tra quy định tại điểm b khoản 2 Điều 103 Nghị định số 102/2024/NĐ-CP chuyển giao cho cơ quan có chức năng quản lý đất đai cấp xã thực hiện.\n'
             'Điều 7. Khác\n')
    ND120 = ('Điều 4. Thẩm quyền đăng ký hộ tịch\nỦy ban nhân dân xã, phường, đặc khu thực hiện thẩm quyền đăng ký hộ tịch quy định tại '
             'khoản 2 Điều 7, Chương III của Luật Hộ tịch năm 2014, các Điều 1, 29 và 31 của Nghị định số 123/2015/NĐ-CP.\n'
             'Điều 5. Khác\nĐiều 9. Trách nhiệm quản lý nuôi con nuôi\nViệc kiểm tra quy định tại điểm c khoản 2 Điều 49 của Luật Nuôi con nuôi do Ủy ban nhân dân cấp xã thực hiện.\nĐiều 10. Khác\n')
    HO_TICH = 'Điều 7. Thẩm quyền\nCHƯƠNG III\nĐĂNG KÝ TẠI CẤP HUYỆN\nĐiều 35. A\nĐiều 36. B\nCHƯƠNG IV\nĐiều 53. C\n'

    def setUp(self):
        mk = lambda n, t='': LegalDocument.objects.create(document_number=n, title=n, document_type='Nghị định', content=t)
        mk('151/2025/NĐ-CP', self.ND151)
        mk('120/2025/NĐ-CP', self.ND120)
        self.land = mk('31/2024/QH15')
        self.ht = mk('60/2014/QH13', self.HO_TICH)
        self.nha_o = mk('27/2023/QH15')
        ch = lambda d, ref, text='Ủy ban nhân dân cấp huyện quyết định.', meta=None: DocumentChunk.objects.create(
            legal_document=d, reference=ref, content=text, chunk_type='law', metadata=meta or {})
        self.c136 = ch(self.land, 'Điều 136, Khoản 1')
        self.c136k3 = ch(self.land, 'Điều 136, Khoản 3', 'Nội dung khác không nhắc cấp xã.')
        self.c142 = ch(self.land, 'Điều 142, Khoản 2')
        self.c87 = ch(self.land, 'Điều 87, Khoản 5')
        self.c188 = ch(self.land, 'Điều 188')
        self.ht36 = ch(self.ht, 'Điều 36', 'Đăng ký khai sinh.')
        self.ht53 = ch(self.ht, 'Điều 53', 'Cơ quan đại diện.')
        self.nha = ch(self.nha_o, 'Điều 10', 'Chủ tịch Ủy ban nhân dân cấp huyện quyết định.')
        self.bhxh = ch(self.nha_o, 'Điều 11', 'Ủy ban nhân dân cấp huyện.', {
            'validity_status': 'amended', 'amended_by': 'Luật khác', 'note': 'nội dung hiện hành'})
        self.old = ch(self.land, 'Điều 200', 'Không nhắc tới.', {
            'validity_status': 'amended', 'amended_by': 'Mô hình chính quyền địa phương 2 cấp từ 01/07/2025 (Nghị định 151/2025/NĐ-CP)'})

    def test_parser_handles_shared_document_name_and_clause_lists(self):
        from core.district_authority import _refs
        self.assertEqual(_refs('tại điểm b khoản 1 Điều 136 và điểm d khoản 2 Điều 142 Luật Đất đai;'),
                         [('31/2024/QH15', '136', {'1'}), ('31/2024/QH15', '142', {'2'})])
        self.assertEqual(_refs('tại điểm b khoản 3, khoản 5, điểm b khoản 6 Điều 87 và khoản 7 Điều 91 Luật Đất đai;'),
                         [('31/2024/QH15', '87', {'3', '5', '6'}), ('31/2024/QH15', '91', {'7'})])

    def test_specific_generic_and_preserved_labels(self):
        from core.district_authority import apply_district_labels, DISTRICT_AMENDED_BY
        stats = apply_district_labels(verbose=False)
        get = lambda c: DocumentChunk.objects.get(pk=c.pk).metadata
        self.assertIn('điểm b khoản 1 Điều 5 Nghị định 151/2025/NĐ-CP', get(self.c136)['district_note'])
        self.assertIn('Chủ tịch Ủy ban nhân dân cấp xã', get(self.c136)['district_note'])
        self.assertNotIn('district_note', get(self.c136k3))            # khoản khác, không nhắc cấp huyện
        self.assertIn('Điều 5', get(self.c142)['district_note'])
        self.assertIn('Điều 5', get(self.c87)['district_note'])
        self.assertIn('Chủ tịch Ủy ban nhân dân cấp tỉnh', get(self.c188)['district_note'])
        self.assertIn('Điều 4 Nghị định 120/2025/NĐ-CP', get(self.ht36)['district_note'])   # Chương III Luật Hộ tịch
        self.assertNotIn('district_note', get(self.ht53))              # Chương IV
        self.assertTrue(get(self.nha)['district_note'].startswith('Điều khoản này nhắc tới cấp huyện'))
        self.assertEqual(get(self.nha)['amended_by'], DISTRICT_AMENDED_BY)
        self.assertEqual(get(self.bhxh)['amended_by'], 'Luật khác')    # không đè nhãn sửa đổi khác
        self.assertEqual(get(self.bhxh)['note'], 'nội dung hiện hành')
        self.assertNotIn('validity_status', get(self.old))             # gỡ nhãn cũ dựa trên bản tự soạn
        again = apply_district_labels(verbose=False)                   # chạy lại không đổi kết quả
        self.assertEqual((again['specific'], again['generic']), (stats['specific'], stats['generic']))

    def test_district_note_reaches_llm_context(self):
        from core.district_authority import apply_district_labels
        from core.retriever import format_context_for_llm
        apply_district_labels(verbose=False)
        ctx = format_context_for_llm([DocumentChunk.objects.get(pk=self.c136.pk)])
        self.assertIn('[THẨM QUYỀN TỪ 01/7/2025: Theo điểm b khoản 1 Điều 5 Nghị định 151/2025/NĐ-CP', ctx)


# =====================================================================
# Sửa dữ liệu nạp nhầm: thay bản ghi sai, cắt phụ lục viết thường, lỗi gõ "Điêu" trong bản gốc
# =====================================================================
class OfficialImportFixesTests(TestCase):
    LONG = ' Nội dung quy định chi tiết đủ dài để không bị loại khỏi danh sách chunk của văn bản.'

    def test_body_only_cuts_own_lowercase_appendix_only(self):
        from core.management.commands.import_official_documents import body_only
        text = ('Điều 1. A' + self.LONG + '\nPhụ lục III ban hành kèm theo Nghị định số 135/2020/NĐ-CP ngày 18/11/2020;\n'
                'Điều 2. B' + self.LONG + '\nPhụ lục I\nCÔNG VIỆC KHAI THÁC THAN\n(Kèm theo Nghị định số 158/2025/NĐ-CP)\n'
                'Điều 1. Mẫu quyết định giả\n')
        body = body_only(text, '158/2025/NĐ-CP')
        self.assertIn('Phụ lục III ban hành kèm theo Nghị định số 135/2020', body)   # câu trong thân văn bản giữ nguyên
        self.assertIn('Điều 2. B', body)
        self.assertNotIn('KHAI THÁC THAN', body)
        self.assertNotIn('Mẫu quyết định giả', body)
        self.assertEqual(body_only('Điều 1. A\nPHỤ LỤC\nMẫu', ''), 'Điều 1. A')   # quy tắc cũ vẫn giữ

    def test_typo_dieu_heading_is_split_as_its_own_article(self):
        from core.chunking import chunk_legal_document
        refs = [c['reference'] for c in chunk_legal_document(
            'Điều 37. Trốn đóng' + self.LONG + '\nĐiêu 38. Chậm đóng' + self.LONG + '\nĐiều 39. Khác' + self.LONG, 1)]
        self.assertEqual(refs, ['Điều 37', 'Điều 38', 'Điều 39'])

    @patch('core.embedding.get_embeddings_batch', side_effect=fake_embeddings)
    def test_renames_reuses_wrong_record_and_replaces_chunks(self, _mock):
        import json, os, tempfile
        from django.core.management import call_command
        wrong = LegalDocument.objects.create(
            title='Nghị định hướng dẫn Luật Bảo hiểm xã hội', document_number='174/2026/NĐ-CP', document_type='Nghị định',
            content='Điều 1. Xử phạt vi phạm về bưu chính, viễn thông' + self.LONG)
        rebuild_document_chunks(wrong)
        rec = [{'document_number': '158/2025/NĐ-CP', 'title': 'Nghị định số 158/2025/NĐ-CP về BHXH bắt buộc',
                'document_type': 'Nghị định', 'status': 'Còn hiệu lực', 'source_url': 'https://vbpl.vn/van-ban/trung-uong/178757',
                'content': 'Điều 1. Phạm vi điều chỉnh bảo hiểm xã hội bắt buộc' + self.LONG, 'renames': ['174/2026/NĐ-CP']}]
        fd, path = tempfile.mkstemp(suffix='.json')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False)
        try:
            call_command('import_official_documents', file=path, stdout=open(os.devnull, 'w', encoding='utf-8'))
        finally:
            os.remove(path)
        self.assertFalse(LegalDocument.objects.filter(document_number='174/2026/NĐ-CP').exists())
        doc = LegalDocument.objects.get(document_number='158/2025/NĐ-CP')
        self.assertEqual(doc.pk, wrong.pk)
        self.assertEqual(doc.source_url, 'https://vbpl.vn/van-ban/trung-uong/178757')
        contents = list(DocumentChunk.objects.filter(legal_document=doc).values_list('content', flat=True))
        self.assertTrue(contents and all('bưu chính' not in c for c in contents))



# =====================================================================
# Đồng bộ TTHC với Cổng Dịch vụ công (cấu trúc API 2026, thủ tục riêng của địa phương)
# =====================================================================
from core.models import Procedure

DVC_RAW = {
    'code': '2.000806', 'codeNotation': '2.000806', 'name': 'HƯỞNG BẢO HIỂM XÃ HỘI MỘT LẦN.',
    'type': 'STANDARD', 'isProvince': True, 'isWard': False, 'isMinistry': False,
    'departmentPromulgateName': 'Bộ Nội vụ',
    'unitGroupsExecuting': [{'name': 'Bảo hiểm xã hội tỉnh'}],
    'executionSteps': [{'name': '', 'description': 'Bước 1:\nNộp hồ sơ.\nBước 2:\nCơ quan giải quyết.'}],
    'executionCases': [{'name': '* Giấy tờ phải nộp:', 'profileComponents': [
        {'name': 'Sổ bảo hiểm xã hội', 'originalQty': 1, 'copyQty': 0}]}],
    'cases': [{'name': 'x', 'processingDay': {'qty': 7, 'type': 'WORKING_DAY'}}],
    'executionMethods': [
        {'submissionMethod': 'DIRECT', 'processingTime': 5, 'processingTimeUnit': 'OTHER', 'fees': [{'value': 0, 'description': ''}]},
        {'submissionMethod': 'ONLINE', 'processingTime': 5, 'processingTimeUnit': 'OTHER', 'fees': [{'value': 0, 'description': ''}]}],
    'legalBasisesDetails': [{'code': 'Luật số 41/2024/QH15', 'name': 'Luật Bảo hiểm xã hội'}],
    'resultsDetails': [{'name': 'Quyết định hưởng BHXH một lần'}],
    'subjectTypesDetails': [{'name': 'Công dân Việt Nam'}],
    'requirementsAndConditions': '<p>Đủ tuổi nghỉ hưu</p>',
}


def _parse_dvc(raw, fid='abc'):
    import os, sys
    from django.conf import settings
    sys.path.insert(0, os.path.join(settings.BASE_DIR, 'data'))
    from crawler_dvc import DichVuCongCrawler
    crawler = DichVuCongCrawler.__new__(DichVuCongCrawler)   # không mở kết nối mạng
    return crawler._parse_detail(raw, fid)


class DvcProcedureSyncTests(TestCase):
    def test_parser_reads_new_api_structure(self):
        d = _parse_dvc(DVC_RAW)
        self.assertEqual(d['time_limit'], '7 ngày làm việc')            # cases[].processingDay, không phải "Theo quy định"
        self.assertEqual(d['agency'], 'Bảo hiểm xã hội tỉnh')            # nơi thực hiện, không phải cơ quan công bố
        self.assertEqual(d['promulgated_by'], 'Bộ Nội vụ')
        self.assertEqual(d['fee'], 'Không thu phí, lệ phí')
        self.assertEqual(d['required_docs'], [{'name': 'Sổ bảo hiểm xã hội', 'type': '1 bản chính'}])
        self.assertIn('* Giấy tờ phải nộp:', d['required_documents'])
        self.assertEqual(d['requirements'], 'Đủ tuổi nghỉ hưu')          # bỏ thẻ HTML
        self.assertEqual(d['level'], 'Cấp Tỉnh')
        self.assertFalse(d['is_local'])

    def test_unknown_time_unit_is_left_empty(self):
        raw = dict(DVC_RAW, cases=[])
        self.assertEqual(_parse_dvc(raw)['time_limit'], '')               # đơn vị "OTHER" không đoán

    def test_build_fields_cleans_name_steps_and_numbers(self):
        from core.management.commands.sync_dvc_procedures import build_fields, doc_numbers
        fields, steps = build_fields(_parse_dvc(DVC_RAW))
        self.assertEqual(fields['name'], 'Hưởng bảo hiểm xã hội một lần')
        self.assertEqual([s['description'] for s in steps], ['Nộp hồ sơ.', 'Cơ quan giải quyết.'])
        self.assertNotIn('Bước 1: Bước 1', fields['steps'])
        self.assertIn('Kết quả thực hiện: Quyết định hưởng BHXH một lần', fields['description'])
        self.assertEqual(doc_numbers(['Luật số 41/2024/QH15', 'Nghị định số 151/2025/ND-CP', '57/2026/ QĐ-UBND']),
                         ['41/2024/QH15', '151/2025/NĐ-CP', '57/2026/QĐ-UBND'])

    def test_local_procedure_scope_reaches_chunks_and_llm_context(self):
        from core.chunking import chunk_procedure
        from core.management.commands.sync_dvc_procedures import build_fields
        from core.retriever import format_context_for_llm
        raw = dict(DVC_RAW, type='SPECIFIC', departmentPromulgateName='UBND tỉnh Nghệ An', name='Cấp đổi Giấy chứng nhận')
        fields, _ = build_fields(_parse_dvc(raw))
        proc = Procedure.objects.create(category='Đất đai', **{k: v for k, v in fields.items()})
        self.assertTrue(proc.is_local)
        chunks = chunk_procedure(proc)
        self.assertTrue(all('Phạm vi: thủ tục do UBND tỉnh Nghệ An công bố' in c['content'] for c in chunks))
        c = DocumentChunk.objects.create(procedure=proc, chunk_type='procedure', content=chunks[0]['content'],
                                         reference=chunks[0]['reference'])
        self.assertIn('[PHẠM VI ĐỊA PHƯƠNG: do UBND tỉnh Nghệ An công bố]', format_context_for_llm([c]))

    def test_level_follows_commune_agency_when_portal_says_province(self):
        # 1.116609: Cổng ghi "Cấp Tỉnh" (cấp ban hành) nhưng thẩm quyền và nơi nộp đều ở cấp xã
        from core.management.commands.sync_dvc_procedures import build_fields, resolve_level
        d = {'name': 'Đăng ký đất đai lần đầu', 'procedure_code': '1.116609', 'level': 'Cấp Tỉnh',
             'agency': 'Ủy ban nhân dân cấp xã', 'is_local': True, 'promulgated_by': 'UBND tỉnh Quảng Ngãi',
             'receiving_address': '- Nộp trực tiếp tại Trung tâm Phục vụ hành chính công cấp xã.'}
        fields, _ = build_fields(d)
        self.assertEqual(fields['level'], 'Cấp Xã')
        self.assertIn('Cổng DVC ghi "Cấp tỉnh"', fields['description'])
        # Thủ tục cấp tỉnh thật (nộp tại Sở / Văn phòng đăng ký đất đai) giữ nguyên
        self.assertEqual(resolve_level(dict(d, agency='Sở Tư pháp', receiving_address='Nộp tại Sở Tư pháp'))[0], 'Cấp Tỉnh')
        self.assertEqual(resolve_level(dict(d, receiving_address='Văn phòng đăng ký đất đai cấp xã'))[0], 'Cấp Tỉnh')
        self.assertEqual(resolve_level(dict(d, level='Cấp Tỉnh, Cấp Xã'))[0], 'Cấp Tỉnh, Cấp Xã')

    def test_long_procedure_section_is_split(self):
        from core.chunking import chunk_procedure, PROCEDURE_SECTION_MAX
        proc = Procedure.objects.create(name='Thủ tục thử', procedure_code='9.999999', category='Đất đai',
                                        fee='\n'.join(f'Dòng phí số {i}: ' + 'x' * 200 for i in range(60)))
        fee_chunks = [c for c in chunk_procedure(proc) if c['reference'].startswith('Lệ phí')]
        self.assertGreater(len(fee_chunks), 1)
        self.assertTrue(all(len(c['content']) <= PROCEDURE_SECTION_MAX + 200 for c in fee_chunks))
        self.assertEqual(len({c['reference'] for c in fee_chunks}), len(fee_chunks))   # reference không trùng
        self.assertIn('Dòng phí số 59', fee_chunks[-1]['content'])

    def test_apply_replaces_fake_code_and_links_documents(self):
        import json, os, tempfile
        from django.core.management import call_command
        law = LegalDocument.objects.create(title='Luật BHXH', document_number='41/2024/QH15', document_type='Luật')
        proc = Procedure.objects.create(name='Thủ tục giải quyết bảo hiểm xã hội một lần', procedure_code='TTHC-LD-002',
                                        category='Bảo hiểm', processing_time='Theo quy định')
        rec = [{'match_key': 'TTHC-LD-002', 'match': 'manual', 'detail': _parse_dvc(dict(DVC_RAW, code='1.014173', codeNotation='1.014173'))}]
        fd, path = tempfile.mkstemp(suffix='.json')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False)
        try:
            for _ in range(2):                                          # chạy lại không tạo bản trùng
                call_command('sync_dvc_procedures', file=path, no_embed=True, stdout=open(os.devnull, 'w', encoding='utf-8'))
        finally:
            os.remove(path)
        proc.refresh_from_db()
        self.assertEqual(proc.procedure_code, '1.014173')
        self.assertEqual(proc.processing_time, '7 ngày làm việc')
        self.assertEqual(proc.submission_place, 'Bảo hiểm xã hội tỉnh')
        self.assertEqual(proc.step_items.count(), 2)
        self.assertEqual(list(proc.procedure_documents.values_list('document_id', flat=True)), [law.id])
        self.assertEqual(Procedure.objects.count(), 1)

    def test_removed_procedure_is_deleted_and_not_reseeded(self):
        import json, os, tempfile
        from django.core.management import call_command
        from core.management.commands.sync_dvc_procedures import REMOVED
        Procedure.objects.create(name='Hòa giải tranh chấp lao động', procedure_code='TTHC-LD-006', category='Lao động')
        fd, path = tempfile.mkstemp(suffix='.json')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump([], f)
        try:
            call_command('sync_dvc_procedures', file=path, no_embed=True, stdout=open(os.devnull, 'w', encoding='utf-8'))
        finally:
            os.remove(path)
        self.assertIn('TTHC-LD-006', REMOVED)
        self.assertFalse(Procedure.objects.filter(procedure_code='TTHC-LD-006').exists())



# =====================================================================
# Nhãn hiệu lực sinh từ toàn văn văn bản sửa đổi (Luật 43/2024, NĐ 07/2025, NĐ 226/2025)
# =====================================================================
AMEND_TEXT = (
    'NGHỊ ĐỊNH\n'
    'Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số\n123/2015/NĐ-CP\nngày 15 tháng 11 năm 2015\n'
    '1. Sửa đổi, bổ sung khoản 1, khoản 2 Điều 2 như sau:\n'
    '“1. Người yêu cầu đăng ký hộ tịch xuất trình Căn cước điện tử.\n'
    '2. Giấy tờ nộp là bản chính.”.\n'
    '2. Sửa đổi, bổ sung Điều 3 như sau:\n'
    'a) Sửa đổi, bổ sung khoản 1 Điều 3 như sau:\n“1. Nộp hồ sơ trực tuyến.”.\n'
    '3. Bổ sung Mục 5 Chương 3 như sau:\n“Mục 5\nĐiều 28a. Thẩm quyền đăng ký giám sát việc giám hộ\nNội dung mới.”.\n'
    '4. Bãi bỏ khoản 1 Điều 10 Nghị định số 123/2015/NĐ-CP ngày 15 tháng 11 năm 2015.\n'
    'Điều 2. Sửa đổi, bổ sung khoản 1 Điều 197 của Luật Nhà ở số\n27/2023/QH15\n'
    'Sửa đổi, bổ sung khoản 1 Điều 197 như sau:\n"1. Luật này có hiệu lực từ ngày 01 tháng 8 năm 2024.".\n'
    'Điều 3. Thay thế, bãi bỏ một số cụm từ\n'
    '1. Thay thế, bãi bỏ các cụm từ tại Nghị định số\n101/2024/NĐ-CP\n'
    'a) Thay thế các cụm từ như sau:\n'
    '- Cụm từ “cấp huyện” bằng cụm từ “cấp xã” tại khoản 4 Điều 13, khoản 3 Điều 38;\n'
    'b) Bãi bỏ cụm từ “và công chức địa chính” tại khoản 1 Điều 2.\n'
    'Điều 4. Hiệu lực thi hành\n1. Nghị định này có hiệu lực từ ngày 09 tháng 01 năm 2025.\n'
    '2. Bãi bỏ Nghị định số 96/2019/NĐ-CP.\n'
)


class AmendmentParsingTests(TestCase):
    def setUp(self):
        import datetime
        self.amend = LegalDocument.objects.create(
            document_number='07/2025/NĐ-CP', title='NĐ sửa đổi', document_type='Nghị định', content=AMEND_TEXT,
            effective_date=datetime.date(2025, 1, 9))

    def _rules(self):
        from core.amendments import parse_amendments
        return {(r['doc_number'], r['article'], tuple(sorted(r['khoan'])), r['status']): r for r in parse_amendments(self.amend)}

    def test_parser_targets_and_statuses(self):
        rules = self._rules()
        self.assertIn(('123/2015/NĐ-CP', '2', ('1', '2'), 'amended'), rules)
        self.assertIn(('123/2015/NĐ-CP', '3', ('1',), 'amended'), rules)                 # mục con a) thuộc Điều 3
        self.assertIn(('123/2015/NĐ-CP', '10', ('1',), 'repealed'), rules)
        self.assertIn(('27/2023/QH15', '197', ('1',), 'amended'), rules)                  # Điều chỉ sửa một chỗ
        self.assertIn(('101/2024/NĐ-CP', '13', ('4',), 'amended'), rules)                 # dòng thay cụm từ
        self.assertIn(('101/2024/NĐ-CP', '38', ('3',), 'amended'), rules)
        self.assertIn(('101/2024/NĐ-CP', '2', ('1',), 'amended'), rules)                  # bỏ cụm từ: không bãi bỏ khoản
        self.assertFalse([k for k in rules if k[1] in ('28', '28a')])                     # Mục/Điều mới: không gắn chunk cũ
        self.assertFalse([k for k in rules if k[0] == '27/2023/QH15' and k[1] == '2'])   # không lấy "Điều 2" của VB sửa đổi
        self.assertFalse([k for k in rules if k[0] == '96/2019/NĐ-CP'])                  # bỏ qua Điều hiệu lực thi hành
        r = rules[('123/2015/NĐ-CP', '2', ('1', '2'), 'amended')]
        self.assertIn('Căn cước điện tử', r['note'])
        self.assertEqual(r['amended_by'], 'khoản 1 Điều 1 Nghị định 07/2025/NĐ-CP (hiệu lực 09/01/2025)')

    def test_quoted_headings_are_not_cut_as_articles(self):
        from core.amendments import mark_quoted_headings
        from core.chunking import chunk_legal_document
        refs = {c['reference'].split(',')[0] for c in chunk_legal_document(mark_quoted_headings(AMEND_TEXT), 1)}
        self.assertNotIn('Điều 28a', refs)
        self.assertTrue({'Điều 1', 'Điều 2', 'Điều 3', 'Điều 4'} <= refs)

    def test_apply_merges_generated_labels_and_resets_stale_ones(self):
        from core.validity_seed import apply_validity_tags
        ht = LegalDocument.objects.create(document_number='123/2015/NĐ-CP', title='NĐ hộ tịch', document_type='Nghị định')
        mk = lambda ref, meta=None: DocumentChunk.objects.create(legal_document=ht, reference=ref, content='x', metadata=meta or {})
        k1, k3 = mk('Điều 2, Khoản 1'), mk('Điều 2, Khoản 3')
        art10 = mk('Điều 10')                                        # Điều chưa tách khoản: chỉ khoản 1 bị bãi bỏ
        stale = mk('Điều 50', {'validity_status': 'amended', 'amended_by': 'nhãn soạn tay cũ'})
        apply_validity_tags(verbose=False)
        for c in (k1, k3, art10, stale):
            c.refresh_from_db()
        self.assertEqual(k1.metadata['validity_status'], 'amended')
        self.assertIn('07/2025/NĐ-CP', k1.metadata['amended_by'])
        self.assertIn('Căn cước điện tử', k1.metadata['note'])
        self.assertNotIn('07/2025', k3.metadata.get('amended_by', ''))   # khoản 3 không bị NĐ 07/2025 sửa
        self.assertEqual(art10.metadata['validity_status'], 'amended')   # không loại cả Điều khỏi tìm kiếm
        self.assertIn('Bãi bỏ khoản 1 Điều 10', art10.metadata['note'])
        self.assertNotIn('validity_status', stale.metadata)              # nhãn cũ không còn trong quy tắc bị gỡ

    def test_repeal_with_annex_mention_is_still_a_repeal(self):
        from core.amendments import parse_amendments
        self.amend.content = ('Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số 151/2025/NĐ-CP\n'
                              '1. Thay thế, bổ sung, bãi bỏ các điểm, khoản tại Nghị định số 151/2025/NĐ-CP như sau:\n'
                              'a) Bãi bỏ khoản 3 Điều 5, điểm o khoản 4 Điều 9; Mẫu số 11 Phụ lục II.\n')
        st = {(r['article'], r['status']) for r in parse_amendments(self.amend)}
        self.assertIn(('5', 'repealed'), st)
        self.assertIn(('9', 'amended'), st)          # bãi bỏ một điểm: khoản 4 vẫn còn

    def test_curated_182_rule_only_hits_clause_4(self):
        import re
        from core.validity_seed import CURATED_VALIDITY_RULES
        rule = next(r for r in CURATED_VALIDITY_RULES if '146/2025' in (r['amended_by'] or ''))
        rx = re.compile(rule['article_pattern'])
        self.assertTrue(rx.search('Điều 182, Khoản 4') and rx.search('Điều 182'))
        self.assertFalse(rx.search('Điều 182, Khoản 1'))


ND151_EFFECT = (
    'Điều 20. Trách nhiệm thi hành\nCác Bộ trưởng chịu trách nhiệm thi hành Nghị định này.\n'
    'Điều 21. Hiệu lực thi hành\n'
    '1. Nghị định này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2025.\n'
    '4. Các quy định sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực thi hành\n'
    'a) Khoản 1 và khoản 2 Điều 22 Nghị định số 71/2024/NĐ-CP;\n'
    'b) Khoản 5 và khoản 11 Điều 9; khoản 1 Điều 19; các Điều 21, 22, 28, 40, 60; các Mẫu số 01/ĐK, 14/ĐK '
    'Nghị định số 101/2024/NĐ-CP;\n'
    'c) Điểm c khoản 2 và điểm a khoản 3 Điều 94; các Điều 20, 21 Nghị định số 102/2024/NĐ-CP;\n'
)


class RepealClauseTests(TestCase):
    """Cách 1 (20/11/2026): điều khoản hết hiệu lực theo điều "Hiệu lực thi hành" của văn bản khác."""

    def setUp(self):
        import datetime
        self.nd151 = LegalDocument.objects.create(
            document_number='151/2025/NĐ-CP', title='NĐ 151', document_type='Nghị định', content=ND151_EFFECT,
            effective_date=datetime.date(2025, 7, 1))
        self.nd101 = LegalDocument.objects.create(document_number='101/2024/NĐ-CP', title='NĐ 101',
                                                  document_type='Nghị định', effective_date=datetime.date(2024, 8, 1))
        self.nd102 = LegalDocument.objects.create(document_number='102/2024/NĐ-CP', title='NĐ 102', document_type='Nghị định')

    def test_parse_list_of_repealed_articles_and_clauses(self):
        from core.amendments import parse_repeals
        rules = {(r['doc_number'], r['article'], tuple(sorted(r['khoan'])), r['status']): r
                 for r in parse_repeals(self.nd151)}
        self.assertIn(('101/2024/NĐ-CP', '40', (), 'repealed'), rules)
        self.assertIn(('101/2024/NĐ-CP', '60', (), 'repealed'), rules)
        self.assertIn(('101/2024/NĐ-CP', '9', ('11', '5'), 'repealed'), rules)
        self.assertIn(('102/2024/NĐ-CP', '94', ('2', '3'), 'amended'), rules)     # bãi bỏ điểm: khoản vẫn còn
        self.assertIn(('71/2024/NĐ-CP', '22', ('1', '2'), 'repealed'), rules)
        self.assertIn('điểm b khoản 4 Điều 21 Nghị định 151/2025/NĐ-CP (hiệu lực 01/07/2025)',
                      rules[('101/2024/NĐ-CP', '40', (), 'repealed')]['amended_by'])
        self.assertFalse(any('Mẫu' in r['description'] for r in rules.values()))
        self.assertFalse(any(r['doc_number'] == '151/2025/NĐ-CP' for r in rules.values()))

    def test_single_repeal_line(self):
        from core.amendments import parse_repeals
        doc = LegalDocument.objects.create(
            document_number='87/2020/NĐ-CP', title='NĐ 87', document_type='Nghị định',
            content='Điều 25. Điều khoản thi hành\n1. Nghị định này có hiệu lực từ ngày 15/9/2020.\n'
                    '2. Bãi bỏ quy định tại khoản 1, khoản 2 Điều 12 Nghị định số 123/2015/NĐ-CP ngày 15 tháng 11 năm 2015 của Chính phủ.\n')
        (r,) = parse_repeals(doc)
        self.assertEqual((r['doc_number'], r['article'], r['khoan'], r['status']),
                         ('123/2015/NĐ-CP', '12', {'1', '2'}, 'repealed'))

    def test_apply_excludes_repealed_and_keeps_district_note_off(self):
        from core.validity_seed import apply_validity_tags
        from core.district_authority import apply_district_labels
        mk = lambda doc, ref, content='x': DocumentChunk.objects.create(legal_document=doc, reference=ref, content=content,
                                                                       embedding=[0.1] * 1024)
        d40 = mk(self.nd101, 'Điều 40, Khoản 2', 'Ủy ban nhân dân cấp xã chuyển hồ sơ đến cơ quan quản lý đất đai cấp huyện.')
        k5, k4 = mk(self.nd101, 'Điều 9, Khoản 5'), mk(self.nd101, 'Điều 9, Khoản 4')
        a94 = mk(self.nd102, 'Điều 94, Khoản 2')
        apply_validity_tags(verbose=False)
        apply_district_labels(verbose=False)
        for c in (d40, k5, k4, a94):
            c.refresh_from_db()
        self.assertEqual(d40.metadata['validity_status'], 'repealed')
        self.assertNotIn('district_note', d40.metadata)
        self.assertEqual(k5.metadata['validity_status'], 'repealed')
        self.assertNotIn('validity_status', k4.metadata or {})
        self.assertEqual(a94.metadata['validity_status'], 'amended')
        self.assertIn('Điểm c khoản 2', a94.metadata['note'])
        from core.retriever import retrieve_with_scores
        with patch('core.retriever.get_embedding', return_value=[0.1] * 1024):
            ids = {c.id for c, _ in retrieve_with_scores('hiến đất', top_k=20)}
        self.assertNotIn(d40.id, ids)
        self.assertIn(k4.id, ids)

    def test_context_shows_effective_date(self):
        from core.retriever import format_context_for_llm
        c = DocumentChunk.objects.create(legal_document=self.nd151, reference='Điều 5', content='x')
        self.assertIn('có hiệu lực từ 01/07/2025', format_context_for_llm([c]))


class EffectPeriodTests(TestCase):
    """Văn bản có thời hạn thực hiện: ghi thời hạn vào ngữ cảnh, cảnh báo khi sắp hết / đã hết (không gỡ nhãn bãi bỏ)."""

    TEXT = ('Điều 20. Trách nhiệm thi hành\nNghị định này được thực hiện đến trước ngày 01 tháng 01 năm 2000 (câu nhiễu ở điều khác).\n'
            'Điều 21. Hiệu lực thi hành\n1. Nghị định này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2025.\n'
            '2. Nghị định này được thực hiện đến trước ngày 01 tháng 3 năm 2027. Trường hợp các văn bản quy phạm pháp luật có '
            'liên quan đã được sửa đổi, bổ sung thì thực hiện theo văn bản mới.\n')

    def test_reads_period_from_effect_article_only(self):
        import datetime
        from core.effect_period import end_of_period
        self.assertEqual(end_of_period(self.TEXT), (datetime.date(2027, 3, 1), False))
        self.assertIsNone(end_of_period('Điều 1. Phạm vi\nNghị định này được thực hiện đến trước ngày 01 tháng 3 năm 2027.\n'))
        self.assertEqual(end_of_period('Điều 9. Hiệu lực thi hành\nQuyết định này có hiệu lực đến hết ngày 31 tháng 12 năm 2026.'),
                         (datetime.date(2026, 12, 31), True))
        self.assertEqual(end_of_period('Điều 23. Hiệu lực thi hành\n2. Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2027 trừ các trường hợp sau:'),
                         (datetime.date(2027, 3, 1), False))

    def test_warning_window(self):
        import datetime
        from core.effect_period import period_notes
        doc = LegalDocument.objects.create(document_number='151/2025/NĐ-CP', title='NĐ 151', document_type='Nghị định',
                                           content=self.TEXT)
        suffix, warn = period_notes(doc, today=datetime.date(2026, 1, 1))
        self.assertEqual((suffix, warn), (' — thực hiện đến trước ngày 01/03/2027', ''))
        _, warn = period_notes(doc, today=datetime.date(2026, 11, 20))
        self.assertIn('còn 101 ngày', warn)                         # 20/11/2026 -> hết 28/02/2027, tính cả hôm nay
        _, warn = period_notes(doc, today=datetime.date(2027, 3, 1))
        self.assertIn('đã hết thời hạn', warn)

    def test_context_carries_period_and_warning(self):
        import datetime
        from core.retriever import format_context_for_llm
        doc = LegalDocument.objects.create(document_number='151/2025/NĐ-CP', title='NĐ 151', document_type='Nghị định',
                                           content=self.TEXT, effective_date=datetime.date(2025, 7, 1))
        c = DocumentChunk.objects.create(legal_document=doc, reference='Điều 5', content='x')
        with patch('core.effect_period._today', return_value=datetime.date(2026, 11, 20)):
            ctx = format_context_for_llm([c])
        self.assertIn('thực hiện đến trước ngày 01/03/2027', ctx)
        self.assertIn('[CẢNH BÁO THỜI HẠN', ctx)


class QueryNormalizerTests(SimpleTestCase):
    """Chuẩn hóa viết tắt / văn nói trước truy xuất (core/query_prep.py), không gọi LLM."""

    def test_expands_abbreviations_in_context(self):
        from core.query_prep import normalize_query
        r = normalize_query('người lao động nghỉ vc thì cần lm j để chốt sổ bao hiểm xh')
        self.assertEqual(r['text'], 'người lao động nghỉ việc thì cần làm gì để chốt sổ bảo hiểm xã hội')
        self.assertEqual(normalize_query('nld bị cty nợ bhxh thì sao')['text'],
                         'người lao động bị công ty nợ bảo hiểm xã hội thì sao')

    def test_ambiguous_tokens_are_kept(self):
        from core.query_prep import normalize_query
        self.assertEqual(normalize_query('đk kết hôn cần giấy tờ gì')['text'], 'đăng ký kết hôn cần giấy tờ gì')
        self.assertEqual(normalize_query('đk hưởng lương hưu là gì')['text'], 'điều kiện hưởng lương hưu là gì')
        r = normalize_query('tài sản chung của vc khi ly hôn')
        self.assertIn('vợ chồng', r['text'])
        r = normalize_query('vc này giải quyết sao')            # không rõ nghĩa: giữ nguyên, báo nhập nhằng
        self.assertIn('vc', r['text']); self.assertIn('vc', r['ambiguous'])

    def test_no_legal_terms_are_added(self):
        """Không thêm thuật ngữ pháp lý: câu nhiễu sau chuẩn hóa phải giống câu chuẩn của chính nó."""
        from core.query_prep import normalize_query
        self.assertEqual(normalize_query('lm the nao de huy so do')['text'], 'làm the nao de huy so do')
        self.assertEqual(normalize_query('chốt sổ bao hiểm xh k')['text'], 'chốt sổ bảo hiểm xã hội không')

    def test_clean_question_is_untouched(self):
        from core.query_prep import normalize_query, prepare_first_turn_query
        q = 'Người lao động nghỉ việc thì cần làm gì để chốt sổ bảo hiểm xã hội?'
        self.assertEqual(normalize_query(q), {'text': q, 'changed': False, 'steps': [], 'unaccented': False, 'ambiguous': []})
        self.assertIsNone(prepare_first_turn_query(q)['rewritten'])

    def test_unaccented_flags_rewrite(self):
        from core.query_prep import is_unaccented, prepare_first_turn_query
        self.assertTrue(is_unaccented('nguoi lao dong nghi viec thi can lam gi'))
        self.assertFalse(is_unaccented('Thủ tục đăng ký khai sinh'))
        self.assertTrue(prepare_first_turn_query('dang ky ket hon can giay to gi')['needs_rewrite'])

    def test_benchmark_questions_are_not_triggered(self):
        """100 câu kiểm thử viết chuẩn: lớp chuẩn hóa không được đổi câu nào (số liệu mục 5.2.3 giữ nguyên)."""
        import json, os
        from core.query_prep import normalize_query
        path = os.path.join(os.path.dirname(__file__), '..', '..', 'benchmark', 'test_suite_100.json')
        if not os.path.exists(path):
            path = '/tmp/test_suite_100.json'
        if not os.path.exists(path):
            self.skipTest('không có test_suite_100.json')
        changed = [c['id'] for c in json.load(open(path, encoding='utf-8')) if normalize_query(c['question'])['changed']]
        self.assertEqual(changed, [])


class FirstTurnRewriteTests(SimpleTestCase):
    """Bước 2: ở lượt đầu, câu vẫn bẩn được Gemini thêm dấu / viết đủ viết tắt (không diễn đạt lại)."""

    def test_unaccented_question_is_restored_once(self):
        from core.query_prep import prepare_first_turn_query
        with patch('core.llm.restore_vietnamese_query', return_value='đăng ký kết hôn cần giấy tờ gì') as rs:
            r = prepare_first_turn_query('dang ky ket hon can giay to gi', use_rewrite=True)
        rs.assert_called_once()
        self.assertEqual((r['search_query'], r['rewrite_called']), ('đăng ký kết hôn cần giấy tờ gì', True))

    def test_paraphrase_is_rejected(self):
        """Câu ngoài phạm vi không được biến thành câu chung chung khớp nhầm kho."""
        from core.query_prep import prepare_first_turn_query
        q = 'hanh vi nao bi nghiem cam theo luat chan nuoi nam 2018'
        with patch('core.llm.restore_vietnamese_query',
                   return_value='Các hành vi bị nghiêm cấm trong lĩnh vực đất đai và lao động theo quy định pháp luật'):
            r = prepare_first_turn_query(q, use_rewrite=True)
        self.assertEqual(r['search_query'], q)
        self.assertIn('bỏ kết quả Gemini (khác câu gốc)', r['steps'])
        with patch('core.llm.restore_vietnamese_query',
                   return_value='Hành vi nào bị nghiêm cấm theo Luật Chăn nuôi năm 2018'):
            r = prepare_first_turn_query(q, use_rewrite=True)
        self.assertEqual(r['search_query'], 'Hành vi nào bị nghiêm cấm theo Luật Chăn nuôi năm 2018')

    def test_clean_or_resolved_question_does_not_call_gemini(self):
        from core.query_prep import prepare_first_turn_query
        with patch('core.llm.restore_vietnamese_query') as rs:
            prepare_first_turn_query('Thủ tục đăng ký khai sinh cần giấy tờ gì?', use_rewrite=True)
            r = prepare_first_turn_query('người lao động nghỉ vc thì cần lm j để chốt sổ bao hiểm xh', use_rewrite=True)
        rs.assert_not_called()
        self.assertIn('nghỉ việc', r['search_query'])

    def test_rewriter_error_falls_back_to_normalized_text(self):
        from core.query_prep import prepare_first_turn_query
        with patch('core.llm.restore_vietnamese_query', side_effect=RuntimeError('503')):
            r = prepare_first_turn_query('vc nay giai quyet sao', use_rewrite=True)
        self.assertEqual((r['search_query'], r['rewrite_called'], r['intent']), ('vc nay giai quyet sao', True, 'legal'))


class UnaccentedSmalltalkTests(SimpleTestCase):
    def test_unaccented_greetings_match(self):
        for q in ('xin chao', 'cam on ban', 'tam biet nhe', 'chao buoi sang', 'ban la ai'):
            self.assertIsNotNone(detect_smalltalk(q), q)

    def test_unaccented_legal_questions_still_go_to_rag(self):
        for q in ('xin chao, dang ky ket hon can giay to gi', 'cam on, cho hoi thu tuc khai sinh',
                  'chao ban toi muon hoi ve so do', 'ok vay thu tuc tach thua the nao'):
            self.assertIsNone(detect_smalltalk(q), q)


class GeminiTimeoutConfigTests(SimpleTestCase):
    """Mỗi lời gọi Gemini có timeout và không để SDK tự thử lại (lỗi thì chuyển model dự phòng ngay)."""
    databases = []

    def test_every_call_sets_timeout_and_disables_sdk_retries(self):
        from unittest.mock import MagicMock
        from core import llm
        client = MagicMock()
        client.models.generate_content.side_effect = [RuntimeError('503 UNAVAILABLE'), MagicMock(text='ok')]
        client.models.generate_content_stream.return_value = iter([MagicMock(text='a')])
        with patch.object(llm, 'get_gemini_client', return_value=client), \
             patch.object(llm, 'DEFAULT_MODEL', 'm1'), patch.object(llm, 'FALLBACK_MODELS', ['m2']):
            self.assertEqual(llm.ask_gemini('q'), 'ok')
            self.assertEqual(list(llm.ask_gemini_stream('q')), ['a'])
        configs = [c.kwargs['config'] for c in client.models.generate_content.call_args_list]
        configs.append(client.models.generate_content_stream.call_args.kwargs['config'])
        for cfg in configs:
            self.assertEqual(cfg.http_options.timeout, int(llm.GEMINI_TIMEOUT_SEC * 1000))
            self.assertEqual(cfg.http_options.retry_options.attempts, 1)
        self.assertEqual([c.kwargs['model'] for c in client.models.generate_content.call_args_list], ['m1', 'm2'])

class AmendmentPhraseLocationTests(TestCase):
    def setUp(self):
        import datetime
        self.amend = LegalDocument.objects.create(
            document_number='104/2022/NĐ-CP', title='NĐ sửa đổi', document_type='Nghị định', content='',
            effective_date=datetime.date(2023, 1, 1))

    def test_phrase_change_located_after_tai_is_labeled(self):
        from core.amendments import parse_amendments
        self.amend.content = ('Điều 1. Bãi bỏ, thay thế một số cụm từ quy định tại các nghị định\n'
                              '1. Bãi bỏ cụm từ “phải xuất trình giấy tờ chứng minh nơi cư trú” tại khoản 1 Điều 2 '
                              'Nghị định số 123/2015/NĐ-CP ngày 15 tháng 11 năm 2015.\n')
        rules = parse_amendments(self.amend)
        self.assertEqual([(r['doc_number'], r['article'], r['khoan'], r['status']) for r in rules],
                         [('123/2015/NĐ-CP', '2', {'1'}, 'amended')])


class CsrfTrustedOriginsTests(TestCase):
    """Triển khai sau HTTPS: trang /admin phải nhận form gửi từ origin https có trong CSRF_TRUSTED_ORIGINS."""
    HOST = 'lawbot.example.com'

    def test_env_list_is_parsed(self):
        import importlib, os
        import config.settings as s
        try:
            with patch.dict(os.environ, {'CSRF_TRUSTED_ORIGINS': ' https://a.example , https://*.trycloudflare.com ,'}):
                importlib.reload(s)
                self.assertEqual(s.CSRF_TRUSTED_ORIGINS, ['https://a.example', 'https://*.trycloudflare.com'])
            with patch.dict(os.environ, {'CSRF_TRUSTED_ORIGINS': ''}):
                importlib.reload(s)
                self.assertEqual(s.CSRF_TRUSTED_ORIGINS, [])
        finally:
            importlib.reload(s)

    def test_secure_cookie_flags_from_env(self):
        import importlib, os
        import config.settings as s
        try:
            with patch.dict(os.environ, {'SESSION_COOKIE_SECURE': 'True', 'CSRF_COOKIE_SECURE': 'true'}):
                importlib.reload(s)
                self.assertEqual((s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE), (True, True))
            with patch.dict(os.environ, {'SESSION_COOKIE_SECURE': '', 'CSRF_COOKIE_SECURE': 'False'}):
                importlib.reload(s)
                self.assertEqual((s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE), (False, False))
        finally:
            importlib.reload(s)

    def _post_login(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.get('/admin/login/', HTTP_HOST=self.HOST)
        return c.post('/admin/login/', {'username': 'khong-co', 'password': 'sai',
                                        'csrfmiddlewaretoken': c.cookies['csrftoken'].value},
                      HTTP_HOST=self.HOST, HTTP_ORIGIN=f'https://{self.HOST}')

    def test_https_origin_rejected_without_setting(self):
        from django.test import override_settings
        with override_settings(ALLOWED_HOSTS=[self.HOST], CSRF_TRUSTED_ORIGINS=[]):
            self.assertEqual(self._post_login().status_code, 403)

    def test_https_origin_accepted_when_trusted(self):
        from django.test import override_settings
        with override_settings(ALLOWED_HOSTS=[self.HOST], CSRF_TRUSTED_ORIGINS=[f'https://{self.HOST}']):
            self.assertEqual(self._post_login().status_code, 200)   # vào được form, chỉ báo sai mật khẩu


# =====================================================================
# Reranker: tự dùng ONNX Runtime int8 khi đã có file, không thì PyTorch
# =====================================================================
from unittest.mock import MagicMock  # noqa: E402


class RerankerBackendTests(SimpleTestCase):
    def setUp(self):
        from core import reranker
        self.reranker = reranker
        reranker._onnx_scorer, reranker._onnx_checked = None, False

    def tearDown(self):
        self.reranker._onnx_scorer, self.reranker._onnx_checked = None, False

    class _Chunk:
        def __init__(self, content):
            self.content = content

    def test_falls_back_to_torch_when_int8_file_missing(self):
        from pathlib import Path
        with patch('core.reranker_onnx.INT8_PATH', Path('/khong/co/file.onnx')):
            self.assertEqual(self.reranker.reranker_backend(), 'torch')

    def test_torch_backend_forced_by_env(self):
        with patch.object(self.reranker, 'RERANKER_BACKEND', 'torch'):
            self.assertEqual(self.reranker.reranker_backend(), 'torch')

    def test_uses_onnx_scores_without_loading_torch_model(self):
        fake = MagicMock()
        fake.score.return_value = [-2.0, 3.0, 0.0]
        self.reranker._onnx_scorer, self.reranker._onnx_checked = fake, True
        chunks = [self._Chunk('a'), self._Chunk('b'), self._Chunk('c')]
        with patch.object(self.reranker, '_get_reranker') as torch_loader:
            out = self.reranker.rerank('câu hỏi', chunks, top_n=2)
        torch_loader.assert_not_called()
        self.assertEqual([c.content for c, _ in out], ['b', 'c'])
        self.assertAlmostEqual(out[0][1], 0.9526, places=4)   # sigmoid(3)
        fake.score.assert_called_once()
        self.assertEqual(fake.score.call_args.args[0], [['câu hỏi', 'a'], ['câu hỏi', 'b'], ['câu hỏi', 'c']])

    def test_only_one_question_is_scored_at_a_time(self):
        import threading
        import time
        guard, dang_cham, cao_nhat = threading.Lock(), [0], [0]

        def score(pairs, **kw):
            with guard:
                dang_cham[0] += 1
                cao_nhat[0] = max(cao_nhat[0], dang_cham[0])
            time.sleep(0.05)
            with guard:
                dang_cham[0] -= 1
            return [float(pairs[0][1])]

        fake = MagicMock()
        fake.score.side_effect = score
        self.reranker._onnx_scorer, self.reranker._onnx_checked = fake, True
        kq = {}

        def ask(i):
            kq[i] = self.reranker.rerank('q', [self._Chunk(str(i))], use_sigmoid=False)[0][1]

        threads = [threading.Thread(target=ask, args=(i,)) for i in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join(10)
        self.assertEqual(cao_nhat[0], 1)
        self.assertEqual(kq, {0: 0.0, 1: 1.0, 2: 2.0, 3: 3.0})   # câu nào nhận đúng điểm câu đó

    def test_lock_is_released_after_scoring_error(self):
        fake = MagicMock()
        fake.score.side_effect = RuntimeError('lỗi suy luận')
        self.reranker._onnx_scorer, self.reranker._onnx_checked = fake, True
        with self.assertRaises(RuntimeError):
            self.reranker.rerank('q', [self._Chunk('a')])
        self.assertFalse(self.reranker._rerank_lock.locked())

    def test_wait_for_turn_free_lock_takes_turn_without_waiting(self):
        """Không ai giữ khóa: không phải chờ, rerank() trong cùng luồng dùng luôn lượt (không tự khóa lại mà treo)."""
        fake = MagicMock()
        fake.score.return_value = [0.0]
        self.reranker._onnx_scorer, self.reranker._onnx_checked = fake, True
        try:
            self.assertEqual(list(self.reranker.wait_for_turn()), [])
            self.assertTrue(self.reranker._rerank_lock.locked())
            self.assertEqual(len(self.reranker.rerank('q', [self._Chunk('a')])), 1)
        finally:
            self.reranker.release_turn()
        self.assertFalse(self.reranker._rerank_lock.locked())
        self.assertEqual(self.reranker._in_line, 0)
        self.reranker.release_turn()   # gọi lại không lỗi, không trả khóa hai lần
        self.assertEqual(self.reranker._in_line, 0)

    def test_wait_for_turn_reports_others_while_lock_busy(self):
        """Câu khác đang giữ lượt: báo số câu khác đang xử lý, tới lượt khi câu kia trả khóa."""
        import threading
        giu_luot = threading.Event()
        tra_luot = threading.Event()

        def cau_dang_chay():
            list(self.reranker.wait_for_turn())
            giu_luot.set()
            tra_luot.wait(10)
            self.reranker.release_turn()

        th = threading.Thread(target=cau_dang_chay)
        th.start()
        self.assertTrue(giu_luot.wait(10))
        bao = []
        try:
            for others in self.reranker.wait_for_turn(poll_seconds=0.05):
                bao.append(others)
                tra_luot.set()
            self.assertEqual(bao, [1])
            self.assertTrue(self.reranker._rerank_lock.locked())
        finally:
            self.reranker.release_turn()
            th.join(10)
        self.assertFalse(self.reranker._rerank_lock.locked())
        self.assertEqual(self.reranker._in_line, 0)

    def test_onnx_load_error_falls_back_to_torch(self):
        import tempfile
        from pathlib import Path
        with tempfile.NamedTemporaryFile(suffix='.onnx') as f, \
                patch('core.reranker_onnx.INT8_PATH', Path(f.name)), \
                patch('core.reranker_onnx.OnnxReranker', side_effect=RuntimeError('file hỏng')):
            self.assertEqual(self.reranker.reranker_backend(), 'torch')


# =====================================================================
# Hàm chấm Recall@k của benchmark
# =====================================================================
class BenchmarkHitTests(SimpleTestCase):
    """Số hiệu, mã và tên lấy từ dữ liệu thật; trước 26/11/2026 hàm chấm tính trúng nhầm các ca này."""

    @staticmethod
    def _proc(code, name):
        from types import SimpleNamespace as NS
        return NS(chunk_type='procedure', reference='Thành phần hồ sơ', legal_document=None,
                  procedure=NS(procedure_code=code, name=name))

    @staticmethod
    def _law(number, title, ref):
        from types import SimpleNamespace as NS
        return NS(chunk_type='law', reference=ref, procedure=None,
                  legal_document=NS(document_number=number, title=title))

    @staticmethod
    def _rank(chunks, **case):
        from core.benchmark_eval import check_hit_for_test_case
        return check_hit_for_test_case([(c, 0.9) for c in chunks], case)['best_rank']

    TANG_CHO = {'expected_proc': 'Đăng ký biến động quyền sử dụng đất', 'expected_code': '1.116885'}

    def test_law_chunk_is_not_a_hit_for_procedure_question(self):
        law = self._law('101/2024/NĐ-CP', 'Nghị định về đăng ký đất đai', 'Điều 19, Khoản 4')
        right = self._proc('1.116885', 'Đăng ký biến động quyền sử dụng đất trong các trường hợp tặng cho')
        self.assertIsNone(self._rank([law], **self.TANG_CHO))
        self.assertEqual(self._rank([law, right], **self.TANG_CHO), 2)

    def test_same_name_other_code_is_not_a_hit(self):
        other = self._proc('1.116900', 'Đăng ký biến động quyền sử dụng đất trường hợp tặng cho cho Nhà nước')
        self.assertIsNone(self._rank([other], **self.TANG_CHO))
        self.assertIsNone(self._rank([self._proc('11.116885', 'x')], **self.TANG_CHO))
        self.assertIsNone(self._rank([self._proc('', 'Đăng ký biến động quyền sử dụng đất')], **self.TANG_CHO))

    def test_name_is_used_only_without_code(self):
        chunk = self._proc('1.000894', 'Thủ tục đăng ký kết hôn')
        self.assertEqual(self._rank([chunk], expected_proc='Đăng ký kết hôn'), 1)
        self.assertEqual(self._rank([chunk], expected_code='1.000894'), 1)
        self.assertIsNone(self._rank([chunk]))

    def test_law_question_matches_document_and_article(self):
        case = {'expected_doc': 'Luật Nhà ở số 27/2023/QH15', 'expected_ref': 'Điều 5'}
        luat = ('27/2023/QH15', 'Luật Nhà ở')
        self.assertEqual(self._rank([self._law(*luat, 'Điều 5, Khoản 1')], **case), 1)
        self.assertEqual(self._rank([self._law(*luat, 'Điều 5')], **case), 1)
        self.assertIsNone(self._rank([self._law(*luat, 'Điều 54')], **case))
        self.assertIsNone(self._rank([self._law('31/2024/QH15', 'Luật Đất đai', 'Điều 5')], **case))
        self.assertEqual(self._rank([self._law(*luat, 'Điều 9')], expected_doc=case['expected_doc']), 1)

    def test_empty_fields_never_match(self):
        case = {'expected_doc': 'Luật Nhà ở số 27/2023/QH15', 'expected_ref': 'Điều 5'}
        self.assertIsNone(self._rank([self._law('', '', 'Điều 5')], **case))
        self.assertIsNone(self._rank([self._law('27/2023/QH15', 'Luật Nhà ở', '')], **case))
