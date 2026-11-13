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
        self.client.force_login(self.admin)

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
