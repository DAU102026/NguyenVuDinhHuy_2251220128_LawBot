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

    # Đơn vị thời hạn trong API (executionMethods.processingTimeUnit, cases.processingDay.type)
    TIME_UNITS = {
        "WORKING_DAY": "ngày làm việc", "DAY": "ngày", "HOUR": "giờ", "WORKING_HOUR": "giờ làm việc",
        "WEEK": "tuần", "MONTH": "tháng", "YEAR": "năm",
    }
    METHODS = {"DIRECT": "Trực tiếp", "ONLINE": "Trực tuyến", "POSTAL": "Dịch vụ bưu chính"}

    @staticmethod
    def _text(value):
        """Bỏ thẻ HTML (một số trường mô tả trả về HTML) và gộp khoảng trắng thừa trong từng dòng."""
        value = str(value or "").strip()
        if "<" in value and ">" in value:
            value = BeautifulSoup(value, "html.parser").get_text("\n", strip=True)
        lines = [" ".join(line.split()) for line in value.splitlines()]
        return "\n".join(line for line in lines if line)

    def _duration(self, qty, unit):
        """"10 ngày làm việc"; đơn vị "OTHER"/không rõ trả về rỗng (không tự điền giá trị giữ chỗ)."""
        unit_text = self.TIME_UNITS.get(unit)
        if not qty or not unit_text:
            return ""
        qty = int(qty) if float(qty).is_integer() else qty
        return f"{qty} {unit_text}"

    def _parse_detail(self, raw, formality_id):
        """
        Chuẩn hóa chi tiết TTHC theo cấu trúc API hiện tại của Cổng DVC (kiểm tra 11/2026):
        - Thành phần hồ sơ nằm trong executionCases[].profileComponents (profileComponents gốc nay rỗng).
        - Thời hạn: cases[].processingDay (theo từng trường hợp), dự phòng executionMethods[].processingTime.
        - Phí, lệ phí: executionMethods[].fees (theo hình thức nộp).
        - Cơ quan thực hiện: unitGroupsExecuting / departmentsExecuting / executingAgencies.
          departmentPromulgateName là cơ quan CÔNG BỐ thủ tục (ví dụ Bộ Tư pháp), không phải nơi nộp hồ sơ.
        Trường không có dữ liệu để trống, không điền "Theo quy định".
        """
        t = self._text

        # 1. Trình tự thực hiện
        steps_list = []
        for s in raw.get("executionSteps") or []:
            desc, name = t(s.get("description")), t(s.get("name"))
            if desc or name:
                steps_list.append({"title": name, "description": desc or name})
        steps_text = "\n\n".join(
            f"{s['title']}: {s['description']}" if s["title"] and s["title"] != s["description"] else s["description"]
            for s in steps_list)

        # 2. Thành phần hồ sơ (theo từng trường hợp; tên nhóm như "* Giấy tờ phải nộp:" giữ làm dòng tiêu đề)
        required_docs, doc_lines = [], []
        groups = raw.get("executionCases") or []
        if not groups and raw.get("profileComponents"):
            groups = [{"name": "", "profileComponents": raw.get("profileComponents")}]
        for g in groups:
            if t(g.get("name")):
                doc_lines.append(t(g.get("name")))
            for comp in g.get("profileComponents") or []:
                c_name = t(comp.get("name"))
                if not c_name:
                    continue
                orig, copy = comp.get("originalQty") or 0, comp.get("copyQty") or 0
                qty_text = ", ".join(f"{n} {k}" for k, n in (("bản chính", orig), ("bản sao", copy)) if n)
                item = {"name": c_name.lstrip("-+•* ").strip() or c_name}
                if qty_text:
                    item["type"] = qty_text
                required_docs.append(item)
                line = c_name if c_name[:1] in "-*+•" else f"- {c_name}"
                doc_lines.append(f"{line} ({qty_text})" if qty_text else line)
        components_text = "\n".join(doc_lines)

        # 3. Thời hạn giải quyết
        times = []
        cases = raw.get("cases") or []
        for c in cases:
            day = c.get("processingDay") or {}
            d = self._duration(day.get("qty"), day.get("type"))
            if d:
                label = t(c.get("name"))
                times.append(f"{label}: {d}" if len(cases) > 1 and label else d)
        if not times:
            seen = {}
            for m in raw.get("executionMethods") or []:
                d = self._duration(m.get("processingTime"), m.get("processingTimeUnit"))
                text = " — ".join(x for x in (d, t(m.get("description"))) if x)
                if text:
                    seen.setdefault(text, []).append(self.METHODS.get(m.get("submissionMethod"), ""))
            times = [v if len(seen) == 1 else f"{', '.join(dict.fromkeys(x for x in ms if x))}: {v}"
                     for v, ms in seen.items()]
        time_text = "\n".join(dict.fromkeys(times))

        # 4. Phí, lệ phí (gộp các hình thức nộp có cùng mức)
        fee_groups = {}
        for m in raw.get("executionMethods") or []:
            for f in m.get("fees") or []:
                value, desc = f.get("value") or 0, t(f.get("description"))
                amount = f"{int(value):,}".replace(",", ".") + " đồng" if value else ""
                key = "; ".join(x for x in (amount, desc) if x) or "Không thu phí, lệ phí"
                fee_groups.setdefault(key, []).append(self.METHODS.get(m.get("submissionMethod"), ""))
        fee_text = "\n".join(
            k if len(fee_groups) == 1 else f"{', '.join(dict.fromkeys(x for x in ms if x))}: {k}"
            for k, ms in fee_groups.items())

        # 5. Căn cứ pháp lý
        legal = [(t(lb.get("code")), t(lb.get("name"))) for lb in raw.get("legalBasisesDetails") or []]
        legal = [(c, n) for c, n in legal if c or n]
        legal_basis_text = "\n".join(f"{c} - {n}".strip(" -") for c, n in legal)

        # 6. Cơ quan thực hiện và cấp thực hiện
        agencies = [t(u.get("name")) for u in raw.get("unitGroupsExecuting") or []]
        agencies += [t(u.get("name")) for u in raw.get("departmentsExecuting") or []]
        agencies.append(t(raw.get("executingAgencies")))
        agency = "; ".join(dict.fromkeys(a for a in agencies if a))
        levels = [lv for flag, lv in (("isMinistry", "Cấp Trung ương"), ("isProvince", "Cấp Tỉnh"), ("isWard", "Cấp Xã"))
                  if raw.get(flag)]

        cats = raw.get("categoriesDetails") or []
        category = cats[0].get("name") if cats else (raw.get("category") or "Khác")

        return {
            "id": formality_id,
            "procedure_code": raw.get("codeNotation") or raw.get("code") or "",
            "name": t(raw.get("name")),
            "category": category,
            "agency": agency,
            "time_limit": time_text,
            "fee": fee_text,
            "steps": steps_text,
            "steps_list": steps_list,
            "required_documents": components_text,
            "required_docs": required_docs,
            "legal_basis": legal_basis_text,
            "legal_basis_codes": [c for c, _ in legal if c],
            "requirements": t(raw.get("requirementsAndConditions")),
            "level": ", ".join(levels),
            "results": [t(r.get("name")) for r in raw.get("resultsDetails") or [] if t(r.get("name"))],
            "subjects": [t(s.get("name")) for s in raw.get("subjectTypesDetails") or [] if t(s.get("name"))],
            "receiving_address": t(raw.get("dossierReceivingAddresses")),
            "promulgated_by": t(raw.get("departmentPromulgateName")),
            "is_local": raw.get("type") == "SPECIFIC",      # thủ tục riêng do một địa phương công bố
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
