"""
Crawler văn bản pháp luật từ Cơ sở dữ liệu quốc gia về pháp luật (vbpl.vn).
Thu thập: Số hiệu, tên văn bản, ngày ban hành, ngày có hiệu lực, trạng thái hiệu lực (Còn hiệu lực, Hết hiệu lực một phần...), toàn văn HTML và liên kết văn bản hợp nhất.
"""

import os
import re
import json
import time
import requests
from bs4 import BeautifulSoup


class VbplCrawler:
    BASE_URL = "https://vbpl.vn/van-ban/trung-uong"
    ACTION_SEARCH = "c529d164f28418e5898a834422629e64c6816af1"
    ACTION_DETAIL = "0fb12b3561faa05adec51a82efb3e4f4f427f07b"

    def __init__(self):
        self.session = requests.Session()
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/x-component',
            'Content-Type': 'application/json',
        }

    def search_documents(self, keyword="", page=1, page_size=10):
        """
        Tìm kiếm danh sách văn bản luật theo từ khóa trên vbpl.vn
        """
        headers = {**self.headers, 'Next-Action': self.ACTION_SEARCH}
        payload = [{
            "keyword": keyword if keyword else None,
            "pageNumber": page,
            "pageSize": page_size,
            "score": bool(keyword),
            "sortBy": "issueDate" if not keyword else None,
            "sortDirection": "desc" if not keyword else None
        }]

        try:
            resp = self.session.post(self.BASE_URL, headers=headers, json=payload, timeout=25)
            resp.encoding = 'utf-8'
            if resp.status_code == 200:
                for line in resp.text.splitlines():
                    if line.startswith("1:"):
                        data = json.loads(line[2:])
                        return data.get("items", []), data.get("total", 0)
            print(f"[!] API Search vbpl.vn trả về status {resp.status_code}")
            return [], 0
        except Exception as e:
            print(f"[!] Lỗi khi tìm kiếm văn bản vbpl.vn '{keyword}': {e}")
            return [], 0

    def get_document_detail(self, doc_id):
        """
        Lấy chi tiết văn bản (toàn văn, trạng thái hiệu lực, ngày ban hành...)
        """
        headers = {**self.headers, 'Next-Action': self.ACTION_DETAIL}
        payload = [doc_id]

        try:
            resp = self.session.post(self.BASE_URL, headers=headers, json=payload, timeout=30)
            resp.encoding = 'utf-8'
            if resp.status_code != 200:
                print(f"[!] API Detail vbpl.vn trả về status {resp.status_code}")
                return None

            # Bóc tách response RSC flight stream
            # 1. Tìm JSON metadata ở dòng `1:{...}`
            doc_meta = {}
            m = re.search(r'1:(\{.*\})', resp.text)
            if m:
                try:
                    doc_meta = json.loads(m.group(1))
                except Exception as ex:
                    print(f"[!] Lỗi parse JSON meta: {ex}")

            # 2. Bóc tách nội dung HTML
            # Nội dung HTML thường nằm trong phần flight data trước `1:{...}`
            html_content = ""
            html_match = re.search(r'(<html.*</html>|<body.*</body>|<table.*</table>|<div.*</div>)', resp.text, re.DOTALL | re.IGNORECASE)
            if html_match:
                html_content = html_match.group(0)

            # Chuyển HTML thành text sạch (plain text)
            plain_text = ""
            if html_content:
                soup = BeautifulSoup(html_content, "html.parser")
                # Xóa script/style nếu có
                for tag in soup(["script", "style"]):
                    tag.decompose()
                plain_text = soup.get_text(separator="\n", strip=True)

            eff_status = doc_meta.get("effStatus", {})
            status_name = eff_status.get("name") if isinstance(eff_status, dict) else str(eff_status)

            return {
                "id": doc_id,
                "document_number": doc_meta.get("docNum") or "",
                "title": doc_meta.get("title") or "",
                "document_type": (doc_meta.get("docType") or {}).get("name") or "Văn bản",
                "issue_date": (doc_meta.get("issueDate") or "")[:10],
                "effective_date": (doc_meta.get("effFrom") or "")[:10],
                "status": status_name or "Còn hiệu lực",
                "is_consolidated": doc_meta.get("isConsolidatedDocument", False),
                "has_partial_expire": "một phần" in (status_name or "").lower(),
                "source_url": f"https://vbpl.vn/van-ban/trung-uong/{doc_id}",
                "content": plain_text if plain_text else doc_meta.get("title", ""),
                "attachments": doc_meta.get("documentRelatedList", []),
            }
        except Exception as e:
            print(f"[!] Lỗi khi lấy chi tiết văn bản {doc_id}: {e}")
            return None


if __name__ == "__main__":
    crawler = VbplCrawler()
    print(">>> Đang tìm kiếm thử nghiệm văn bản 'Luật Đất đai' trên vbpl.vn...")
    items, total = crawler.search_documents(keyword="Luật Đất đai", page=1, page_size=2)
    print(f"Tổng số văn bản tìm thấy: {total}. Lấy thử {len(items)} văn bản:")

    results = []
    for item in items:
        doc_id = item["id"]
        doc_title = item.get("title")
        print(f"\n--- Đang tải: {doc_title} ({doc_id}) ---")
        detail = crawler.get_document_detail(doc_id)
        if detail:
            results.append(detail)
            print(f"  Số hiệu: {detail['document_number']}")
            print(f"  Loại: {detail['document_type']}")
            print(f"  Ngày ban hành: {detail['issue_date']}")
            print(f"  Hiệu lực: {detail['status']}")
            print(f"  Độ dài văn bản: {len(detail['content'])} ký tự")
            print(f"  URL: {detail['source_url']}")
        time.sleep(1)

    # Lưu kết quả mẫu ra file json
    out_dir = r"d:\box\doan\lawbot\data\raw\laws"
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "sample_crawled_vbpl.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n✅ Đã lưu kết quả mẫu vào: {out_file}")
