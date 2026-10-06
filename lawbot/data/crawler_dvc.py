"""
Crawler thủ tục hành chính từ Cổng Dịch vụ công Quốc gia (dichvucong.gov.vn).
Thu thập: Tên thủ tục, mã số, trình tự thực hiện, thành phần hồ sơ, phí/lệ phí, cơ quan giải quyết, căn cứ pháp lý và link chuyển hướng.
"""

import os
import json
import time
import requests
from bs4 import BeautifulSoup


class DichVuCongCrawler:
    BASE_URL = "https://dichvucong.gov.vn"
    API_SEARCH = "https://dichvucong.gov.vn/api/v1/submitting/formality/list-all-public-formality-by-citizen"
    API_DETAIL = "https://dichvucong.gov.vn/api/v1/configuring/formality/get-formality-by-citizen"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36',
            'Accept': 'application/json;odata=verbose',
            'Accept-Language': 'vi-VN,vi;q=0.9,en;q=0.8',
            'Origin': 'https://dichvucong.gov.vn',
            'Referer': 'https://dichvucong.gov.vn/tra-cuu-thu-tuc',
            'Content-Type': 'application/json; charset=UTF-8',
        })
        self._init_session()

    def _init_session(self):
        """Khởi tạo session để lấy cookies vượt WAF"""
        try:
            r = self.session.get(self.BASE_URL, timeout=15)
            r.raise_for_status()
        except Exception as e:
            print(f"[!] Lỗi khởi tạo session DVC: {e}")

    def search_procedures(self, keyword="", limit=10, last_id=""):
        """
        Tìm kiếm danh sách thủ tục hành chính theo từ khóa.
        """
        payload = {
            "limit": limit,
            "lastId": last_id,
            "q": keyword,
            "categoryId": "",
            "departmentCode": ""
        }
        try:
            resp = self.session.post(self.API_SEARCH, json=payload, timeout=20)
            if resp.status_code == 201:
                data = resp.json()
                if data.get("code") == "OK":
                    return data.get("data", {}).get("items", [])
            print(f"[!] API Search trả về status {resp.status_code}: {resp.text[:200]}")
            return []
        except Exception as e:
            print(f"[!] Lỗi khi tìm kiếm thủ tục '{keyword}': {e}")
            return []

    def get_procedure_detail(self, formality_id):
        """
        Lấy thông tin chi tiết đầy đủ của một thủ tục hành chính.
        """
        payload = {"id": formality_id}
        try:
            resp = self.session.post(self.API_DETAIL, json=payload, timeout=20)
            if resp.status_code == 201:
                data = resp.json()
                if data.get("code") == "OK":
                    raw = data.get("data", {})
                    return self._parse_detail(raw, formality_id)
            print(f"[!] API Detail trả về status {resp.status_code}: {resp.text[:200]}")
            return None
        except Exception as e:
            print(f"[!] Lỗi khi lấy chi tiết thủ tục {formality_id}: {e}")
            return None

    def _parse_detail(self, raw, formality_id):
        """Trích xuất và chuẩn hóa các trường dữ liệu quan trọng"""
        # 1. Trình tự thực hiện
        steps = []
        for s in raw.get("executionSteps", []):
            desc = s.get("description", "").strip()
            name = s.get("name", "").strip()
            if desc:
                steps.append(f"{name}: {desc}" if name else desc)
        steps_text = "\n\n".join(steps)

        # 2. Thành phần hồ sơ
        components = []
        for comp in raw.get("profileComponents", []):
            c_name = comp.get("name", "").strip()
            quantity = comp.get("quantity", "")
            if c_name:
                components.append(f"- {c_name} (Số lượng: {quantity})" if quantity else f"- {c_name}")
        components_text = "\n".join(components)

        # 3. Phí và lệ phí
        fees = []
        for f in raw.get("fees", []):
            f_name = f.get("name", "").strip()
            amount = f.get("fee", "")
            unit = f.get("unit", "")
            if f_name or amount:
                fees.append(f"{f_name}: {amount} {unit}".strip())
        fees_text = "; ".join(fees) if fees else "Miễn phí (hoặc theo quy định địa phương)"

        # 4. Căn cứ pháp lý
        legal_basises = []
        for lb in raw.get("legalBasisesDetails", []):
            code = lb.get("code", "").strip()
            lb_name = lb.get("name", "").strip()
            if code or lb_name:
                legal_basises.append(f"{code} - {lb_name}".strip(" -"))
        legal_basis_text = "\n".join(legal_basises)

        # 5. Cơ quan giải quyết
        agency = raw.get("departmentPromulgateName") or raw.get("departmentPromulgate") or ""

        # 6. Lĩnh vực
        cats = raw.get("categoriesDetails", [])
        category = cats[0].get("name") if cats else (raw.get("category") or "Khác")

        return {
            "id": formality_id,
            "procedure_code": raw.get("codeNotation") or raw.get("code") or "",
            "name": raw.get("name", "").strip(),
            "category": category,
            "agency": agency,
            "time_limit": raw.get("timeLimit") or "Theo quy định",
            "fee": fees_text,
            "steps": steps_text,
            "required_documents": components_text,
            "legal_basis": legal_basis_text,
            "requirements": raw.get("requirementsAndConditions", "").strip(),
            "public_url": f"https://dichvucong.gov.vn/thu-tuc-hanh-chinh/{formality_id}",
            "submit_url": f"https://dichvucong.gov.vn/nop-ho-so?formalityId={formality_id}",
        }


if __name__ == "__main__":
    crawler = DichVuCongCrawler()
    print(">>> Đang tìm kiếm thử nghiệm thủ tục 'đăng ký kết hôn'...")
    items = crawler.search_procedures(keyword="đăng ký kết hôn", limit=2)
    print(f"Tìm thấy {len(items)} kết quả.")

    results = []
    for item in items:
        f_id = item["id"]
        print(f"\n--- Lấy chi tiết: {item.get('name')} ({f_id}) ---")
        detail = crawler.get_procedure_detail(f_id)
        if detail:
            results.append(detail)
            print(f"  Mã: {detail['procedure_code']}")
            print(f"  Cơ quan: {detail['agency']}")
            print(f"  Phí: {detail['fee']}")
            print(f"  Trình tự (preview): {detail['steps'][:120]}...")
            print(f"  Căn cứ pháp lý: {len(detail['legal_basis'].splitlines())} văn bản")
            print(f"  Link DVC: {detail['public_url']}")
        time.sleep(1)

    # Lưu mẫu ra file json
    out_dir = r"d:\box\doan\lawbot\data\raw\procedures"
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "sample_crawled_dvc.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n✅ Đã lưu kết quả mẫu vào: {out_file}")
