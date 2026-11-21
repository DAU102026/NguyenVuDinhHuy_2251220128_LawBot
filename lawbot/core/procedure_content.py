"""
Chuẩn hóa dữ liệu thủ tục hành chính do quản trị viên nhập (API 18 tạo mới, API 19 chỉnh sửa).

Mỗi TTHC lưu song song hai dạng cho cùng nội dung:
- Dạng cấu trúc để hiển thị (API 12): bảng ProcedureStep và trường JSON required_docs.
- Dạng văn bản để cắt chunk cho RAG (core.chunking.chunk_procedure): trường steps và required_documents.
Các hàm dưới đây sinh dạng văn bản từ dạng cấu trúc để hai dạng luôn khớp nhau.
"""

import re
from typing import Any, Optional

_STEP_PREFIX = re.compile(r'^\s*(?:Bước\s*\d+\s*[:.)\-–]?\s*|\d+\s*[.)]\s*)', re.IGNORECASE)
STEP_TITLE_MAX = 80


class ProcedureInputError(ValueError):
    """Dữ liệu TTHC gửi lên không đúng định dạng (trả 400)."""


def _short_title(text: str) -> str:
    text = ' '.join(text.split())
    if len(text) <= STEP_TITLE_MAX:
        return text
    cut = text[:STEP_TITLE_MAX].rsplit(' ', 1)[0]
    return cut + '…'


def parse_steps(value: Any) -> list[dict]:
    """
    Nhận các bước thực hiện ở một trong hai dạng:
    - Chuỗi văn bản (Bảng 3.3): mỗi dòng khác rỗng là một bước, tiền tố "Bước N:" được bỏ.
    - Danh sách: phần tử là chuỗi hoặc {"title", "description", "note"}.
    Trả về danh sách {"title", "description", "note"} theo đúng thứ tự.
    """
    if isinstance(value, str):
        items: list = [line for line in value.splitlines() if line.strip()]
    elif isinstance(value, list):
        items = value
    else:
        raise ProcedureInputError('"steps" phải là chuỗi văn bản hoặc danh sách các bước.')

    steps = []
    for idx, item in enumerate(items, 1):
        if isinstance(item, str):
            description = _STEP_PREFIX.sub('', item).strip()
            title, note = _short_title(description), ''
        elif isinstance(item, dict):
            title = str(item.get('title') or '').strip()
            description = str(item.get('description') or '').strip()
            note = str(item.get('note') or '').strip()
            if not title:
                title = _short_title(description)
        else:
            raise ProcedureInputError(f'Bước {idx} không hợp lệ: cần chuỗi hoặc đối tượng có "title".')
        if not title:
            raise ProcedureInputError(f'Bước {idx} đang trống.')
        steps.append({'title': title[:500], 'description': description, 'note': note})
    return steps


def steps_to_text(steps: list[dict]) -> str:
    return '\n'.join(
        f"Bước {i}: {s['description'] or s['title']}" for i, s in enumerate(steps, 1)
    )


def parse_required_docs(value: Any) -> list[dict]:
    """Danh sách giấy tờ: phần tử là chuỗi hoặc {"name", "type", "quantity"}."""
    if not isinstance(value, list):
        raise ProcedureInputError('"required_docs" phải là danh sách giấy tờ.')
    docs = []
    for idx, item in enumerate(value, 1):
        if isinstance(item, str):
            item = {'name': item}
        if not isinstance(item, dict) or not str(item.get('name') or '').strip():
            raise ProcedureInputError(f'Giấy tờ thứ {idx} thiếu "name".')
        doc = {'name': str(item['name']).strip()}
        if item.get('type'):
            doc['type'] = str(item['type']).strip()
        if item.get('quantity') is not None:
            try:
                doc['quantity'] = int(item['quantity'])
            except (TypeError, ValueError):
                raise ProcedureInputError(f'Giấy tờ thứ {idx}: "quantity" phải là số nguyên.')
        docs.append(doc)
    return docs


def required_docs_to_text(docs: list[dict]) -> str:
    return '\n'.join(
        f"- {d['name']} ({d['type']})" if d.get('type') else f"- {d['name']}" for d in docs
    )


# Trường văn bản ngắn và độ dài tối đa theo model Procedure
TEXT_LIMITS = {'name': 500, 'fee': 20000, 'processing_time': 20000, 'level': 200, 'category': 100, 'procedure_code': 100}


def clean_text(data: dict, key: str, default: Optional[str] = None) -> Optional[str]:
    """Lấy một trường văn bản, kiểm tra kiểu và độ dài."""
    if key not in data:
        return default
    value = data[key]
    if value is None:
        value = ''
    if not isinstance(value, (str, int, float)):
        raise ProcedureInputError(f'"{key}" phải là chuỗi văn bản.')
    value = str(value).strip()
    limit = TEXT_LIMITS.get(key)
    if limit and len(value) > limit:
        raise ProcedureInputError(f'"{key}" dài tối đa {limit} ký tự.')
    return value
