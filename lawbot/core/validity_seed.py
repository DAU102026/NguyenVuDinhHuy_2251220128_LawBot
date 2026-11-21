"""
Seed script: Gán nhãn cờ trạng thái hiệu lực (repealed / amended) cấp điều khoản cho nhóm 26 điều luật tiêu biểu.

Mục tiêu (theo thiết kế Luận văn):
1. Tách biệt hai loại:
   - 'repealed': Bãi bỏ hoàn toàn -> Lọc thẳng ở Retriever (WHERE status != 'repealed').
   - 'amended': Sửa đổi, bổ sung -> Giữ lại ở Retriever nhưng gắn chú thích [LƯU Ý: Điều khoản này đã được sửa đổi bởi {amended_by}]
     để LLM viện dẫn chuẩn xác cho người dùng mà không trích văn bản cũ.
2. Giúp đo lường tỷ lệ sai số trước và sau khi áp dụng lọc hiệu lực (phục vụ phân tích sai số Chương 5).
"""

import os
import sys
import re
import django

# Khởi tạo Django nếu chạy độc lập
if __name__ == '__main__':
    import io
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding='utf-8')
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()

from core.models import LegalDocument, DocumentChunk

CURATED_VALIDITY_RULES = [
    # =========================================================================
    # 1. LĨNH VỰC HỘ TỊCH & CƯ TRÚ
    # Đối chiếu toàn văn Nghị định 104/2022/NĐ-CP (vbpl.vn, 15/11/2026): với Nghị định 123/2015/NĐ-CP, nghị định
    # này chỉ bãi bỏ một cụm từ tại khoản 1 Điều 2 (khoản 2 Điều 13). Các nhãn soạn tay trước đây ghi "Khoản 1..7
    # Điều 11 Nghị định 104/2022" cho Điều 3, 9, 10, 12, 14, 21, 22 không có trong văn bản (Điều 11 sửa Nghị định
    # 43/2014/NĐ-CP về đất đai) và nhãn Điều 69 Luật Hộ tịch (thực tế là trách nhiệm UBND cấp tỉnh) đã được gỡ.
    # Các sửa đổi khác của Nghị định 123/2015 (Nghị định 07/2025/NĐ-CP) sinh tự động từ toàn văn (core/amendments.py).
    # =========================================================================
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 2(, Khoản 1)?$",
        "validity_status": "amended",
        "amended_by": "khoản 2 Điều 13 Nghị định 104/2022/NĐ-CP (hiệu lực 01/01/2023)",
        "note": "Bãi bỏ cụm từ \"trong giai đoạn chuyển tiếp, người yêu cầu đăng ký hộ tịch phải xuất trình giấy tờ "
                "chứng minh nơi cư trú\" tại khoản 1 Điều 2 Nghị định 123/2015/NĐ-CP.",
        "description": "Bỏ yêu cầu xuất trình giấy tờ chứng minh nơi cư trú khi đăng ký hộ tịch",
    },

    # =========================================================================
    # 2. LĨNH VỰC LAO ĐỘNG & BẢO HIỂM
    # Nhãn soạn tay trước đây ghi Điều 169, 91 Bộ luật Lao động "sửa đổi bởi" Nghị định 135/2020, 74/2024 (thực tế
    # là nghị định hướng dẫn, không sửa luật), Điều 152 "sửa đổi bởi" Nghị định 70/2023 (thực tế sửa Nghị định
    # 152/2020), Điều 2 Nghị định 70/2023 "bị bãi bỏ" (thực tế là điều bãi bỏ quy định của Nghị định 35/2022) và
    # Điều 52 Luật Việc làm 2013 (cả luật đã hết hiệu lực): đã gỡ.
    # =========================================================================
    {
        "doc_number": "45/2019/QH14",
        "article_pattern": r"^Điều 219(, Khoản 1)?$",
        "validity_status": "amended",
        "amended_by": "khoản 2 Điều 140 Luật Bảo hiểm xã hội số 41/2024/QH15 (hiệu lực 01/7/2025)",
        "note": "Khoản 1 Điều 219 sửa đổi, bổ sung Luật Bảo hiểm xã hội số 58/2014/QH13; luật này đã hết hiệu lực từ "
                "01/7/2025 (khoản 2 Điều 140 Luật Bảo hiểm xã hội số 41/2024/QH15), nên nội dung khoản 1 không còn áp "
                "dụng, phải tra cứu theo Luật Bảo hiểm xã hội số 41/2024/QH15. Khoản 2 (sửa Điều 32 Bộ luật Tố tụng "
                "dân sự) giữ nguyên.",
        "description": "Khoản 1 Điều 219 BLLĐ sửa luật BHXH đã hết hiệu lực",
    },

    # =========================================================================
    # 3. LĨNH VỰC ĐẤT ĐAI & NHÀ Ở
    # Nhãn theo Luật 43/2024/QH15, NĐ 07/2025/NĐ-CP, NĐ 226/2025/NĐ-CP sinh tự động từ toàn văn (core/amendments.py),
    # thay cho các nhãn soạn tay trước đây (ghi sai: Điều 256-259 Luật Đất đai, Điều 198 Luật Nhà ở, Điều 83 Luật KDBĐS
    # không bị Luật 43/2024 sửa; Điều 104 NĐ 102/2024 là điều bãi bỏ nghị định khác, không bị bãi bỏ).
    # =========================================================================
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 182(, Khoản 4)?$",
        "validity_status": "amended",
        "amended_by": "khoản 4 Điều 16 Luật 146/2025/QH15 (hiệu lực 01/01/2026)",
        "note": "Điểm a khoản 4 Điều 182 Luật Đất đai đã bị bãi bỏ (khoản 4 Điều 16 Luật 146/2025/QH15); "
                "các điểm còn lại của khoản 4 giữ nguyên.",
        "description": "Bãi bỏ điểm a khoản 4 Điều 182 Luật Đất đai",
    },

    # =========================================================================
    # 4. LUẬT BẢO HIỂM XÃ HỘI 41/2024/QH15 — các chỗ sửa đổi theo văn bản hợp nhất 19/VBHN-VPQH ngày 12/02/2026
    # =========================================================================
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 16\b",
        "validity_status": "amended",
        "amended_by": "điểm s khoản 1 Điều 62 Luật Thanh tra 84/2025/QH15 (hiệu lực 01/7/2025)",
        "note": "Khoản 1 hiện hành: Cơ quan bảo hiểm xã hội là cơ quan nhà nước có chức năng thực hiện chế độ, chính sách bảo hiểm xã hội; quản lý và sử dụng các quỹ bảo hiểm xã hội, quỹ bảo hiểm thất nghiệp, quỹ bảo hiểm y tế; nhiệm vụ khác theo quy định của Luật này và luật khác có liên quan. (Đã bỏ cụm từ \"thanh tra chuyên ngành về đóng bảo hiểm xã hội, bảo hiểm thất nghiệp, bảo hiểm y tế\".)",
        "description": "Bỏ chức năng thanh tra chuyên ngành của cơ quan BHXH (khoản 1)",
    },
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 17, Khoản 5\b",
        "validity_status": "amended",
        "amended_by": "điểm s khoản 1 Điều 62 Luật Thanh tra 84/2025/QH15 (hiệu lực 01/7/2025)",
        "note": "Khoản 5 hiện hành: Kiểm tra việc thực hiện pháp luật về bảo hiểm xã hội bắt buộc, bảo hiểm xã hội tự nguyện, việc thực hiện hợp đồng khám bệnh, chữa bệnh bảo hiểm y tế; việc đóng, chi trả bảo hiểm thất nghiệp, bảo hiểm y tế. (Đã bỏ câu \"Thanh tra chuyên ngành về đóng bảo hiểm xã hội, bảo hiểm thất nghiệp, bảo hiểm y tế.\")",
        "description": "Bỏ nhiệm vụ thanh tra chuyên ngành của cơ quan BHXH",
    },
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 37(, Khoản 1)?\b",   # Điều 37 ngắn → 1 chunk nguyên Điều
        "validity_status": "amended",
        "amended_by": "khoản 2 Điều 86 Luật Phục hồi, phá sản 142/2025/QH15 (hiệu lực 01/3/2026)",
        "note": "Điểm a khoản 1 hiện hành: Trong trường hợp người sử dụng lao động gặp khó khăn phải tạm dừng sản xuất, kinh doanh dẫn đến việc người lao động và người sử dụng lao động không có khả năng đóng bảo hiểm xã hội hoặc người sử dụng lao động được áp dụng thủ tục phục hồi theo quy định của pháp luật về phục hồi, phá sản thì được tạm dừng đóng vào quỹ hưu trí và tử tuất.",
        "description": "Bổ sung trường hợp áp dụng thủ tục phục hồi được tạm dừng đóng quỹ hưu trí, tử tuất",
    },
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 53, Khoản 2\b",
        "validity_status": "amended",
        "amended_by": "khoản 2 Điều 29 Luật Dân số 113/2025/QH15 (hiệu lực 01/7/2026)",
        "note": "Điểm c khoản 2 hiện hành: Trường hợp vợ sinh đôi hoặc vợ sinh con thứ hai thì được nghỉ 10 ngày làm việc. Trường hợp sinh ba trở lên thì được nghỉ thêm 03 ngày làm việc cho mỗi con tính từ con thứ ba trở đi.",
        "description": "Sửa số ngày lao động nam được nghỉ khi vợ sinh đôi / sinh con thứ hai",
    },
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 66, Khoản 3\b",
        "validity_status": "amended",
        "amended_by": "Điều 40 Luật Nhà giáo 73/2025/QH15 (hiệu lực 01/01/2026)",
        "note": "Bổ sung khoản 3a: Mức lương hưu hằng tháng của đối tượng quy định tại khoản 2 Điều 26 của Luật Nhà giáo được tính như quy định tại khoản 1 Điều này, thời gian nghỉ hưu ở tuổi thấp hơn thì không giảm tỷ lệ phần trăm hưởng lương hưu theo quy định tại khoản 3 Điều này.",
        "description": "Bổ sung khoản 3a về lương hưu của nhà giáo nghỉ hưu sớm",
    },
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 136, Khoản 5\b",
        "validity_status": "amended",
        "amended_by": "điểm s khoản 1 Điều 62 Luật Thanh tra 84/2025/QH15 (hiệu lực 01/7/2025)",
        "note": "Khoản 5 hiện hành: Kiểm tra, xử lý vi phạm pháp luật, giải quyết khiếu nại, tố cáo về trợ cấp hưu trí xã hội, bảo hiểm xã hội bắt buộc, bảo hiểm xã hội tự nguyện, trừ quy định tại khoản 2 Điều 137 của Luật này. (Đã bỏ cụm từ \"thanh tra,\".)",
        "description": "Bỏ thẩm quyền thanh tra (Bộ LĐ-TB&XH)",
    },
    {
        "doc_number": "41/2024/QH15",
        "article_pattern": r"^Điều 137\b",
        "validity_status": "amended",
        "amended_by": "điểm s khoản 1 Điều 62 Luật Thanh tra 84/2025/QH15 (hiệu lực 01/7/2025)",
        "note": "Khoản 2 hiện hành: Kiểm tra, xử lý vi phạm pháp luật và giải quyết khiếu nại, tố cáo về quản lý tài chính bảo hiểm xã hội. Khoản 6 hiện hành: ...; theo dõi, đánh giá, kiểm tra tình hình thực hiện bảo hiểm hưu trí bổ sung; ... (Đã bỏ cụm từ \"thanh tra,\" ở khoản 2 và khoản 6.)",
        "description": "Bỏ thẩm quyền thanh tra (Bộ Tài chính)",
    },
]


# Trạng thái hiệu lực cấp văn bản (BR-03). expired: bị loại khỏi truy xuất; partially_expired: vẫn truy xuất,
# kèm cảnh báo "Hết hiệu lực một phần" và các nhãn cấp điều khoản ở trên.
DOCUMENT_STATUS_RULES = [
    {"doc_number": "38/2013/QH13", "status": "expired",
     "description": "Luật Việc làm 2013 hết hiệu lực toàn bộ (vbpl.vn)"},
    {"doc_number": "74/2024/NĐ-CP", "status": "expired",
     "description": "Nghị định lương tối thiểu 2024 hết hiệu lực toàn bộ (vbpl.vn)"},
    {"doc_number": "41/2024/QH15", "status": "partially_expired",
     "description": "Luật BHXH 2024 được sửa đổi, bổ sung bởi 4 luật năm 2025 (19/VBHN-VPQH)"},
]


def apply_validity_tags(verbose: bool = True, reset: bool = True) -> dict:
    """
    Gán metadata validity_status / amended_by / note cho chunk theo:
    - CURATED_VALIDITY_RULES (soạn tay, có nguồn ghi trong từng quy tắc);
    - quy tắc sinh từ toàn văn văn bản sửa đổi đã nạp (core.amendments.amendment_rules).
    Chạy lại từ đầu mỗi lần (reset=True) để nhãn đã gỡ khỏi quy tắc không còn sót lại. Một chunk bị nhiều văn bản sửa
    thì gộp nguồn và nội dung hiện hành. Ghi chú thẩm quyền cấp huyện (district_note) không bị đụng tới; sau hàm này
    cần chạy core.district_authority.apply_district_labels() (seed_phase3 đã làm).
    """
    from core.amendments import amendment_rules, chunk_matches

    if reset:
        reset_validity_tags(verbose=False)
    stats = {
        "rules_total": len(CURATED_VALIDITY_RULES),
        "rules_matched": 0,
        "chunks_updated": 0,
        "repealed_chunks": 0,
        "amended_chunks": 0,
    }
    labels = {}          # chunk_id -> {"status", "by": [...], "notes": [...]}

    def collect(chunk, status, amended_by, note):
        lab = labels.setdefault(chunk.id, {"status": "amended", "by": [], "notes": [], "chunk": chunk})
        if status == "repealed":
            lab["status"] = "repealed"
        if amended_by and amended_by not in lab["by"]:
            lab["by"].append(amended_by)
        if note and note not in lab["notes"]:
            lab["notes"].append(note)

    for rule in CURATED_VALIDITY_RULES:
        art_regex = re.compile(rule["article_pattern"], re.IGNORECASE)
        matched = [c for c in DocumentChunk.objects.filter(legal_document__document_number__icontains=rule["doc_number"])
                   if art_regex.search(c.reference)]
        if matched:
            stats["rules_matched"] += 1
        for c in matched:
            collect(c, rule["validity_status"], rule["amended_by"], rule.get("note"))
        if verbose:
            tag_name = "BÃI BỎ [repealed]" if rule["validity_status"] == "repealed" else "SỬA ĐỔI [amended]"
            print(f"- [{tag_name}] [{rule['doc_number']}] {rule['article_pattern']} -> {len(matched)} chunks ({rule['description']})")

    generated = amendment_rules()
    stats["generated_rules"] = len(generated)
    stats["generated_matched"] = 0
    by_doc = {}
    for rule in generated:
        by_doc.setdefault(rule["doc_number"], []).append(rule)
    for doc_num, rules in by_doc.items():
        chunks = list(DocumentChunk.objects.filter(legal_document__document_number=doc_num))
        for rule in rules:
            hit = False
            for c in chunks:
                level = chunk_matches(c.reference, rule["article"], rule["khoan"])
                if not level:
                    continue
                hit = True
                if rule["status"] == "repealed" and level == "exact":
                    collect(c, "repealed", rule["amended_by"], "")
                else:   # chunk chứa cả phần còn hiệu lực: giữ lại, ghi rõ phần bị sửa / bãi bỏ
                    collect(c, "amended", rule["amended_by"], rule["note"] or rule["description"])
            stats["generated_matched"] += hit

    for lab in labels.values():
        c = lab["chunk"]
        meta = c.metadata or {}
        meta["validity_status"] = lab["status"]
        if lab["by"]:
            meta["amended_by"] = "; ".join(lab["by"])
        if lab["notes"] and lab["status"] != "repealed":
            meta["note"] = " | ".join(lab["notes"])
        c.metadata = meta
        c.save(update_fields=["metadata"])
        stats["chunks_updated"] += 1
        stats["repealed_chunks" if lab["status"] == "repealed" else "amended_chunks"] += 1

    from django.utils import timezone
    stats["documents_updated"] = 0
    for rule in DOCUMENT_STATUS_RULES:
        n = LegalDocument.objects.filter(document_number=rule["doc_number"]).update(
            status=rule["status"], last_checked_at=timezone.now(), updated_at=timezone.now())
        stats["documents_updated"] += n
        if verbose:
            print(f"- [VĂN BẢN {rule['status']}] [{rule['doc_number']}] -> {n} văn bản ({rule['description']})")
    if verbose:
        print(f"Quy tắc sinh từ văn bản sửa đổi: {stats['generated_rules']} (khớp chunk: {stats['generated_matched']}) | "
              f"chunk gắn nhãn: {stats['chunks_updated']} (bãi bỏ {stats['repealed_chunks']})")
    return stats


def reset_validity_tags(verbose: bool = True) -> int:
    """
    Gỡ bỏ validity_status và amended_by trong metadata để phục vụ thử nghiệm so sánh A/B (trước và sau khi áp dụng lọc hiệu lực).
    """
    chunks = DocumentChunk.objects.filter(
        metadata__has_key='validity_status'
    )
    count = 0
    for c in chunks:
        meta = c.metadata or {}
        if 'validity_status' in meta or 'amended_by' in meta:
            meta.pop('validity_status', None)
            meta.pop('amended_by', None)
            meta.pop('note', None)
            c.metadata = meta
            c.save(update_fields=['metadata'])
            count += 1

    if verbose:
        print(f"Đã reset hoàn tất nhãn hiệu lực cho {count} chunks.")
    return count


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--reset':
        print("=== RESET NHÃN HIỆU LỰC (TRỞ VỀ BAN ĐẦU) ===")
        reset_validity_tags()
    else:
        print("=== BẮT ĐẦU GÁN NHÃN HIỆU LỰC CHO NHÓM 26 ĐIỀU KHOẢN TIÊU BIỂU ===")
        res = apply_validity_tags()
        print("\n=== KẾT QUẢ TỔNG HỢP ===")
        print(f"- Tổng số điều khoản quy tắc: {res['rules_total']}")
        print(f"- Số quy tắc khớp thành công: {res['rules_matched']}")
        print(f"- Tổng chunks được gắn nhãn: {res['chunks_updated']}")
        print(f"  + Số chunks bị bãi bỏ (repealed): {res['repealed_chunks']}")
        print(f"  + Số chunks được sửa đổi/bổ sung (amended): {res['amended_chunks']}")
