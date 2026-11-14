"""
Script chạy cào tự động hàng loạt dữ liệu trọng tâm:
1. Văn bản pháp luật then chốt từ vbpl.vn (Luật Đất đai 2024, Nghị định 101/2024, 102/2024, 103/2024, 123/2015...).
2. Thủ tục hành chính phổ biến từ dichvucong.gov.vn (Đăng ký kết hôn, Sổ đỏ, Khai sinh, Biến động đất đai...).
"""

import os
import sys
import json
import time

# Đảm bảo đường dẫn import
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from data.crawler_vbpl import VbplCrawler
from data.crawler_dvc import DichVuCongCrawler


# ==========================================
# DANH SÁCH VĂN BẢN PHÁP LUẬT THEN CHỐT (≥20)
# ==========================================
KEY_LAWS = [
    # ---------- HỘ TỊCH (6) ----------
    {"keyword": "Luật Hộ tịch 2014", "desc": "Luật Hộ tịch số 60/2014/QH13"},
    {"keyword": "123/2015/NĐ-CP", "desc": "Nghị định 123/2015/NĐ-CP hướng dẫn thi hành Luật Hộ tịch"},
    {"keyword": "87/2020/NĐ-CP", "desc": "Nghị định 87/2020/NĐ-CP về Cơ sở dữ liệu hộ tịch điện tử"},
    {"keyword": "Luật Hôn nhân và gia đình 2014", "desc": "Luật Hôn nhân và gia đình số 52/2014/QH13"},
    {"keyword": "Luật Nuôi con nuôi", "desc": "Luật Nuôi con nuôi số 52/2010/QH12"},
    {"keyword": "Luật Cư trú 2020", "desc": "Luật Cư trú số 68/2020/QH14"},

    # ---------- ĐẤT ĐAI (7) ----------
    {"keyword": "Luật Đất đai 2024", "desc": "Luật Đất đai số 31/2024/QH15"},
    {"keyword": "101/2024/NĐ-CP", "desc": "Nghị định 101/2024/NĐ-CP về điều tra, đăng ký đất đai, cấp Giấy chứng nhận"},
    {"keyword": "102/2024/NĐ-CP", "desc": "Nghị định 102/2024/NĐ-CP hướng dẫn thi hành Luật Đất đai"},
    {"keyword": "103/2024/NĐ-CP", "desc": "Nghị định 103/2024/NĐ-CP về tiền sử dụng đất, tiền thuê đất"},
    {"keyword": "88/2024/NĐ-CP", "desc": "Nghị định 88/2024/NĐ-CP về bồi thường, hỗ trợ, tái định cư khi thu hồi đất"},
    {"keyword": "Luật Kinh doanh bất động sản 2023", "desc": "Luật Kinh doanh bất động sản số 29/2023/QH15"},
    {"keyword": "Luật Nhà ở 2023", "desc": "Luật Nhà ở số 27/2023/QH15"},

    # ---------- LAO ĐỘNG (7) ----------
    {"keyword": "Bộ luật Lao động 2019", "desc": "Bộ luật Lao động số 45/2019/QH14"},
    {"keyword": "145/2020/NĐ-CP", "desc": "Nghị định 145/2020/NĐ-CP hướng dẫn điều kiện lao động và quan hệ lao động"},
    {"keyword": "74/2024/NĐ-CP", "desc": "Nghị định 74/2024/NĐ-CP quy định mức lương tối thiểu vùng"},
    {"keyword": "Luật Bảo hiểm xã hội 2024", "desc": "Luật Bảo hiểm xã hội số 41/2024/QH15"},
    {"keyword": "Luật Việc làm 2013", "desc": "Luật Việc làm số 38/2013/QH13 (bảo hiểm thất nghiệp)"},
    {"keyword": "Luật An toàn vệ sinh lao động", "desc": "Luật An toàn, vệ sinh lao động số 84/2015/QH13"},
    {"keyword": "70/2023/NĐ-CP", "desc": "Nghị định 70/2023/NĐ-CP về lao động nước ngoài làm việc tại Việt Nam"},
]
# Tổng: 20 văn bản — đạt mốc tối thiểu, có thể bổ sung thêm nếu cần dư ra

# ==========================================
# DANH SÁCH THỦ TỤC HÀNH CHÍNH THEN CHỐT (≥50)
# ==========================================
KEY_PROCEDURES = {
    "ho_tich": [
        "đăng ký khai sinh",
        "đăng ký khai sinh có yếu tố nước ngoài",
        "đăng ký kết hôn",
        "đăng ký kết hôn có yếu tố nước ngoài",
        "đăng ký khai tử",
        "đăng ký nhận cha, mẹ, con",
        "đăng ký giám hộ",
        "đăng ký chấm dứt giám hộ",
        "cải chính hộ tịch",
        "thay đổi, bổ sung thông tin hộ tịch",
        "xác định lại dân tộc",
        "đăng ký khai sinh kết hợp nhận cha, mẹ, con",
        "cấp bản sao trích lục hộ tịch",
        "ghi vào sổ hộ tịch việc thay đổi hộ tịch theo bản án",
        "đăng ký nuôi con nuôi trong nước",
        "đăng ký nuôi con nuôi có yếu tố nước ngoài",
        "đăng ký thường trú",
        "đăng ký tạm trú",
        "tách hộ khẩu",
    ],
    "dat_dai": [
        "cấp Giấy chứng nhận quyền sử dụng đất lần đầu",
        "cấp đổi Giấy chứng nhận quyền sử dụng đất",
        "cấp lại Giấy chứng nhận bị mất",
        "đăng ký biến động quyền sử dụng đất",
        "chuyển nhượng quyền sử dụng đất",
        "tặng cho quyền sử dụng đất",
        "thừa kế quyền sử dụng đất",
        "thế chấp quyền sử dụng đất",
        "xóa đăng ký thế chấp",
        "tách thửa đất",
        "hợp thửa đất",
        "chuyển mục đích sử dụng đất",
        "gia hạn sử dụng đất",
        "đăng ký đất đai lần đầu (chưa có giấy tờ)",
        "cấp Giấy chứng nhận quyền sở hữu nhà ở gắn liền với đất",
        "giải quyết tranh chấp đất đai (hòa giải cơ sở)",
        "đính chính Giấy chứng nhận đã cấp",
    ],
    "lao_dong": [
        "đăng ký nội quy lao động của doanh nghiệp",
        "báo cáo tình hình sử dụng lao động",
        "đăng ký hợp đồng lao động với người giúp việc gia đình",
        "chốt sổ bảo hiểm xã hội khi nghỉ việc",
        "hưởng trợ cấp thất nghiệp",
        "hưởng chế độ ốm đau (BHXH)",
        "hưởng chế độ thai sản (BHXH)",
        "hưởng chế độ tai nạn lao động, bệnh nghề nghiệp",
        "cấp giấy phép lao động cho người nước ngoài",
        "gia hạn giấy phép lao động cho người nước ngoài",
        "đăng ký thang lương, bảng lương",
        "giải quyết tranh chấp lao động cá nhân",
        "đăng ký thỏa ước lao động tập thể",
        "rút bảo hiểm xã hội một lần",
        "cấp lại sổ bảo hiểm xã hội bị mất",
    ],
}


def load_existing_json(filepath):
    """Đọc dữ liệu đã cào trước đó để không cào trùng và không mất dữ liệu cũ"""
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception as e:
            print(f"[!] Không đọc được file cũ {filepath}: {e}")
    return []


def crawl_laws():
    print("=" * 60)
    print("🚀 BẮT ĐẦU CÀO VĂN BẢN PHÁP LUẬT TỪ VBPL.VN")
    print("=" * 60)
    out_file = r"d:\box\doan\lawbot\data\raw\laws\crawled_laws.json"
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    
    # Nạp dữ liệu cũ để tránh cào lại
    results = load_existing_json(out_file)
    seen_nums = {doc.get("document_number", "").strip().lower() for doc in results if doc.get("document_number")}
    print(f"📦 Đã có sẵn {len(results)} văn bản trong cache.")

    crawler = VbplCrawler()

    for item in KEY_LAWS:
        kw = item["keyword"]
        # Kiểm tra nếu đã cào văn bản này rồi thì bỏ qua
        if any(kw.lower() in num for num in seen_nums):
            print(f"  ⏩ Đã có sẵn [{kw}], bỏ qua.")
            continue

        print(f"\n🔍 Đang tìm kiếm: {kw} ({item['desc']})...")
        try:
            docs, total = crawler.search_documents(keyword=kw, page=1, page_size=2)
            if not docs:
                print(f"  [x] Không tìm thấy kết quả cho {kw}")
                continue

            # Bỏ bản dịch tiếng Anh (ID "vbpqta_...", số hiệu "ND-CP"); ưu tiên kết quả đúng số hiệu tìm kiếm
            vi_docs = [d for d in docs if not str(d.get("id", "")).startswith("vbpqta")]
            if not vi_docs:
                print(f"  [x] Chỉ có bản dịch tiếng Anh cho {kw}, bỏ qua")
                continue
            target_doc = next((d for d in vi_docs if d.get("docNum") == kw), vi_docs[0])
            doc_id = target_doc["id"]
            title = target_doc.get("title", "")
            doc_num = target_doc.get("docNum", "")
            print(f"  -> Tìm thấy: [{doc_num}] {title[:70]}... (ID: {doc_id})")

            print(f"  -> Đang tải toàn văn chi tiết...")
            detail = crawler.get_document_detail(doc_id)
            if detail:
                results.append(detail)
                seen_nums.add(detail.get("document_number", "").strip().lower())
                print(f"     ✅ Hoàn tất! Số hiệu: {detail['document_number']} | Trạng thái: {detail['status']} | Độ dài: {len(detail['content'])} ký tự")
                
                # Lưu lũy tiến ngay lập tức (không sợ mất điện / rớt mạng)
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(results, f, ensure_ascii=False, indent=2)
        except Exception as err:
            print(f"  [!] Lỗi khi cào '{kw}': {err}. Đang tạm nghỉ 3s trước khi tiếp tục...")
            time.sleep(3)

        # Nghỉ an toàn 1.5s giữa các văn bản để không bao giờ bị rate limit
        time.sleep(1.5)

    print(f"\n🎉 Đã lưu tổng cộng {len(results)} văn bản luật vào: {out_file}")
    return results


def crawl_procedures():
    print("\n" + "=" * 60)
    print("🚀 BẮT ĐẦU CÀO THỦ TỤC HÀNH CHÍNH TỪ DICHVUCONG.GOV.VN")
    print("=" * 60)
    out_file = r"d:\box\doan\lawbot\data\raw\procedures\crawled_procedures.json"
    os.makedirs(os.path.dirname(out_file), exist_ok=True)

    # Nạp dữ liệu cũ để tránh cào lại
    results = load_existing_json(out_file)
    seen_ids = {it.get("id") for it in results if it.get("id")}
    seen_names = {it.get("name", "").strip().lower() for it in results if it.get("name")}
    print(f"📦 Đã có sẵn {len(results)} thủ tục trong cache.")

    crawler = DichVuCongCrawler()

    # Chuẩn hóa danh sách tìm kiếm (hỗ trợ cả dict phân nhóm lẫn list phẳng)
    tasks = []
    if isinstance(KEY_PROCEDURES, dict):
        for group, keywords in KEY_PROCEDURES.items():
            for kw in keywords:
                tasks.append((group, kw))
    else:
        for kw in KEY_PROCEDURES:
            tasks.append(("chung", kw))

    print(f"📋 Tổng số thủ tục mục tiêu: {len(tasks)}")

    for idx, (group, kw) in enumerate(tasks, start=1):
        clean_kw = kw.split('(')[0].strip()
        print(f"\n🔍 [{idx}/{len(tasks)}] [{group.upper()}] Tìm kiếm: '{kw}'...")

        try:
            items = crawler.search_procedures(keyword=clean_kw, limit=1)
            if not items:
                print(f"  [x] Không tìm thấy thủ tục cho '{clean_kw}'")
                continue

            for it in items:
                f_id = it.get("id")
                f_name = it.get("name", "").strip().lower()
                if not f_id or f_id in seen_ids or f_name in seen_names:
                    print(f"  ⏩ Đã có trong cache, bỏ qua: {it.get('name', '')[:60]}")
                    continue

                seen_ids.add(f_id)
                seen_names.add(f_name)

                name = it.get("name", "")
                code = it.get("codeNotation", "")
                print(f"  -> Đang tải chi tiết: [{code}] {name[:60]}... ({f_id})")
                detail = crawler.get_procedure_detail(f_id)
                if detail:
                    detail['category_group'] = group
                    results.append(detail)
                    print(f"     ✅ Hoàn tất! Lĩnh vực: {detail['category']} | Cơ quan: {detail['agency']} | Link: {detail['public_url']}")
                    
                    # Lưu lũy tiến ngay lập tức vào đĩa
                    with open(out_file, "w", encoding="utf-8") as f:
                        json.dump(results, f, ensure_ascii=False, indent=2)
                time.sleep(1.2)
        except Exception as err:
            print(f"  [!] Lỗi khi cào thủ tục '{kw}': {err}. Đang tạm nghỉ 3s...")
            time.sleep(3)

        # Nghỉ an toàn 1.2s giữa các từ khóa
        time.sleep(1.2)

    print(f"\n🎉 Đã lưu tổng cộng {len(results)} thủ tục hành chính vào: {out_file}")
    return results


if __name__ == "__main__":
    crawled_l = crawl_laws()
    crawled_p = crawl_procedures()
    print("\n" + "=" * 60)
    print(f"✅ TỔNG KẾT: Đang có sẵn {len(crawled_l)} văn bản luật và {len(crawled_p)} thủ tục hành chính.")
    print("=" * 60)
