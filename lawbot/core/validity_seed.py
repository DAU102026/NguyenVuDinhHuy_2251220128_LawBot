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
    # 1. LĨNH VỰC HỘ TỊCH & CƯ TRÚ (Bãi bỏ sổ hộ khẩu giấy theo Luật Cư trú & NĐ 104/2022)
    # =========================================================================
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 2\b",
        "validity_status": "amended",
        "amended_by": "Khoản 1 Điều 11 Nghị định 104/2022/NĐ-CP (bãi bỏ việc xuất trình giấy tờ chứng minh nơi cư trú; cơ quan giải quyết TTHC khai thác thông tin từ CSDL Quốc gia về dân cư)",
        "description": "Bãi bỏ xuất trình sổ hộ khẩu/chứng minh nơi cư trú khi đăng ký hộ tịch",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 3\b",
        "validity_status": "amended",
        "amended_by": "Nghị định 104/2022/NĐ-CP và Nghị định 87/2020/NĐ-CP (bổ sung phương thức nộp hồ sơ đăng ký hộ tịch trực tuyến qua Cổng Dịch vụ công)",
        "description": "Bổ sung hình thức đăng ký hộ tịch trực tuyến",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 9\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 11 Nghị định 104/2022/NĐ-CP (bãi bỏ quy định nộp văn bản xác nhận nơi cư trú khi đăng ký khai sinh)",
        "description": "Bãi bỏ xác nhận nơi cư trú trong hồ sơ đăng ký khai sinh",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 10\b",
        "validity_status": "amended",
        "amended_by": "Khoản 3 Điều 11 Nghị định 104/2022/NĐ-CP (bãi bỏ xuất trình sổ hộ khẩu giấy khi đăng ký kết hôn)",
        "description": "Bãi bỏ sổ hộ khẩu khi đăng ký kết hôn",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 12\b",
        "validity_status": "amended",
        "amended_by": "Khoản 4 Điều 11 Nghị định 104/2022/NĐ-CP (bãi bỏ xuất trình sổ hộ khẩu của người chết khi đăng ký khai tử)",
        "description": "Bãi bỏ sổ hộ khẩu khi đăng ký khai tử",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 14\b",
        "validity_status": "amended",
        "amended_by": "Khoản 5 Điều 11 Nghị định 104/2022/NĐ-CP (bãi bỏ giấy tờ chứng minh nơi cư trú khi đăng ký nhận cha, mẹ, con)",
        "description": "Bãi bỏ giấy tờ cư trú khi đăng ký nhận cha, mẹ, con",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 21\b",
        "validity_status": "amended",
        "amended_by": "Khoản 6 Điều 11 Nghị định 104/2022/NĐ-CP (bãi bỏ nộp sổ hộ khẩu/sổ tạm trú khi xin cấp Giấy xác nhận tình trạng hôn nhân)",
        "description": "Bãi bỏ sổ hộ khẩu khi xin cấp giấy xác nhận tình trạng hôn nhân",
    },
    {
        "doc_number": "123/2015/NĐ-CP",
        "article_pattern": r"^Điều 22\b",
        "validity_status": "amended",
        "amended_by": "Khoản 7 Điều 11 Nghị định 104/2022/NĐ-CP (xác minh tình trạng hôn nhân qua Hệ thống thông tin giải quyết TTHC và CSDL Quốc gia về dân cư)",
        "description": "Xác minh tình trạng hôn nhân điện tử",
    },
    {
        "doc_number": "60/2014/QH13",
        "article_pattern": r"^Điều 69\b",
        "validity_status": "amended",
        "amended_by": "Điều 38 Luật Cư trú số 68/2020/QH14 (chính thức chấm dứt sử dụng Sổ hộ khẩu giấy từ ngày 01/01/2023)",
        "description": "Chấm dứt hiệu lực giai đoạn chuyển tiếp sổ hộ khẩu giấy",
    },

    # =========================================================================
    # 2. LĨNH VỰC LAO ĐỘNG & BẢO HIỂM
    # =========================================================================
    {
        "doc_number": "45/2019/QH14",
        "article_pattern": r"^Điều 219\b",
        "validity_status": "amended",
        "amended_by": "Luật Bảo hiểm xã hội số 41/2024/QH15 (cập nhật điều kiện hưởng lương hưu và chế độ bảo hiểm xã hội mới từ 01/07/2025)",
        "description": "Sửa đổi điều kiện nghỉ hưu và BHXH",
    },
    {
        "doc_number": "45/2019/QH14",
        "article_pattern": r"^Điều 169\b",
        "validity_status": "amended",
        "amended_by": "Nghị định 135/2020/NĐ-CP (quy định chi tiết lộ trình tăng tuổi nghỉ hưu từng năm và các trường hợp nghỉ hưu trước tuổi)",
        "description": "Lộ trình tuổi nghỉ hưu theo Nghị định 135/2020/NĐ-CP",
    },
    {
        "doc_number": "45/2019/QH14",
        "article_pattern": r"^Điều 91\b",
        "validity_status": "amended",
        "amended_by": "Nghị định 74/2024/NĐ-CP (quy định mức lương tối thiểu vùng mới nhất áp dụng từ ngày 01/07/2024)",
        "description": "Mức lương tối thiểu vùng cập nhật mới nhất",
    },
    {
        "doc_number": "45/2019/QH14",
        "article_pattern": r"^Điều 152\b",
        "validity_status": "amended",
        "amended_by": "Nghị định 70/2023/NĐ-CP (sửa đổi, bổ sung quy định về quản lý lao động người nước ngoài làm việc tại Việt Nam)",
        "description": "Quy định quản lý lao động nước ngoài",
    },
    {
        "doc_number": "70/2023/NĐ-CP",
        "article_pattern": r"^Điều 2\b",
        "validity_status": "repealed",
        "amended_by": None,
        "description": "Điều khoản bãi bỏ các mẫu biểu và quy định cũ của Nghị định 152/2020/NĐ-CP",
    },
    {
        "doc_number": "38/2013/QH13",
        "article_pattern": r"^Điều 52\b",
        "validity_status": "repealed",
        "amended_by": None,
        "description": "Quy định cũ về nộp sổ hộ khẩu khi thông báo tìm việc làm (đã bãi bỏ)",
    },

    # =========================================================================
    # 3. LĨNH VỰC ĐẤT ĐAI & NHÀ Ở (Hiệu lực sớm từ 01/08/2024 theo Luật số 43/2024/QH15)
    # =========================================================================
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 252\b",
        "validity_status": "amended",
        "amended_by": "Khoản 1 Điều 1 Luật số 43/2024/QH15 (cho phép Luật Đất đai 2024 có hiệu lực sớm từ ngày 01/08/2024 thay vì 01/01/2025)",
        "description": "Hiệu lực thi hành sớm của Luật Đất đai 2024",
    },
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 255\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 1 Luật số 43/2024/QH15 (hiệu lực quy định chuyển tiếp thu hồi đất áp dụng từ 01/08/2024)",
        "description": "Chuyển tiếp thu hồi đất",
    },
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 256\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 1 Luật số 43/2024/QH15 (hiệu lực quy định chuyển tiếp cấp Giấy chứng nhận từ 01/08/2024)",
        "description": "Chuyển tiếp cấp GCN quyền sử dụng đất",
    },
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 257\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 1 Luật số 43/2024/QH15 (cho phép bảng giá đất hiện hành tiếp tục áp dụng đến hết 31/12/2025)",
        "description": "Chuyển tiếp bảng giá đất",
    },
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 258\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 1 Luật số 43/2024/QH15 (chuyển tiếp thời hạn sử dụng đất từ 01/08/2024)",
        "description": "Chuyển tiếp thời hạn sử dụng đất",
    },
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 259\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 1 Luật số 43/2024/QH15 (chuyển tiếp xử lý tài sản công gắn liền với đất từ 01/08/2024)",
        "description": "Chuyển tiếp xử lý tài sản công",
    },
    {
        "doc_number": "31/2024/QH15",
        "article_pattern": r"^Điều 260\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 1 Luật số 43/2024/QH15 (hiệu lực các văn bản quy định chi tiết từ 01/08/2024)",
        "description": "Hiệu lực các nghị định quy định chi tiết",
    },
    {
        "doc_number": "27/2023/QH15",
        "article_pattern": r"^Điều 197\b",
        "validity_status": "amended",
        "amended_by": "Khoản 1 Điều 2 Luật số 43/2024/QH15 (Luật Nhà ở 2023 có hiệu lực thi hành từ ngày 01/08/2024 thay vì 01/01/2025)",
        "description": "Hiệu lực thi hành sớm Luật Nhà ở 2023",
    },
    {
        "doc_number": "27/2023/QH15",
        "article_pattern": r"^Điều 198\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 2 Luật số 43/2024/QH15 (quy định chuyển tiếp Luật Nhà ở áp dụng từ 01/08/2024)",
        "description": "Quy định chuyển tiếp Luật Nhà ở 2023",
    },
    {
        "doc_number": "29/2023/QH15",
        "article_pattern": r"^Điều 82\b",
        "validity_status": "amended",
        "amended_by": "Khoản 1 Điều 3 Luật số 43/2024/QH15 (Luật Kinh doanh bất động sản 2023 có hiệu lực thi hành từ ngày 01/08/2024)",
        "description": "Hiệu lực thi hành sớm Luật Kinh doanh BĐS 2023",
    },
    {
        "doc_number": "29/2023/QH15",
        "article_pattern": r"^Điều 83\b",
        "validity_status": "amended",
        "amended_by": "Khoản 2 Điều 3 Luật số 43/2024/QH15 (quy định chuyển tiếp Luật Kinh doanh BĐS áp dụng từ 01/08/2024)",
        "description": "Quy định chuyển tiếp Luật Kinh doanh BĐS 2023",
    },
    {
        "doc_number": "102/2024/NĐ-CP",
        "article_pattern": r"^Điều 104\b",
        "validity_status": "repealed",
        "amended_by": None,
        "description": "Bãi bỏ các Nghị định đất đai cũ (NĐ 43/2014, NĐ 01/2017, NĐ 148/2020)",
    },
]


def apply_validity_tags(verbose: bool = True) -> dict:
    """
    Gán metadata validity_status và amended_by cho các chunk phù hợp.
    """
    stats = {
        "rules_total": len(CURATED_VALIDITY_RULES),
        "rules_matched": 0,
        "chunks_updated": 0,
        "repealed_chunks": 0,
        "amended_chunks": 0,
    }

    for rule in CURATED_VALIDITY_RULES:
        doc_num = rule["doc_number"]
        art_regex = re.compile(rule["article_pattern"], re.IGNORECASE)
        status = rule["validity_status"]
        amended_by = rule["amended_by"]

        # Tìm các chunk của văn bản này
        chunks = DocumentChunk.objects.filter(
            legal_document__document_number__icontains=doc_num
        )

        matched_chunks = []
        for c in chunks:
            if art_regex.search(c.reference):
                matched_chunks.append(c)

        if matched_chunks:
            stats["rules_matched"] += 1

        for c in matched_chunks:
            meta = c.metadata or {}
            meta["validity_status"] = status
            if amended_by:
                meta["amended_by"] = amended_by
            elif "amended_by" in meta:
                del meta["amended_by"]

            c.metadata = meta
            c.save(update_fields=["metadata"])

            stats["chunks_updated"] += 1
            if status == "repealed":
                stats["repealed_chunks"] += 1
            else:
                stats["amended_chunks"] += 1

        if verbose:
            tag_name = "BÃI BỎ [repealed]" if status == "repealed" else "SỬA ĐỔI [amended]"
            print(f"- [{tag_name}] [{doc_num}] {rule['article_pattern']} -> Cập nhật {len(matched_chunks)} chunks ({rule['description']})")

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
