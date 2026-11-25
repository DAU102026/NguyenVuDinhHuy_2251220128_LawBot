"""
LLM module: Tích hợp Google Gemini cho hệ thống Trợ lý Pháp luật (RAG Pipeline).

Chức năng:
1. Kết nối Google Gemini qua thư viện google-genai SDK mới nhất.
2. Xây dựng System Prompt chuyên biệt cho tư vấn Pháp lý Việt Nam (Grounding, chống ảo giác).
3. Query Rewriter: Chuẩn hóa câu hỏi ngôn ngữ đời thường -> Thuật ngữ pháp lý.
4. Sinh câu trả lời có trích dẫn nguồn (hỗ trợ cả dạng đầy đủ và dạng streaming).
"""

import os
import re
import logging
from typing import Generator, Optional, overload, Literal, Union
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError, ServerError

load_dotenv()
logger = logging.getLogger(__name__)

# Model mặc định và danh sách model dự phòng khi có tải cao (503 / 429) - Khớp Bảng 4.1 & Hình 4.1
from django.conf import settings
DEFAULT_MODEL = getattr(settings, 'GEMINI_PRIMARY_MODEL', os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite'))
fallback_models_env = os.getenv('GEMINI_FALLBACK_MODELS', 'gemini-3.8-flash,gemini-3.1-flash-lite')
FALLBACK_MODELS = getattr(
    settings,
    'GEMINI_FALLBACK_MODELS',
    [m.strip() for m in fallback_models_env.split(',') if m.strip()]
)

_client: Optional[genai.Client] = None

# Mỗi model chỉ được chờ tối đa GEMINI_TIMEOUT_SEC giây và không tự thử lại bên trong SDK (mặc định SDK thử lại
# tới 5 lần, giãn cách tăng dần tới 60 giây): lỗi/quá tải thì chuyển ngay sang model dự phòng. Trước đây một câu
# benchmark treo khoảng 8 phút khi model chính trả 503.
GEMINI_TIMEOUT_SEC = float(os.getenv('GEMINI_TIMEOUT_SEC', '30'))


# ==========================================
# TRẠNG THÁI GEMINI CHO API /api/health/
# ==========================================
# Ghi lại lần gọi Gemini thành công và lần cả chuỗi model đều không trả lời được, để nút trạng thái trên giao diện
# báo "Gemini quá tải" mà không phải gọi thử Gemini (tốn hạn mức). Lưu trong cache Django (LocMem, 1 worker).
LLM_LAST_OK_KEY = 'llm:last_ok'
LLM_LAST_UNAVAILABLE_KEY = 'llm:last_unavailable'
# Lỗi quá tải cũ hơn mốc này mà chưa có lần gọi nào sau đó thì coi như đã hết (không còn dữ liệu mới)
LLM_UNAVAILABLE_WINDOW_SEC = 300


def _mark_llm(ok: bool) -> None:
    from django.core.cache import cache
    import time
    try:
        cache.set(LLM_LAST_OK_KEY if ok else LLM_LAST_UNAVAILABLE_KEY, time.time(), 24 * 3600)
    except Exception:  # cache lỗi không được làm hỏng câu trả lời
        pass


def llm_status() -> dict:
    """'ok' | 'overloaded' | 'unknown' (chưa gọi Gemini lần nào từ khi khởi động), kèm mốc thời gian (epoch giây)."""
    from django.core.cache import cache
    import time
    last_ok = cache.get(LLM_LAST_OK_KEY)
    last_bad = cache.get(LLM_LAST_UNAVAILABLE_KEY)
    if last_bad and (not last_ok or last_bad > last_ok) and time.time() - last_bad < LLM_UNAVAILABLE_WINDOW_SEC:
        state = 'overloaded'
    elif last_ok:
        state = 'ok'
    else:
        state = 'unknown'
    return {'state': state, 'last_ok': last_ok, 'last_unavailable': last_bad}


def _http_options() -> types.HttpOptions:
    return types.HttpOptions(
        timeout=int(GEMINI_TIMEOUT_SEC * 1000),
        retry_options=types.HttpRetryOptions(attempts=1),
    )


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
   - Chỉ dùng nguồn [n] cho thông tin bạn thực sự dựa vào và ghi chỉ số [n] ngay sau ý đó. Nếu không cần căn cứ pháp lý thì không trích dẫn.

3. PHONG CÁCH VÀ BỐ CỤC TRÌNH BÀY:
   - Ngôn ngữ: Tiếng Việt chuẩn mực, lịch sự, dễ hiểu cho người dân nhưng vẫn đảm bảo tính chính xác pháp lý.
   - Trình bày định dạng Markdown rõ ràng:
     + **Tóm tắt câu trả lời trực tiếp**: 1-2 câu trả lời thẳng vào trọng tâm câu hỏi.
     + **Căn cứ pháp lý**: Trích dẫn cụ thể Điều, Khoản, tên văn bản.
     + **Quy định / Trình tự chi tiết**: Các bước thực hiện, hồ sơ cần chuẩn bị (gạch đầu dòng rõ ràng).
     + **Lưu ý quan trọng (nếu có)**: Thời hạn, cơ quan giải quyết, lệ phí hoặc ngoại lệ cần chú ý.

4. NGUYÊN TẮC XỬ LÝ HIỆU LỰC VĂN BẢN VÀ ĐIỀU KHOẢN SỬA ĐỔI:
   - Trong [NGỮ CẢNH TÀI LIỆU], các điều khoản đã bị bãi bỏ hoàn toàn đã được hệ thống tự động loại bỏ khỏi kết quả tìm kiếm.
   - Nếu nguồn có ghi chú `[CẢNH BÁO THỜI HẠN: ...]`, khi dựa vào nguồn đó PHẢI nhắc người dùng thời hạn thực hiện của văn bản (đã hết hoặc sắp hết) và khuyên kiểm tra lại quy định mới.
   - Các ghi chú trong ngoặc vuông của [NGỮ CẢNH TÀI LIỆU] (như `[PHẠM VI ĐỊA PHƯƠNG: ...]`, `[LƯU Ý: ...]`, `[NỘI DUNG HIỆN HÀNH: ...]`, `[THẨM QUYỀN TỪ 01/7/2025: ...]`, `[CẢNH BÁO THỜI HẠN: ...]`) là ghi chú nội bộ của hệ thống: diễn đạt lại bằng lời văn bình thường, TUYỆT ĐỐI KHÔNG chép nguyên thẻ trong ngoặc vuông vào câu trả lời.
   - Mỗi nguồn văn bản có ghi "có hiệu lực từ ...". Nếu hai nguồn quy định khác nhau về cùng một nội dung (thẩm quyền, thời hạn, hồ sơ, mức tiền), PHẢI áp dụng văn bản có hiệu lực sau và nói rõ quy định của văn bản trước đã được thay đổi; không tự dung hòa hai quy định, không tự suy đoán phần mà nguồn không nêu.
   - Nếu một điều khoản có gắn ghi chú `[LƯU Ý: Điều khoản này đã được sửa đổi, bổ sung bởi ...]`, bạn PHẢI nêu rõ tình trạng sửa đổi/bổ sung này để người dùng biết văn bản cập nhật mới nhất.
   - Nếu điều khoản có ghi chú `[NỘI DUNG HIỆN HÀNH: ...]`, bạn PHẢI trả lời theo nội dung hiện hành đó; không được trình bày phần nội dung gốc đã bị thay thế như quy định đang áp dụng.
   - Nếu điều khoản có ghi chú `[THẨM QUYỀN TỪ 01/7/2025: ...]`, không được nêu Ủy ban nhân dân cấp huyện (hoặc cơ quan cấp huyện) là nơi đang có thẩm quyền; phải nêu cơ quan tiếp nhận theo ghi chú, hoặc nói rõ hệ thống chưa xác định được cơ quan tiếp nhận nếu ghi chú cho biết như vậy.
   - Nếu thủ tục có ghi chú `[PHẠM VI ĐỊA PHƯƠNG: do ... công bố]`, phải nói rõ thời hạn, lệ phí, nơi nộp hồ sơ là theo địa phương đó và có thể khác ở tỉnh/thành khác; khuyên người dân tra cứu thủ tục của tỉnh/thành nơi mình cư trú trên Cổng Dịch vụ công.
   - Đối với văn bản có ghi chú "Hiệu lực: Hết hiệu lực một phần", CHỈ cảnh báo khi điều khoản được viện dẫn liên quan trực tiếp đến nội dung đã bị thay đổi; TUYỆT ĐỐI KHÔNG máy móc chèn cảnh báo rập khuôn vào mọi câu trả lời nếu điều khoản viện dẫn vẫn đang giữ nguyên giá trị thi hành.

5. NGUYÊN TẮC GIỚI HẠN PHẠM VI VÀ XỬ LÝ TRANH CHẤP / TÌNH HUỐNG PHỨC TẠP:
   - Hệ thống tập trung cung cấp căn cứ pháp luật và hướng dẫn quy chuẩn về hồ sơ, trình tự thủ tục hành chính trong 3 lĩnh vực (Hộ tịch, Đất đai, Lao động - BHXH).
   - TUYỆT ĐỐI KHÔNG tự đóng vai luật sư tư vấn giải quyết các vụ việc tranh chấp dân sự, khiếu nại, tố tụng phức tạp (như tranh chấp đất đai nhiều đời, tranh chấp tài sản thừa kế, kiện tụng đòi bồi thường).
   - Đối với các tình huống tranh chấp phức tạp, sau khi nêu các quy định chung liên quan (nếu có trong tài liệu), bạn PHẢI đưa ra khuyến cáo:
     "⚠️ Lưu ý: Đây là tình huống pháp lý phức tạp/tranh chấp đòi hỏi phải xác minh chứng cứ và thẩm định thực tế. Bạn nên liên hệ Trung tâm Trợ giúp pháp lý Nhà nước hoặc Văn phòng Luật sư có chứng chỉ hành nghề để được tư vấn và bảo vệ quyền lợi hợp pháp."

6. NGUYÊN TẮC TRÌNH BÀY SỐ LIỆU, ĐƠN VỊ VÀ CÔNG THỨC (TUYỆT ĐỐI KHÔNG DÙNG LATEX):
   - TUYỆT ĐỐI KHÔNG sử dụng ký hiệu toán học LaTeX hoặc đặt ký hiệu/biến số/công thức trong dấu đô la (như $m^2$, $=0$, $\ge$, $\le$, $\times$, $...$).
   - Mọi đơn vị đo lường diện tích, thể tích, phép toán phải viết bằng tiếng Việt thông thường hoặc ký tự số mũ Unicode thông dụng:
     + Viết "m²" (hoặc "m2", "mét vuông") thay vì "$m^2$".
     + Viết "= 0" (hoặc "bằng 0", "bằng không") thay vì "($=0$)" hoặc "$=0$".
     + Viết ">= ", "<= " hoặc "tối thiểu", "không vượt quá" thay vì ký hiệu LaTeX.
     + Viết "đồng", "VNĐ", "%" bình thường, tuyệt đối không chèn ký tự "$" vào văn bản.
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

def clean_legal_markdown(text: str) -> str:
    """
    Chuẩn hóa các ký hiệu toán học LaTeX sang ký tự tiếng Việt / Unicode chuẩn.
    Ví dụ: $m^2$ -> m², ($=0$) -> (= 0), $\ge$ -> >= hoặc ≥.
    """
    if not text:
        return ''

    # 1. Các biểu thức so sánh LaTeX (\ge, \le, \times, v.v.)
    text = re.sub(r'\\(?:ge|geq)\b', '≥', text)
    text = re.sub(r'\\(?:le|leq)\b', '≤', text)
    text = re.sub(r'\\times\b', '×', text)
    text = re.sub(r'\\approx\b', '≈', text)
    text = re.sub(r'\\(?:ne|neq)\b', '≠', text)

    # 2. Các biểu thức dạng ($=0$), ($= 0$), ($0$), $=0$
    text = re.sub(r'\(\s*\\?\$?\s*=\s*0\s*\\?\$?\s*\)', '(= 0)', text)
    text = re.sub(r'\\?\$?\s*=\s*0\s*\\?\$?', '= 0', text)

    # 3. Đơn vị diện tích / thể tích có hoặc không có $
    text = re.sub(r'\$?\s*m\^\{?2\}?\$?', 'm²', text)
    text = re.sub(r'\$?\s*m\^\{?3\}?\$?', 'm³', text)
    text = re.sub(r'\$?\s*cm\^\{?2\}?\$?', 'cm²', text)
    text = re.sub(r'\$?\s*km\^\{?2\}?\$?', 'km²', text)

    # 4. Loại bỏ các ký tự $ bọc quanh số học / biến số ($100 m²$, $x = 0$, $50\%$)
    text = re.sub(r'\$([^\$\n]+)\$', r'\1', text)
    text = re.sub(r'\$(\d+)', r'\1', text)
    text = re.sub(r'\\%', '%', text)

    return text


def ask_gemini(
    prompt: str,
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
    thinking_budget: Optional[int] = None,
    response_mime_type: Optional[str] = None,
) -> str:
    """
    Gửi prompt đến Gemini và nhận câu trả lời hoàn chỉnh.
    Tự động chuyển sang model dự phòng khi model đang dùng gặp lỗi (429, 503, 404...).
    Raises:
        GeminiUnavailableError: khi mọi model trong chuỗi đều không phản hồi.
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
                "http_options": _http_options(),
            }
            if response_mime_type:
                config_kwargs["response_mime_type"] = response_mime_type
            if thinking_budget is not None and "lite" not in m.lower():
                config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=thinking_budget)

            config = types.GenerateContentConfig(**config_kwargs)
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=config,
            )
            _mark_llm(True)
            return clean_legal_markdown(response.text or "")
        except Exception as e:
            logger.warning("Lỗi gọi Gemini với model %s: %s. Thử model tiếp theo trong chuỗi fallback...", m, e)
            last_error = e
            continue

    _mark_llm(False)
    logger.error("Tất cả các model Gemini đều không phản hồi: %s", last_error)
    # Báo lỗi thay vì trả câu thông báo như một câu trả lời, để nơi gọi (benchmark, Rewriter) không
    # nhầm thông báo quá tải là nội dung do mô hình sinh ra
    raise GeminiUnavailableError(f"Tất cả các model Gemini đều không phản hồi: {last_error}")


LLM_UNAVAILABLE_MESSAGE = "Hệ thống đang quá tải hoặc đã hết hạn mức xử lý. Vui lòng thử lại sau ít phút."


class GeminiUnavailableError(RuntimeError):
    """Không model nào trong chuỗi dự phòng trả lời được, hoặc stream bị ngắt giữa chừng."""


# Phần tử đặc biệt ask_gemini_stream(restart_on_interrupt=True) trả ra khi mô hình đang trả lời thì bị ngắt:
# nơi gọi phải bỏ toàn bộ phần đã nhận, vì câu trả lời được sinh lại từ đầu bằng mô hình dự phòng kế tiếp.
STREAM_RESET = object()


def ask_gemini_stream(
    prompt: str,
    system_instruction: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
    thinking_budget: Optional[int] = None,
    restart_on_interrupt: bool = False,
) -> Generator[Union[str, object], None, None]:
    """
    Gửi prompt đến Gemini và stream từng phần câu trả lời (generator).
    Dùng cho Server-Sent Events (SSE) để hiển thị chữ chạy thời gian thực.

    restart_on_interrupt: mô hình bị ngắt giữa chừng (vd. 503 khi đang gửi) thì trả ra STREAM_RESET rồi sinh lại
    từ đầu bằng mô hình kế tiếp trong chuỗi dự phòng, thay vì báo lỗi ngay. Phần đã sinh không bao giờ bị nối với
    câu trả lời của mô hình khác. Mặc định False: giữ cách cũ (báo GeminiUnavailableError ngay khi bị ngắt).
    """
    client = get_gemini_client()
    target_model = model or DEFAULT_MODEL
    models_to_try = [target_model] + [m for m in FALLBACK_MODELS if m != target_model]

    for m in models_to_try:
        emitted = False
        try:
            config_kwargs = {
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "system_instruction": system_instruction,
                "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
                "http_options": _http_options(),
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
                    emitted = True
                    yield chunk.text
            _mark_llm(True)
            return
        except Exception as e:
            if emitted:
                # Đã gửi một phần câu trả lời: không nối câu trả lời của model khác vào phía sau
                if restart_on_interrupt:
                    logger.warning("Stream model %s bị ngắt giữa chừng: %s. Sinh lại từ đầu bằng model kế tiếp...", m, e)
                    yield STREAM_RESET
                    continue
                _mark_llm(False)
                logger.error("Stream model %s bị ngắt giữa chừng: %s", m, e)
                raise GeminiUnavailableError(f"Stream bị ngắt giữa chừng ({m})") from e
            logger.warning("Lỗi stream với model %s: %s. Thử model tiếp theo trong chuỗi fallback...", m, e)
            continue

    _mark_llm(False)
    logger.error("Tất cả các model Gemini đều không phản hồi khi stream.")
    raise GeminiUnavailableError("Tất cả các model Gemini đều không phản hồi")


REWRITE_AND_CLASSIFY_SYSTEM_PROMPT = """Bạn là bộ phân loại và chuẩn hóa câu hỏi cho trợ lý tra cứu pháp luật Việt Nam (Hộ tịch, Đất đai, Lao động - BHXH). Chỉ trả về JSON.
legal: mọi câu hỏi về pháp luật, quy định, mức phạt, quyền và nghĩa vụ, thủ tục, hồ sơ, lệ phí, KỂ CẢ khi thuộc lĩnh vực khác ngoài 3 lĩnh vực trên (ví dụ giao thông, hình sự, thuế); hệ thống sẽ tự từ chối nếu không có căn cứ.
chitchat: CHỈ dùng cho chào hỏi, cảm ơn, tạm biệt, hỏi về bản thân bot, hoặc câu không hỏi gì (ví dụ "ok", "vâng"). Không xếp câu hỏi pháp lý vào chitchat chỉ vì câu trước đó đã bị từ chối hoặc vì nằm ngoài phạm vi dữ liệu.

Định dạng JSON bắt buộc:
{"intent": "legal" | "chitchat", "query": "<câu viết lại bằng thuật ngữ pháp lý, rỗng nếu chitchat>"}"""


# Từ khóa cho thấy câu hỏi có nội dung pháp lý (dùng để chặn phân loại chitchat nhầm)
_LEGAL_HINT_RE = re.compile(
    r"(phạt|xử phạt|luật|quy định|nghị định|thông tư|thủ tục|hồ sơ|lệ phí|đăng ký|giấy|hợp đồng|bảo hiểm|"
    r"trợ cấp|đất|thuế|tội|vi phạm|quyền|nghĩa vụ|điều \d|khoản \d|kết hôn|ly hôn|khai sinh|khai tử|thừa kế)",
    re.IGNORECASE,
)


# Lịch sử gửi cho Query Rewriter: giữ phần đầu (kết luận) và phần cuối (lưu ý, câu bot hỏi lại) của câu trả lời trước
HISTORY_HEAD_CHARS = 150
HISTORY_TAIL_CHARS = 150


def _shorten_bot_reply(text: str) -> str:
    if len(text) <= HISTORY_HEAD_CHARS + HISTORY_TAIL_CHARS:
        return text
    return f"{text[:HISTORY_HEAD_CHARS].rstrip()} ... {text[-HISTORY_TAIL_CHARS:].lstrip()}"


def rewrite_and_classify_query(
    user_query: str,
    chat_history: Optional[list] = None,
) -> dict:
    """
    Phân loại ý định và chuẩn hóa câu hỏi trong một lần gọi Gemini duy nhất (0 thêm lượt LLM).
    
    Returns:
        dict: {"intent": "legal" | "chitchat", "query": "<câu chuẩn hóa>"}
    """
    clean_query = user_query.strip()
    if not clean_query:
        return {"intent": "chitchat", "query": ""}

    history_str = ""
    if chat_history and len(chat_history) > 0:
        recent = chat_history[-4:]
        lines = []
        for msg in recent:
            role = "Người dân" if msg.get('sender') == 'user' else "LawBot AI"
            text = msg.get('content', '')
            if role == "LawBot AI":
                text = _shorten_bot_reply(text)
            lines.append(f"{role}: {text}")
        history_str = "\n".join(lines)

    if history_str:
        prompt = f"""[LỊCH SỬ HỘI THOẠI TRƯỚC ĐÓ]:
{history_str}

[CÂU HỎI TIẾP THEO CỦA NGƯỜI DÂN]:
"{clean_query}"

Nhiệm vụ: Phân tích ý định câu hỏi. Trả về đúng định dạng JSON:
{{"intent": "legal" hoặc "chitchat", "query": "<câu truy vấn chuẩn hóa chứa thuật ngữ pháp lý, hoặc rỗng nếu chitchat>"}}"""
    else:
        prompt = f"""Câu hỏi của người dân: "{clean_query}"
Nhiệm vụ: Phân tích ý định câu hỏi. Trả về đúng định dạng JSON:
{{"intent": "legal" hoặc "chitchat", "query": "<câu truy vấn chuẩn hóa chứa thuật ngữ pháp lý, hoặc rỗng nếu chitchat>"}}"""

    try:
        raw_res = ask_gemini(
            prompt=prompt,
            system_instruction=REWRITE_AND_CLASSIFY_SYSTEM_PROMPT,
            temperature=0.0,
            max_output_tokens=500,
            thinking_budget=0,
            response_mime_type="application/json",
        )
        import json
        data = json.loads(raw_res.strip())
        intent = data.get("intent", "legal")
        if intent not in ("legal", "chitchat"):
            intent = "legal"
        # Lớp chặn: câu có từ khóa pháp lý thì không đi tắt vào câu chào (mô hình từng xếp "mức phạt nồng độ cồn" là chitchat)
        if intent == "chitchat" and _LEGAL_HINT_RE.search(clean_query):
            logger.info("Rewrite & Classify: '%s' bị xếp chitchat nhưng có từ khóa pháp lý, chuyển sang legal", clean_query)
            intent = "legal"
        rewritten = (data.get("query") or "").strip().strip('"').strip("'")
        if intent == "legal" and not rewritten:
            rewritten = clean_query
        logger.info("Rewrite & Classify: '%s' -> intent=%s, query='%s'", clean_query, intent, rewritten)
        return {"intent": intent, "query": rewritten}
    except Exception as e:
        logger.warning("Không thể rewrite & classify query '%s': %s. Mặc định là legal.", clean_query, e)
        return {"intent": "legal", "query": clean_query}


RESTORE_SYSTEM_PROMPT = (
    "Bạn là bộ chuẩn hóa chính tả tiếng Việt. Nhiệm vụ DUY NHẤT: thêm dấu cho chữ gõ thiếu dấu và viết đầy đủ các từ "
    "viết tắt thông dụng (ví dụ vc, lm, j, ko, dk, bhxh, ubnd). TUYỆT ĐỐI giữ nguyên từ ngữ, thứ tự từ và ý nghĩa của "
    "câu: không thêm, không bớt, không diễn đạt lại, không thêm thuật ngữ pháp lý, không trả lời câu hỏi. Từ không chắc "
    "nghĩa thì giữ nguyên. Chỉ trả về đúng một câu đã chuẩn hóa, không giải thích, không đặt trong ngoặc kép."
)


def restore_vietnamese_query(text: str) -> str:
    """
    Thêm dấu và viết đầy đủ viết tắt cho câu hỏi văn nói, KHÔNG diễn đạt lại (khác Query Rewriter).
    Dùng ở lượt hỏi đầu: Query Rewriter viết lại câu theo hướng "dễ tìm" nên có thể biến câu ngoài phạm vi thành câu
    chung chung khớp nhầm kho (đo 21/11/2026: 9/15 câu ngoài phạm vi và tranh chấp gõ không dấu bị qua ngưỡng).
    Raises GeminiUnavailableError khi mọi model đều không phản hồi.
    """
    out = ask_gemini(prompt=f'Câu cần chuẩn hóa: "{text.strip()}"', system_instruction=RESTORE_SYSTEM_PROMPT,
                     temperature=0.0, max_output_tokens=300, thinking_budget=0)
    return out.strip().strip('"').strip("'").strip()


def rewrite_query_for_legal_search(
    user_query: str,
    chat_history: Optional[list] = None,
) -> str:
    """
    Query Rewriter: Dùng Gemini để chuyển đổi câu hỏi thông tục thành thuật ngữ pháp lý.
    Hỗ trợ Conversational Retrieval nếu có chat_history (khôi phục đại từ, đối tượng tỉnh lược).
    Giữ nguyên chữ ký hàm để tương thích hoàn toàn với các module và Inspector hiện có.
    """
    result = rewrite_and_classify_query(user_query, chat_history=chat_history)
    return result.get("query") or user_query.strip()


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
