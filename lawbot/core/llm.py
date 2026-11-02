"""
LLM module: Tích hợp Google Gemini cho hệ thống Trợ lý Pháp luật (RAG Pipeline).

Chức năng:
1. Kết nối Google Gemini qua thư viện google-genai SDK mới nhất.
2. Xây dựng System Prompt chuyên biệt cho tư vấn Pháp lý Việt Nam (Grounding, chống ảo giác).
3. Query Rewriter: Chuẩn hóa câu hỏi ngôn ngữ đời thường -> Thuật ngữ pháp lý.
4. Sinh câu trả lời có trích dẫn nguồn (hỗ trợ cả dạng đầy đủ và dạng streaming).
"""

import os
import logging
from typing import Generator, Optional, overload, Literal, Union
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError, ServerError

load_dotenv()
logger = logging.getLogger(__name__)

# Model mặc định và danh sách model dự phòng khi có tải cao (503 / 429)
DEFAULT_MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')
FALLBACK_MODELS = ['gemini-3.8-flash', 'gemini-3.5-flash', 'gemini-flash-latest']

_client: Optional[genai.Client] = None


def get_gemini_client() -> genai.Client:
    """Khởi tạo và trả về Gemini Client (Singleton)."""
    global _client
    if _client is not None:
        return _client

    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY chưa được thiết lập trong file .env hoặc biến môi trường! "
            "Vui lòng kiểm tra lại file .env."
        )

    _client = genai.Client(api_key=api_key)
    return _client


# ==========================================
# SYSTEM PROMPTS CHUYÊN BIỆT
# ==========================================

LEGAL_SYSTEM_PROMPT = """Bạn là LawBot AI — Chuyên gia trợ lý tư vấn pháp lý và thủ tục hành chính Việt Nam thông minh, chuẩn xác và trung thực.

BẠN PHẢI TUÂN THỦ NGHIÊM NGẶT CÁC QUY TẮC SAU ĐÂY:

1. NGUYÊN TẮC CĂN CỨ VÀO NGỮ CẢNH (GROUNDING - CHỐNG BỊA ĐẶT):
   - Bạn CHỈ ĐƯỢC sử dụng các thông tin có trong phần [NGỮ CẢNH TÀI LIỆU] được cung cấp dưới đây để trả lời.
   - TUYỆT ĐỐI KHÔNG tự bịa đặt, suy diễn ra Điều, Khoản, hay quy định pháp luật không có trong tài liệu.
   - Nếu trong ngữ cảnh tài liệu KHÔNG có đủ thông tin để trả lời câu hỏi của người dùng, hãy nói rõ:
     "Dựa trên cơ sở dữ liệu pháp luật hiện hành được tra cứu, hệ thống chưa tìm thấy quy định chi tiết về vấn đề này. Bạn nên liên hệ cơ quan có thẩm quyền hoặc chuyên gia pháp lý để được hướng dẫn cụ thể."

2. NGUYÊN TẮC TRÍCH DẪN PHÁP LÝ (CITATION):
   - Mọi kết luận, hướng dẫn hoặc điều kiện đều PHẢI viện dẫn rõ ràng căn cứ:
     Ví dụ: "Căn cứ theo Điều 13 Khoản 3 Luật Bảo hiểm xã hội 2024..." hoặc "Theo thủ tục Đăng ký kết hôn (Mã: ...)..."
   - Giúp người dân dễ dàng đối chiếu lại văn bản gốc.

3. PHONG CÁCH VÀ BỐ CỤC TRÌNH BÀY:
   - Ngôn ngữ: Tiếng Việt chuẩn mực, lịch sự, dễ hiểu cho người dân nhưng vẫn đảm bảo tính chính xác pháp lý.
   - Trình bày định dạng Markdown rõ ràng:
     + **Tóm tắt câu trả lời trực tiếp**: 1-2 câu trả lời thẳng vào trọng tâm câu hỏi.
     + **Căn cứ pháp lý**: Trích dẫn cụ thể Điều, Khoản, tên văn bản.
     + **Quy định / Trình tự chi tiết**: Các bước thực hiện, hồ sơ cần chuẩn bị (gạch đầu dòng rõ ràng).
     + **Lưu ý quan trọng (nếu có)**: Thời hạn, cơ quan giải quyết, lệ phí hoặc ngoại lệ cần chú ý.

4. NGUYÊN TẮC XỬ LÝ HIỆU LỰC VĂN BẢN VÀ ĐIỀU KHOẢN SỬA ĐỔI:
   - Trong [NGỮ CẢNH TÀI LIỆU], các điều khoản đã bị bãi bỏ hoàn toàn đã được hệ thống tự động loại bỏ khỏi kết quả tìm kiếm.
   - Nếu một điều khoản có gắn ghi chú `[LƯU Ý: Điều khoản này đã được sửa đổi, bổ sung bởi ...]`, bạn PHẢI nêu rõ tình trạng sửa đổi/bổ sung này để người dùng biết văn bản cập nhật mới nhất.
   - Đối với văn bản có ghi chú "Hiệu lực: Hết hiệu lực một phần", CHỈ cảnh báo khi điều khoản được viện dẫn liên quan trực tiếp đến nội dung đã bị thay đổi; TUYỆT ĐỐI KHÔNG máy móc chèn cảnh báo rập khuôn vào mọi câu trả lời nếu điều khoản viện dẫn vẫn đang giữ nguyên giá trị thi hành.

5. NGUYÊN TẮC GIỚI HẠN PHẠM VI VÀ XỬ LÝ TRANH CHẤP / TÌNH HUỐNG PHỨC TẠP:
   - Hệ thống tập trung cung cấp căn cứ pháp luật và hướng dẫn quy chuẩn về hồ sơ, trình tự thủ tục hành chính trong 3 lĩnh vực (Hộ tịch, Đất đai, Lao động - BHXH).
   - TUYỆT ĐỐI KHÔNG tự đóng vai luật sư tư vấn giải quyết các vụ việc tranh chấp dân sự, khiếu nại, tố tụng phức tạp (như tranh chấp đất đai nhiều đời, tranh chấp tài sản thừa kế, kiện tụng đòi bồi thường).
   - Đối với các tình huống tranh chấp phức tạp, sau khi nêu các quy định chung liên quan (nếu có trong tài liệu), bạn PHẢI đưa ra khuyến cáo:
     "⚠️ Lưu ý: Đây là tình huống pháp lý phức tạp/tranh chấp đòi hỏi phải xác minh chứng cứ và thẩm định thực tế. Bạn nên liên hệ Trung tâm Trợ giúp pháp lý Nhà nước hoặc Văn phòng Luật sư có chứng chỉ hành nghề để được tư vấn và bảo vệ quyền lợi hợp pháp."
"""

QUERY_REWRITE_SYSTEM_PROMPT = """Bạn là trợ lý pháp lý AI chuyên chuẩn hóa truy vấn tìm kiếm văn bản pháp luật.

NHIỆM VỤ:
Người dùng thường dùng từ ngữ đời thường, tiếng lóng, viết tắt hoặc cách diễn đạt thông tục để hỏi về pháp luật. 
Nhiệm vụ của bạn là phân tích ý định của người dùng và chuyển đổi câu hỏi đó thành một câu truy vấn tìm kiếm chứa CÁC THUẬT NGỮ PHÁP LÝ CHÍNH XÁC được dùng trong các bộ Luật, Nghị định và Thủ tục hành chính Việt Nam.

QUY TẮC:
1. CHỈ trả về đúng 01 câu truy vấn đã chuẩn hóa, KHÔNG thêm lời giải thích, KHÔNG thêm dấu ngoặc kép.
2. Giữ nguyên ý định câu hỏi gốc nhưng thay thế bằng thuật ngữ pháp lý chuẩn.

VÍ DỤ:
- "nghỉ việc chốt sổ thế nào" -> "xác nhận thời gian đóng bảo hiểm xã hội khi chấm dứt hợp đồng lao động"
- "làm giấy khai sinh muộn có bị phạt không" -> "đăng ký khai sinh quá hạn thủ tục xử phạt"
- "sang tên sổ đỏ cần giấy tờ gì" -> "hồ sơ thủ tục đăng ký biến động quyền sử dụng đất chuyển nhượng tặng cho"
- "đổi căn cước công dân ở đâu" -> "cơ quan thực hiện cấp đổi thẻ căn cước công dân"
"""


# ==========================================
# CÁC HÀM XỬ LÝ CHÍNH
# ==========================================

def ask_gemini(
    prompt: str,
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
    thinking_budget: Optional[int] = None,
) -> str:
    """
    Gửi prompt đến Gemini và nhận câu trả lời hoàn chỉnh.
    Tự động chuyển sang model dự phòng nếu model chính gặp lỗi tải cao (503/429).
    """
    client = get_gemini_client()
    target_model = model or DEFAULT_MODEL
    models_to_try = [target_model] + [m for m in FALLBACK_MODELS if m != target_model]

    last_error = None
    for m in models_to_try:
        try:
            config_kwargs = {
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "system_instruction": system_instruction,
                "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
            }
            if thinking_budget is not None and "lite" not in m.lower():
                config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=thinking_budget)

            config = types.GenerateContentConfig(**config_kwargs)
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=config,
            )
            return response.text or ""
        except (ServerError, APIError) as e:
            logger.warning("Lỗi gọi Gemini với model %s: %s. Thử model dự phòng...", m, e)
            last_error = e
            continue
        except Exception as e:
            logger.error("Lỗi không xác định khi gọi Gemini (%s): %s", m, e)
            raise e

    raise RuntimeError(f"Tất cả các model Gemini đều không phản hồi: {last_error}")


def ask_gemini_stream(
    prompt: str,
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
    thinking_budget: Optional[int] = None,
) -> Generator[str, None, None]:
    """
    Gửi prompt đến Gemini và stream từng phần câu trả lời (generator).
    Dùng cho Server-Sent Events (SSE) để hiển thị chữ chạy thời gian thực.
    """
    client = get_gemini_client()
    target_model = model or DEFAULT_MODEL
    models_to_try = [target_model] + [m for m in FALLBACK_MODELS if m != target_model]

    success = False
    for m in models_to_try:
        try:
            config_kwargs = {
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "system_instruction": system_instruction,
                "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
            }
            if thinking_budget is not None and "lite" not in m.lower():
                config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=thinking_budget)

            config = types.GenerateContentConfig(**config_kwargs)
            stream = client.models.generate_content_stream(
                model=m,
                contents=prompt,
                config=config,
            )
            for chunk in stream:
                if chunk.text:
                    yield chunk.text
            success = True
            break
        except (ServerError, APIError) as e:
            logger.warning("Lỗi stream với model %s: %s. Thử model tiếp theo...", m, e)
            continue
        except Exception as e:
            logger.error("Lỗi không mong muốn trong lúc stream (%s): %s", m, e)
            raise e

    if not success:
        yield "Hệ thống AI hiện đang quá tải tạm thời. Vui lòng thử lại sau vài giây."


def rewrite_query_for_legal_search(
    user_query: str,
    chat_history: Optional[list] = None,
) -> str:
    """
    Query Rewriter: Dùng Gemini để chuyển đổi câu hỏi thông tục thành thuật ngữ pháp lý.
    Hỗ trợ Conversational Retrieval nếu có chat_history (khôi phục đại từ, đối tượng tỉnh lược).

    Args:
        user_query: Câu hỏi mới nhất của người dùng
        chat_history: Danh sách tin nhắn gần nhất [{'sender': 'user'/'bot', 'content': '...'}]

    Returns:
        Câu truy vấn độc lập chứa đầy đủ thuật ngữ pháp lý chuẩn xác.
    """
    clean_query = user_query.strip()
    if not clean_query:
        return clean_query

    history_str = ""
    if chat_history and len(chat_history) > 0:
        recent = chat_history[-4:]  # Lấy tối đa 4 tin gần nhất
        lines = []
        for msg in recent:
            role = "Người dân" if msg.get('sender') == 'user' else "LawBot AI"
            # Cắt ngắn nội dung câu trả lời bot trước đó để tiết kiệm token
            text = msg.get('content', '')
            if role == "LawBot AI" and len(text) > 150:
                text = text[:150] + "..."
            lines.append(f"{role}: {text}")
        history_str = "\n".join(lines)

    if history_str:
        prompt = f"""[LỊCH SỬ HỘI THOẠI TRƯỚC ĐÓ]:
{history_str}

[CÂU HỎI TIẾP THEO CỦA NGƯỜI DÂN]:
"{clean_query}"

Nhiệm vụ: Phân tích ngữ cảnh hội thoại và câu hỏi tiếp theo, chuyển đổi thành ĐÚNG 01 câu truy vấn tìm kiếm độc lập chứa đầy đủ thuật ngữ pháp lý chuẩn xác (khôi phục rõ đối tượng, thủ tục đang nói tới):"""
    else:
        prompt = f"Câu hỏi của người dân: \"{clean_query}\"\nHãy chuyển đổi thành 01 câu truy vấn tìm kiếm thuật ngữ pháp lý chuẩn xác:"

    try:
        rewritten = ask_gemini(
            prompt=prompt,
            system_instruction=QUERY_REWRITE_SYSTEM_PROMPT,
            temperature=0.0,
            max_output_tokens=500,
            thinking_budget=0,
        )
        result = rewritten.strip().strip('"').strip("'")
        if result and len(result) > 3:
            logger.info("Query Rewrite: '%s' -> '%s'", clean_query, result)
            return result
    except Exception as e:
        logger.warning("Không thể rewrite query '%s': %s. Dùng câu hỏi gốc.", clean_query, e)

    return clean_query


@overload
def answer_legal_question(
    question: str,
    context: str,
    stream: Literal[False] = False,
) -> str: ...


@overload
def answer_legal_question(
    question: str,
    context: str,
    stream: Literal[True],
) -> Generator[str, None, None]: ...


def answer_legal_question(
    question: str,
    context: str,
    stream: bool = False,
) -> Union[str, Generator[str, None, None]]:
    """
    Tạo câu trả lời pháp lý từ câu hỏi và ngữ cảnh tài liệu (RAG Generation).

    Args:
        question: Câu hỏi gốc của người dùng
        context: Chuỗi văn bản các chunks đã format từ format_context_for_llm()
        stream: True để trả về generator stream từng token, False để trả về chuỗi str

    Returns:
        str (nếu stream=False) hoặc Generator[str] (nếu stream=True)
    """
    prompt = f"""[NGỮ CẢNH TÀI LIỆU PHÁP LUẬT VÀ THỦ TỤC ĐÃ ĐƯỢC TRA CỨU]:
{context}

---
[CÂU HỎI CỦA NGƯỜI DÙNG]:
{question}

---
Hãy căn cứ nghiêm ngặt vào các thông tin trong phần [NGỮ CẢNH TÀI LIỆU] ở trên để trả lời đầy đủ, chính xác, có trích dẫn điều khoản luật rõ ràng cho người dùng:"""

    if stream:
        return ask_gemini_stream(
            prompt=prompt,
            system_instruction=LEGAL_SYSTEM_PROMPT,
            temperature=0.2,
        )
    else:
        return ask_gemini(
            prompt=prompt,
            system_instruction=LEGAL_SYSTEM_PROMPT,
            temperature=0.2,
        )


if __name__ == '__main__':
    import sys
    import io
    if sys.platform == 'win32':
        try:
            if isinstance(sys.stdout, io.TextIOWrapper):
                sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            pass
    print("=" * 60)
    print("KIỂM TRA MODULE CORE/LLM.PY & KẾT NỐI GEMINI API")
    print("=" * 60)

    # 1. Test kết nối cơ bản
    test_q = "Xin chào LawBot, bạn có nhiệm vụ gì?"
    print(f"\n1. Test câu hỏi chào hỏi: '{test_q}'")
    try:
        reply = ask_gemini(test_q, system_instruction=LEGAL_SYSTEM_PROMPT)
        print("-> Phản hồi từ Gemini:")
        print(reply[:300] + ("..." if len(reply) > 300 else ""))
        print("[OK] Kết nối Gemini thành công!")
    except Exception as ex:
        print(f"[FAIL] Lỗi kết nối: {ex}")
        sys.exit(1)

    # 2. Test Query Rewriter (Giải quyết Topic Drift cho câu 'chốt sổ')
    print("\n" + "=" * 60)
    test_cases = [
        "Người lao động nghỉ việc thì cần làm gì để chốt sổ bảo hiểm xã hội?",
        "Làm lại giấy khai sinh bị mất ở đâu?",
        "Tách sổ đỏ cho con trai cần điều kiện gì?",
    ]
    print("2. Test Query Rewriter (Chuẩn hóa câu hỏi đời thường -> Thuật ngữ pháp lý):")
    for q in test_cases:
        rewritten = rewrite_query_for_legal_search(q)
        print(f"\n- Câu gốc:      '{q}'")
        print(f"  -> Chuẩn hóa: '{rewritten}'")

    print("\n" + "=" * 60)
    print("HOÀN TẤT KIỂM THỬ NGÀY 1!")
