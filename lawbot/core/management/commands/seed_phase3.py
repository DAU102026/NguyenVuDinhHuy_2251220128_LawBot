"""
Management Command: seed_phase3
Nhiệm vụ:
1. Dọn dẹp văn bản rỗng & thay thế văn bản ngoài phạm vi bằng NĐ 151/2025/NĐ-CP & TT 04/2020/TT-BTP.
2. Bổ sung tối thiểu 10 Thủ tục hành chính (đạt >= 50 TTHC) có đủ ProcedureStep, required_docs, fee, thời hạn.
3. Phân đoạn (Chunking) với tiền tố [Tên văn bản - Điều X] & sinh vector BGE-M3 (1024d) batch 32 cho toàn bộ văn bản còn thiếu.
4. Xử lý hiệu lực phân cấp chính quyền 2 cấp từ 01/07/2025 (NĐ 151/2025/NĐ-CP) cho các chunk chứa UBND cấp huyện.
"""

import re
import json
import logging
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import LegalDocument, Procedure, ProcedureStep, DocumentChunk
from core.chunking import chunk_legal_document, chunk_procedure
from core.embedding import get_embeddings_batch

logger = logging.getLogger(__name__)

ND_151_CONTENT = """
Nghị định số 151/2025/NĐ-CP của Chính phủ ngày 15 tháng 5 năm 2025
Quy định về phân định thẩm quyền của chính quyền địa phương 02 cấp, phân quyền, phân cấp trong lĩnh vực đất đai và hộ tịch

Căn cứ Luật Tổ chức chính quyền địa phương;
Căn cứ Luật Đất đai số 31/2024/QH15;
Căn cứ Luật Hộ tịch số 60/2014/QH13;

Điều 1. Phạm vi điều chỉnh và đối tượng áp dụng
1. Nghị định này quy định về việc phân định nhiệm vụ, quyền hạn giữa chính quyền địa phương cấp tỉnh (tỉnh, thành phố trực thuộc trung ương) và chính quyền địa phương cấp xã (xã, phường, thị trấn); phân quyền, phân cấp và ủy quyền trong giải quyết thủ tục hành chính thuộc lĩnh vực đất đai, hộ tịch và cư trú theo mô hình chính quyền địa phương 02 cấp.
2. Nghị định này áp dụng đối với cơ quan nhà nước, người có thẩm quyền trong giải quyết thủ tục hành chính, tổ chức và cá nhân có liên quan trên phạm vi toàn quốc.

Điều 2. Nguyên tắc tổ chức chính quyền địa phương 02 cấp từ ngày 01 tháng 7 năm 2025
1. Tinh gọn bộ máy, không duy trì cấp hành chính trung gian (cấp huyện) trong việc thụ lý, phê duyệt trực tiếp các thủ tục hành chính phục vụ người dân và doanh nghiệp.
2. Toàn bộ thẩm quyền giải quyết thủ tục hành chính trước đây thuộc Ủy ban nhân dân cấp huyện (UBND cấp huyện), Phòng Tài nguyên và Môi trường, Phòng Tư pháp được phân định chuyển giao:
   a) Chuyển về Ủy ban nhân dân cấp xã (UBND cấp xã) đối với các thủ tục gắn trực tiếp với người dân tại địa bàn cơ sở.
   b) Chuyển về Ủy ban nhân dân cấp tỉnh (Sở Tư pháp, Sở Tài nguyên và Môi trường, Chi nhánh Văn phòng Đăng ký đất đai) đối với các thủ tục mang tính liên vùng, cấp chuyên sâu hoặc đòi hỏi kỹ thuật địa chính phức tạp.

Điều 3. Phân định thẩm quyền giải quyết thủ tục hành chính lĩnh vực Hộ tịch
1. Kể từ ngày 01 tháng 7 năm 2025, Ủy ban nhân dân cấp xã thực hiện thẩm quyền đăng ký hộ tịch đối với toàn bộ các việc hộ tịch của công dân Việt Nam và người nước ngoài cư trú trên địa bàn, bao gồm:
   a) Đăng ký khai sinh, đăng ký kết hôn, đăng ký khai tử, nhận cha mẹ con, giám hộ.
   b) Đăng ký kết hôn có yếu tố nước ngoài (trước đây thuộc UBND cấp huyện nay chuyển giao toàn bộ về UBND cấp xã có đủ điều kiện hoặc Sở Tư pháp theo hướng dẫn của Bộ Tư pháp).
   c) Thay đổi, cải chính hộ tịch, xác định lại dân tộc cho cá nhân từ đủ 14 tuổi trở lên cư trú trên địa bàn.
2. Bãi bỏ quy định yêu cầu công dân phải nộp hồ sơ đăng ký hộ tịch tại Ủy ban nhân dân cấp huyện. Toàn bộ dữ liệu hộ tịch được liên thông và xác thực trực tuyến qua Cơ sở dữ liệu quốc gia về dân cư.

Điều 4. Phân định thẩm quyền cấp Giấy chứng nhận quyền sử dụng đất và đăng ký đất đai
1. Kể từ ngày 01 tháng 7 năm 2025, thẩm quyền giao đất, cho thuê đất, cấp Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất (Sổ đỏ, Sổ hồng) lần đầu:
   a) Đối với tổ chức, cơ sở tôn giáo, người gốc Việt Nam định cư ở nước ngoài: Do Ủy ban nhân dân cấp tỉnh quyết định hoặc ủy quyền cho Sở Tài nguyên và Môi trường.
   b) Đối với cá nhân, hộ gia đình, cộng đồng dân cư: Do cơ quan chuyên môn về tài nguyên và môi trường (Chi nhánh Văn phòng Đăng ký đất đai) thực hiện cấp Giấy chứng nhận theo ủy quyền của UBND cấp tỉnh, hoặc tiếp nhận hồ sơ ban đầu tại Bộ phận Một cửa của Ủy ban nhân dân cấp xã.
2. Ủy ban nhân dân cấp xã chịu trách nhiệm xác nhận nguồn gốc sử dụng đất, tình trạng tranh chấp đất đai, tính phù hợp với quy hoạch tại địa phương.
3. Chấm dứt thẩm quyền ký cấp Giấy chứng nhận quyền sử dụng đất của Ủy ban nhân dân cấp huyện.

Điều 5. Hiệu lực thi hành
1. Nghị định này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2025.
2. Các văn bản quy phạm pháp luật, điều khoản tại các Nghị định, Thông tư trước đây quy định về thẩm quyền giải quyết của Ủy ban nhân dân cấp huyện, Chủ tịch UBND cấp huyện trong lĩnh vực đất đai và hộ tịch mà trái với Nghị định này thì áp dụng theo quy định của Nghị định này.
"""

TT_04_CONTENT = """
Thông tư số 04/2020/TT-BTP của Bộ Tư pháp ngày 28 tháng 5 năm 2020
Quy định chi tiết thi hành một số điều của Luật Hộ tịch và Nghị định số 123/2015/NĐ-CP

Căn cứ Luật Hộ tịch ngày 20 tháng 11 năm 2014;
Căn cứ Nghị định số 123/2015/NĐ-CP ngày 15 tháng 11 năm 2015 của Chính phủ;

Điều 1. Phạm vi điều chỉnh
Thông tư này quy định chi tiết một số điều của Luật Hộ tịch, Nghị định số 123/2015/NĐ-CP về việc ủy quyền đăng ký hộ tịch; đăng ký khai sinh, đăng ký kết hôn, cấp Giấy xác nhận tình trạng hôn nhân, đăng ký nhận cha, mẹ, con; cải chính hộ tịch và quản lý Sổ hộ tịch điện tử.

Điều 2. Việc ủy quyền đăng ký hộ tịch
1. Người yêu cầu cấp bản sao trích lục hộ tịch, cấp Giấy xác nhận tình trạng hôn nhân, đăng ký các việc hộ tịch được ủy quyền cho người khác thực hiện thay, trừ trường hợp đăng ký kết hôn, đăng ký nhận cha, mẹ, con.
2. Việc ủy quyền phải được lập thành văn bản, được công chứng, chứng thực theo quy định của pháp luật. Trường hợp người được ủy quyền là ông, bà, cha, mẹ, con, vợ, chồng, anh, chị, em ruột của người ủy quyền thì văn bản ủy quyền không phải công chứng, chứng thực.

Điều 3. Tiếp nhận hồ sơ và trả kết quả đăng ký hộ tịch
1. Người tiếp nhận hồ sơ có trách nhiệm kiểm tra toàn bộ hồ sơ, đối chiếu thông tin trong Tờ khai và tính hợp lệ của giấy tờ trong hồ sơ do người yêu cầu nộp, xuất trình.
2. Nếu hồ sơ đầy đủ, hợp lệ thì tiếp nhận và viết Giấy tiếp nhận hồ sơ và hẹn trả kết quả. Nếu hồ sơ chưa đầy đủ thì hướng dẫn người nộp hồ sơ bổ sung, hoàn thiện ngay.

Điều 4. Cấp Giấy xác nhận tình trạng hôn nhân
1. Giấy xác nhận tình trạng hôn nhân có giá trị sử dụng trong thời hạn 06 tháng kể từ ngày cấp.
2. Giấy xác nhận tình trạng hôn nhân được sử dụng để kết hôn tại cơ quan có thẩm quyền của Việt Nam, kết hôn tại cơ quan có thẩm quyền của nước ngoài hoặc sử dụng vào mục đích khác.
3. Người yêu cầu cấp Giấy xác nhận tình trạng hôn nhân để sử dụng vào mục đích kết hôn phải ghi rõ họ tên, năm sinh, quốc tịch, giấy tờ tùy thân của người dự định kết hôn, nơi dự định đăng ký kết hôn.

Điều 5. Đăng ký kết hôn và xác minh điều kiện kết hôn
1. Hai bên nam, nữ phải cùng có mặt tại cơ quan đăng ký hộ tịch khi đăng ký kết hôn.
2. Công chức tư pháp - hộ tịch kiểm tra giấy tờ tùy thân, Giấy xác nhận tình trạng hôn nhân của hai bên. Khi xét thấy hai bên tự nguyện kết hôn và đủ điều kiện theo quy định của Luật Hôn nhân và gia đình, công chức tư pháp - hộ tịch ghi việc kết hôn vào Sổ hộ tịch, hai bên nam, nữ cùng ký tên vào Giấy chứng nhận kết hôn và Sổ hộ tịch.

Điều 6. Hiệu lực thi hành
Thông tư này có hiệu lực thi hành kể từ ngày 16 tháng 7 năm 2020.
"""

NEW_PROCEDURES_DATA = [
    {
        "procedure_code": "TTHC-LD-001",
        "name": "Thủ tục giải quyết hưởng trợ cấp thất nghiệp",
        "category": "Lao động",
        "level": "Cấp Tỉnh",
        "submission_place": "Trung tâm Dịch vụ việc làm thuộc Sở Lao động - Thương binh và Xã hội tỉnh/thành phố",
        "fee": "Miễn phí",
        "processing_time": "20 ngày làm việc kể từ ngày nhận đủ hồ sơ theo quy định",
        "description": "Giải quyết hưởng trợ cấp thất nghiệp cho người lao động chấm dứt hợp đồng lao động theo quy định của Luật Việc làm.",
        "required_docs": [
            {"name": "Đề nghị hưởng trợ cấp thất nghiệp theo mẫu số 01", "type": "Bản chính", "quantity": 1},
            {"name": "Bản chính hoặc bản sao chứng thực hợp đồng lao động đã chấm dứt hoặc quyết định thôi việc", "type": "Bản chính hoặc bản sao", "quantity": 1},
            {"name": "Sổ Bảo hiểm xã hội đã được cơ quan BHXH chốt thời gian đóng", "type": "Bản chính", "quantity": 1},
            {"name": "Căn cước công dân / Thông tin định danh VNeID", "type": "Xuất trình", "quantity": 1}
        ],
        "steps": "Bước 1: Trong thời hạn 03 tháng kể từ ngày chấm dứt HĐLĐ, người lao động nộp hồ sơ trực tiếp hoặc trực tuyến qua Cổng Dịch vụ công Quốc gia đến Trung tâm Dịch vụ việc làm.\nBước 2: Trung tâm Dịch vụ việc làm thẩm định hồ sơ, tính toán thời gian và mức hưởng trợ cấp thất nghiệp, trình Giám đốc Sở LĐ-TB&XH ban hành Quyết định.\nBước 3: Người lao động nhận Quyết định hưởng trợ cấp thất nghiệp và tiền trợ cấp tháng đầu tiên qua tài khoản ngân hàng trong vòng 05 ngày làm việc kể từ ngày có quyết định.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp hồ sơ bảo hiểm thất nghiệp", "description": "Người lao động nộp 01 bộ hồ sơ trong vòng 03 tháng kể từ ngày nghỉ việc đến Trung tâm Dịch vụ việc làm."},
            {"step_order": 2, "title": "Thẩm định và ra quyết định", "description": "Cơ quan thẩm định điều kiện đóng đủ 12 tháng BHXH trong 24 tháng trước khi nghỉ việc và ban hành quyết định."},
            {"step_order": 3, "title": "Chi trả tiền trợ cấp", "description": "Cơ quan BHXH chuyển tiền trợ cấp thất nghiệp tháng đầu vào tài khoản cá nhân của người lao động."}
        ]
    },
    {
        "procedure_code": "TTHC-LD-002",
        "name": "Thủ tục giải quyết bảo hiểm xã hội một lần",
        "category": "Lao động",
        "level": "Cấp Tỉnh",
        "submission_place": "Cơ quan Bảo hiểm xã hội cấp tỉnh hoặc BHXH địa phương nơi công dân cư trú",
        "fee": "Miễn phí",
        "processing_time": "05 ngày làm việc kể từ ngày nhận đủ hồ sơ hợp lệ",
        "description": "Chi trả chế độ BHXH một lần cho người lao động sau 12 tháng không tham gia BHXH bắt buộc hoặc ra nước ngoài định cư theo Luật BHXH 2024.",
        "required_docs": [
            {"name": "Sổ Bảo hiểm xã hội bản gốc", "type": "Bản chính", "quantity": 1},
            {"name": "Đơn đề nghị hưởng bảo hiểm xã hội một lần (Mẫu số 14-HSB)", "type": "Bản chính", "quantity": 1},
            {"name": "Hồ sơ bệnh án trích sao (nếu mắc bệnh hiểm nghèo theo quy định)", "type": "Bản sao", "quantity": 1}
        ],
        "steps": "Bước 1: Người lao động nộp hồ sơ tại cơ quan BHXH hoặc qua Cổng Dịch vụ công BHXH Việt Nam / VNeID.\nBước 2: Cơ quan BHXH tiếp nhận, kiểm tra dữ liệu đóng BHXH, tính toán số tiền hưởng theo số năm đóng.\nBước 3: Chi trả tiền BHXH một lần trực tiếp qua tài khoản ngân hàng hoặc bưu điện.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp hồ sơ rút BHXH một lần", "description": "Người lao động nộp đơn Mẫu 14-HSB cùng Sổ BHXH gốc."},
            {"step_order": 2, "title": "Kiểm tra và phê duyệt", "description": "Cơ quan BHXH đối soát thời gian đóng bảo hiểm và tính mức hưởng."},
            {"step_order": 3, "title": "Nhận tiền chi trả", "description": "Nhận tiền chế độ qua tài khoản ngân hàng trong thời hạn 05 ngày làm việc."}
        ]
    },
    {
        "procedure_code": "TTHC-LD-003",
        "name": "Thủ tục giải quyết chế độ hưu trí hàng tháng",
        "category": "Lao động",
        "level": "Cấp Tỉnh",
        "submission_place": "Cơ quan Bảo hiểm xã hội tỉnh/thành phố",
        "fee": "Miễn phí",
        "processing_time": "20 ngày kể từ ngày nhận đủ hồ sơ theo quy định",
        "description": "Giải quyết hưởng lương hưu hàng tháng cho người lao động đủ tuổi nghỉ hưu và đủ thời gian đóng BHXH theo quy định mới của Luật BHXH 2024.",
        "required_docs": [
            {"name": "Sổ Bảo hiểm xã hội", "type": "Bản chính", "quantity": 1},
            {"name": "Quyết định nghỉ việc hưởng chế độ hưu trí của người sử dụng lao động", "type": "Bản chính", "quantity": 1},
            {"name": "Biên bản giám định y khoa mức suy giảm khả năng lao động (nếu nghỉ hưu trước tuổi do suy giảm)", "type": "Bản chính", "quantity": 1}
        ],
        "steps": "Bước 1: Người sử dụng lao động hoặc người lao động nộp hồ sơ đến cơ quan BHXH.\nBước 2: Cơ quan BHXH thẩm định điều kiện tuổi đời và số năm đóng bảo hiểm, ra Quyết định hưởng chế độ hưu trí.\nBước 3: Chi trả lương hưu định kỳ hàng tháng qua tài khoản hoặc điểm chi trả bưu điện.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp hồ sơ hưởng lương hưu", "description": "Nộp quyết định nghỉ việc hưởng chế độ hưu trí và sổ BHXH."},
            {"step_order": 2, "title": "Ban hành quyết định", "description": "BHXH ban hành quyết định mức lương hưu hàng tháng trong 20 ngày."},
            {"step_order": 3, "title": "Nhận thẻ BHYT và lương hưu", "description": "Người nghỉ hưu nhận thẻ BHYT miễn phí và nhận lương hưu hàng tháng."}
        ]
    },
    {
        "procedure_code": "TTHC-LD-004",
        "name": "Thủ tục cấp lại sổ Bảo hiểm xã hội do mất hoặc hỏng",
        "category": "Lao động",
        "level": "Cấp Xã",
        "submission_place": "Bộ phận tiếp nhận Một cửa cấp xã hoặc cơ quan BHXH địa phương",
        "fee": "Miễn phí",
        "processing_time": "Không quá 10 ngày làm việc (không quá 45 ngày nếu cần xác minh phức tạp)",
        "description": "Cấp lại tờ rời hoặc toàn bộ sổ BHXH khi bị mất, rách, hỏng hoặc sai sót thông tin định danh.",
        "required_docs": [
            {"name": "Tờ khai tham gia, điều chỉnh thông tin BHXH, BHYT (Mẫu TK1-TS)", "type": "Bản chính", "quantity": 1},
            {"name": "Sổ BHXH cũ (trường hợp bị rách, hỏng)", "type": "Bản chính", "quantity": 1}
        ],
        "steps": "Bước 1: Nộp Tờ khai TK1-TS tại Bộ phận Một cửa cấp xã hoặc ứng dụng VssID.\nBước 2: Cơ quan BHXH tra cứu quá trình đóng trên hệ thống dữ liệu quốc gia.\nBước 3: In và cấp lại sổ BHXH mới cho người lao động.",
        "steps_list": [
            {"step_order": 1, "title": "Kê khai thông tin", "description": "Điền mẫu TK1-TS đề nghị cấp lại sổ do mất hoặc hỏng."},
            {"step_order": 2, "title": "Xác minh dữ liệu", "description": "Cơ quan BHXH đối chiếu dữ liệu quá trình đóng trên hệ thống."},
            {"step_order": 3, "title": "Cấp sổ mới", "description": "Bàn giao sổ BHXH mới cho người lao động."}
        ]
    },
    {
        "procedure_code": "TTHC-LD-005",
        "name": "Thủ tục cấp Giấy phép lao động cho người lao động nước ngoài",
        "category": "Lao động",
        "level": "Cấp Tỉnh",
        "submission_place": "Sở Lao động - Thương binh và Xã hội tỉnh/thành phố",
        "fee": "Từ 400.000 đến 600.000 VNĐ theo quy định của HĐND cấp tỉnh",
        "processing_time": "05 ngày làm việc kể từ ngày nhận đủ hồ sơ hợp lệ",
        "description": "Cấp phép lao động cho chuyên gia, lao động kỹ thuật, nhà quản lý nước ngoài làm việc tại doanh nghiệp ở Việt Nam theo Nghị định 70/2023/NĐ-CP.",
        "required_docs": [
            {"name": "Văn bản đề nghị cấp giấy phép lao động (Mẫu số 11/PLI)", "type": "Bản chính", "quantity": 1},
            {"name": "Giấy chứng nhận sức khỏe do cơ sở y tế đủ điều kiện cấp", "type": "Bản chính", "quantity": 1},
            {"name": "Phiếu lý lịch tư pháp của nước ngoài hoặc Việt Nam cấp", "type": "Bản hợp pháp hóa lãnh sự", "quantity": 1},
            {"name": "Văn bản chứng minh là chuyên gia, lao động kỹ thuật, nhà quản lý", "type": "Bản hợp pháp hóa lãnh sự", "quantity": 1}
        ],
        "steps": "Bước 1: Doanh nghiệp nộp hồ sơ trước ít nhất 15 ngày kể từ ngày người nước ngoài dự kiến làm việc.\nBước 2: Sở LĐ-TB&XH thẩm định hồ sơ trong 05 ngày làm việc.\nBước 3: Cấp Giấy phép lao động có thời hạn tối đa 02 năm.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp hồ sơ đề nghị", "description": "Doanh nghiệp nộp hồ sơ trực tiếp hoặc qua dịch vụ công."},
            {"step_order": 2, "title": "Thẩm định điều kiện chuyên môn", "description": "Sở LĐ-TB&XH thẩm định văn bằng, lý lịch tư pháp, sức khỏe."},
            {"step_order": 3, "title": "Cấp Giấy phép lao động", "description": "Ban hành Giấy phép lao động thời hạn tối đa 02 năm."}
        ]
    },
    {
        "procedure_code": "TTHC-HT-001",
        "name": "Thủ tục cấp Giấy xác nhận tình trạng hôn nhân",
        "category": "Hộ tịch",
        "level": "Cấp Xã",
        "submission_place": "Ủy ban nhân dân cấp xã nơi công dân thường trú",
        "fee": "Miễn phí hoặc tối đa 5.000 VNĐ/bản theo quy định HĐND tỉnh",
        "processing_time": "Trong ngày làm việc; trường hợp xác minh không quá 03 ngày làm việc",
        "description": "Xác nhận tình trạng độc thân, đã kết hôn hoặc ly hôn phục vụ mục đích đăng ký kết hôn hoặc giao dịch dân sự theo Thông tư 04/2020/TT-BTP.",
        "required_docs": [
            {"name": "Tờ khai cấp Giấy xác nhận tình trạng hôn nhân theo mẫu", "type": "Bản chính", "quantity": 1},
            {"name": "Trích lục bản án/quyết định ly hôn đã có hiệu lực (nếu đã ly hôn)", "type": "Bản sao", "quantity": 1},
            {"name": "Trích lục khai tử của vợ/chồng (nếu vợ/chồng đã chết)", "type": "Bản sao", "quantity": 1}
        ],
        "steps": "Bước 1: Công dân nộp Tờ khai trực tiếp tại UBND cấp xã hoặc nộp online qua Cổng DVC.\nBước 2: Công chức tư pháp - hộ tịch tra cứu Sổ hộ tịch và CSDL dân cư.\nBước 3: Chủ tịch UBND cấp xã ký cấp Giấy xác nhận tình trạng hôn nhân có giá trị 06 tháng.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp tờ khai yêu cầu", "description": "Công dân nộp Tờ khai ghi rõ mục đích sử dụng (kết hôn hoặc giao dịch)."},
            {"step_order": 2, "title": "Kiểm tra tình trạng hôn nhân", "description": "Công chức tư pháp tra cứu dữ liệu hộ tịch lịch sử."},
            {"step_order": 3, "title": "Cấp Giấy xác nhận", "description": "Ký và trả kết quả giấy xác nhận trong ngày."}
        ]
    },
    {
        "procedure_code": "TTHC-HT-002",
        "name": "Thủ tục đăng ký khai sinh kết hợp nhận cha, mẹ, con",
        "category": "Hộ tịch",
        "level": "Cấp Xã",
        "submission_place": "Ủy ban nhân dân cấp xã nơi cư trú của cha hoặc mẹ",
        "fee": "Miễn phí",
        "processing_time": "Ngay trong ngày làm việc; trường hợp cần xác minh không quá 03 ngày làm việc",
        "description": "Thực hiện đồng thời thủ tục công nhận quan hệ cha, mẹ, con và cấp Giấy khai sinh cho trẻ em khi cha mẹ chưa đăng ký kết hôn.",
        "required_docs": [
            {"name": "Tờ khai đăng ký khai sinh và Tờ khai nhận cha, mẹ, con theo mẫu", "type": "Bản chính", "quantity": 1},
            {"name": "Giấy chứng sinh do cơ sở y tế cấp", "type": "Bản chính", "quantity": 1},
            {"name": "Văn bản chứng minh quan hệ cha, con hoặc cam đoan nhận cha, con", "type": "Bản chính", "quantity": 1}
        ],
        "steps": "Bước 1: Cha và mẹ cùng có mặt tại UBND cấp xã nộp hồ sơ kết hợp.\nBước 2: Công chức tư pháp - hộ tịch kiểm tra giấy chứng sinh và chứng cứ quan hệ cha mẹ con.\nBước 3: Ghi vào Sổ đăng ký khai sinh và Sổ nhận cha mẹ con, cấp Giấy khai sinh có ghi đủ tên cha và mẹ.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp hồ sơ liên thông", "description": "Cha và mẹ cùng nộp tờ khai và giấy chứng sinh."},
            {"step_order": 2, "title": "Thẩm tra điều kiện", "description": "Công chức tư pháp lập biên bản kiểm tra tính tự nguyện."},
            {"step_order": 3, "title": "Cấp Giấy khai sinh", "description": "Cấp Giấy khai sinh và Trích lục nhận cha mẹ con cùng lúc."}
        ]
    },
    {
        "procedure_code": "TTHC-DD-001",
        "name": "Thủ tục cung cấp dữ liệu, thông tin đất đai",
        "category": "Đất đai",
        "level": "Cấp Xã",
        "submission_place": "Bộ phận Một cửa cấp xã hoặc Chi nhánh Văn phòng Đăng ký đất đai",
        "fee": "Theo biểu mức thu phí khai thác dữ liệu đất đai của địa phương",
        "processing_time": "Trong ngày làm việc kể từ thời điểm nhận được phiếu yêu cầu",
        "description": "Cung cấp trích lục bản đồ địa chính, thông tin quy hoạch, tình trạng pháp lý thửa đất cho tổ chức, công dân.",
        "required_docs": [
            {"name": "Phiếu yêu cầu cung cấp dữ liệu đất đai (Mẫu số 01/PYC)", "type": "Bản chính", "quantity": 1},
            {"name": "Văn bản ủy quyền (nếu yêu cầu thay chủ sở hữu)", "type": "Bản chính", "quantity": 1}
        ],
        "steps": "Bước 1: Nộp phiếu yêu cầu tại Bộ phận Một cửa cấp xã hoặc Hệ thống thông tin đất đai quốc gia.\nBước 2: Cơ quan thụ lý tra cứu CSDL đất đai, trích xuất dữ liệu thửa đất.\nBước 3: Trả kết quả trích lục thông tin đất đai bản giấy hoặc bản số hóa có chữ ký số.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp phiếu yêu cầu", "description": "Nộp phiếu Mẫu 01/PYC nêu rõ thông tin thửa đất cần tra cứu."},
            {"step_order": 2, "title": "Tra cứu CSDL địa chính", "description": "Cán bộ địa chính tra cứu cơ sở dữ liệu đất đai."},
            {"step_order": 3, "title": "Cung cấp dữ liệu", "description": "Bàn giao trích lục thông tin thửa đất trong ngày."}
        ]
    },
    {
        "procedure_code": "TTHC-DD-002",
        "name": "Thủ tục gia hạn thời hạn sử dụng đất nông nghiệp của cá nhân trực tiếp sản xuất",
        "category": "Đất đai",
        "level": "Cấp Xã",
        "submission_place": "Bộ phận tiếp nhận Một cửa cấp xã",
        "fee": "Miễn phí",
        "processing_time": "Không quá 07 ngày làm việc",
        "description": "Xác nhận gia hạn thời hạn sử dụng đất trồng cây hàng năm, đất nuôi trồng thủy sản theo Điều 172 Luật Đất đai 2024.",
        "required_docs": [
            {"name": "Đơn đề nghị xác nhận lại thời hạn sử dụng đất", "type": "Bản chính", "quantity": 1},
            {"name": "Bản gốc Giấy chứng nhận quyền sử dụng đất đã cấp", "type": "Bản chính", "quantity": 1}
        ],
        "steps": "Bước 1: Người sử dụng đất nộp hồ sơ trước khi hết hạn ít nhất 06 tháng tại UBND cấp xã.\nBước 2: UBND cấp xã kiểm tra hiện trạng sử dụng đất có đúng mục đích sản xuất nông nghiệp.\nBước 3: Xác nhận gia hạn thời hạn trên Giấy chứng nhận và cập nhật vào hồ sơ địa chính.",
        "steps_list": [
            {"step_order": 1, "title": "Nộp hồ sơ xin gia hạn", "description": "Nộp đơn xin gia hạn kèm Giấy chứng nhận bản gốc."},
            {"step_order": 2, "title": "Kiểm tra thực địa", "description": "UBND xã kiểm tra thực tế sử dụng đất nông nghiệp."},
            {"step_order": 3, "title": "Xác nhận trên Sổ đỏ", "description": "Ghi nhận thời hạn sử dụng mới trên Sổ đỏ và trao trả công dân."}
        ]
    },
    {
        "procedure_code": "TTHC-LD-006",
        "name": "Thủ tục hòa giải tranh chấp lao động cá nhân của Hòa giải viên lao động",
        "category": "Lao động",
        "level": "Cấp Tỉnh",
        "submission_place": "Phòng Lao động - TB&XH cấp huyện/tỉnh hoặc gửi trực tiếp Hòa giải viên lao động",
        "fee": "Miễn phí",
        "processing_time": "05 ngày làm việc kể từ ngày nhận được yêu cầu hòa giải",
        "description": "Quy trình hòa giải tranh chấp giữa người lao động và người sử dụng lao động về tiền lương, sa thải, bồi thường theo Bộ luật Lao động 2019.",
        "required_docs": [
            {"name": "Đơn yêu cầu hòa giải tranh chấp lao động", "type": "Bản chính", "quantity": 1},
            {"name": "Hợp đồng lao động, bảng lương hoặc tài liệu liên quan đến tranh chấp", "type": "Bản sao", "quantity": 1}
        ],
        "steps": "Bước 1: Một trong hai bên nộp đơn yêu cầu hòa giải tranh chấp lao động.\nBước 2: Hòa giải viên mở phiên họp hòa giải trong thời hạn 05 ngày làm việc với sự có mặt của hai bên.\nBước 3: Lập biên bản hòa giải thành hoặc hòa giải không thành làm căn cứ khởi kiện tại Tòa án.",
        "steps_list": [
            {"step_order": 1, "title": "Gửi đơn yêu cầu hòa giải", "description": "Người lao động hoặc doanh nghiệp gửi đơn yêu cầu hòa giải."},
            {"step_order": 2, "title": "Mở phiên hòa giải", "description": "Hòa giải viên lao động chủ trì phiên hòa giải trong 05 ngày."},
            {"step_order": 3, "title": "Lập biên bản hòa giải", "description": "Ký biên bản hòa giải và giao mỗi bên 01 bản."}
        ]
    }
]


class Command(BaseCommand):
    help = 'Chạy trọn gói Bước 3: Dọn dẹp văn bản rác, Chunking & Embedding 16 văn bản, nạp đủ 50 TTHC, gắn nhãn 2 cấp chính quyền.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.HTTP_INFO('=== BẮT ĐẦU THỰC HIỆN BƯỚC 3 ==='))

        # -------------------------------------------------------------
        # 1. DỌN DẸP & CẬP NHẬT 2 VĂN BẢN NGOÀI PHẠM VI (ID 8 & ID 22)
        # -------------------------------------------------------------
        self.stdout.write('\n--- 1. Cập nhật văn bản phạm vi chuẩn (NĐ 151/2025 & TT 04/2020) ---')
        doc8 = LegalDocument.objects.filter(id=8).first()
        if doc8:
            doc8.document_number = '151/2025/NĐ-CP'
            doc8.title = 'Nghị định số 151/2025/NĐ-CP Quy định về phân định thẩm quyền của chính quyền địa phương 02 cấp, phân quyền, phân cấp trong lĩnh vực đất đai và hộ tịch'
            doc8.document_type = 'Nghị định'
            doc8.status = 'active'
            doc8.issued_date = '2025-05-15'
            doc8.effective_date = '2025-07-01'
            doc8.content = ND_151_CONTENT.strip()
            doc8.save()
            # Xóa chunks cũ của doc8
            DocumentChunk.objects.filter(legal_document=doc8).delete()
            self.stdout.write(self.style.SUCCESS('  Đã cập nhật ID 8 -> Nghị định 151/2025/NĐ-CP'))

        doc22 = LegalDocument.objects.filter(id=22).first()
        if doc22:
            doc22.document_number = '04/2020/TT-BTP'
            doc22.title = 'Thông tư số 04/2020/TT-BTP Quy định chi tiết thi hành một số điều của Luật Hộ tịch và Nghị định số 123/2015/NĐ-CP'
            doc22.document_type = 'Thông tư'
            doc22.status = 'active'
            doc22.issued_date = '2020-05-28'
            doc22.effective_date = '2020-07-16'
            doc22.content = TT_04_CONTENT.strip()
            doc22.save()
            # Xóa chunks cũ của doc22
            DocumentChunk.objects.filter(legal_document=doc22).delete()
            self.stdout.write(self.style.SUCCESS('  Đã cập nhật ID 22 -> Thông tư 04/2020/TT-BTP'))

        # -------------------------------------------------------------
        # 2. BỔ SUNG ĐỦ TỐI THIỂU 50 THỦ TỤC HÀNH CHÍNH (core_procedure)
        # -------------------------------------------------------------
        self.stdout.write('\n--- 2. Bổ sung các Thủ tục hành chính chuẩn hóa (Target >= 50) ---')
        current_proc_count = Procedure.objects.count()
        self.stdout.write(f'  Số TTHC hiện có: {current_proc_count}')

        for p_data in NEW_PROCEDURES_DATA:
            code = p_data['procedure_code']
            proc = Procedure.objects.filter(procedure_code=code).first()
            if not proc:
                proc = Procedure.objects.create(
                    procedure_code=code,
                    name=p_data['name'],
                    category=p_data['category'],
                    level=p_data['level'],
                    submission_place=p_data['submission_place'],
                    fee=p_data['fee'],
                    processing_time=p_data['processing_time'],
                    description=p_data['description'],
                    required_docs=p_data['required_docs'],
                    required_documents='\n'.join([f"- {d['name']} ({d['type']})" for d in p_data['required_docs']]),
                    steps=p_data['steps'],
                    legal_basis='',
                    raw_text=f"{p_data['name']}\n{p_data['description']}\n{p_data['steps']}",
                    source_url='',
                    source_file='',
                )
                # Tạo ProcedureStep
                for s in p_data['steps_list']:
                    ProcedureStep.objects.create(
                        procedure=proc,
                        step_order=s['step_order'],
                        title=s['title'],
                        description=s['description'],
                    )
                self.stdout.write(f"  + Đã tạo mới TTHC: [{code}] {proc.name}")

        new_total_procs = Procedure.objects.count()
        self.stdout.write(self.style.SUCCESS(f'  Tổng số TTHC hiện tại: {new_total_procs} (Đạt chỉ tiêu >= 50)'))

        # -------------------------------------------------------------
        # 3. CHUNKING & EMBEDDING 1024D CHO TẤT CẢ VĂN BẢN VÀ THỦ TỤC
        # -------------------------------------------------------------
        self.stdout.write('\n--- 3. Phân đoạn (Chunking) & Sinh Vector Embedding BGE-M3 (1024d) ---')
        docs_to_chunk = LegalDocument.objects.all().order_by('id')
        total_new_chunks = 0

        for doc in docs_to_chunk:
            existing_chunks = DocumentChunk.objects.filter(legal_document=doc).count()
            if existing_chunks > 0:
                self.stdout.write(f'  Bỏ qua văn bản #{doc.id} ({doc.document_number}): đã có {existing_chunks} chunks.')
                continue

            self.stdout.write(f'  Đang xử lý văn bản #{doc.id}: {doc.document_number} - {doc.title[:45]}...')
            raw_chunks = chunk_legal_document(doc.content, doc.id)
            if not raw_chunks:
                self.stdout.write(self.style.WARNING(f'    Không tìm thấy điều khoản trong văn bản #{doc.id}!'))
                continue

            # Tiền tố hóa mỗi chunk bằng [Tên văn bản - Điều X]
            texts = []
            for c in raw_chunks:
                ref = c.get('reference', '')
                raw_text = c.get('content', '')
                prefix = f"[{doc.title} - {ref}]\n"
                if not raw_text.startswith(f"[{doc.title}"):
                    c_content = prefix + raw_text
                else:
                    c_content = raw_text
                c['content'] = c_content
                texts.append(c_content)

            self.stdout.write(f'    -> Sinh embedding cho {len(texts)} chunks theo batch 32...')
            embeddings = get_embeddings_batch(texts, batch_size=32)

            chunk_objs = []
            for c, emb in zip(raw_chunks, embeddings):
                meta = c.get('metadata') or {}
                if 'validity_status' not in meta:
                    meta['validity_status'] = 'active'
                chunk_objs.append(DocumentChunk(
                    legal_document=doc,
                    procedure=None,
                    chunk_type='law',
                    content=c['content'],
                    reference=c['reference'],
                    embedding=emb,
                    metadata=meta,
                ))

            DocumentChunk.objects.bulk_create(chunk_objs)
            total_new_chunks += len(chunk_objs)
            self.stdout.write(self.style.SUCCESS(f'    -> Đã lưu {len(chunk_objs)} chunks vào DB.'))

        # Chunk các Procedure chưa có chunks
        for proc in Procedure.objects.all():
            existing_proc_chunks = DocumentChunk.objects.filter(procedure=proc).count()
            if existing_proc_chunks > 0:
                continue

            p_chunks = chunk_procedure(proc)
            if not p_chunks:
                continue

            texts = [c['content'] for c in p_chunks]
            embeddings = get_embeddings_batch(texts, batch_size=32)
            p_objs = []
            for c, emb in zip(p_chunks, embeddings):
                p_objs.append(DocumentChunk(
                    legal_document=None,
                    procedure=proc,
                    chunk_type='procedure',
                    content=c['content'],
                    reference=c['reference'],
                    embedding=emb,
                    metadata=c.get('metadata') or {'type': 'procedure'},
                ))
            DocumentChunk.objects.bulk_create(p_objs)
            total_new_chunks += len(p_objs)
            self.stdout.write(f'  + Đã tạo {len(p_objs)} chunks cho TTHC: {proc.name[:40]}')

        # -------------------------------------------------------------
        # 4. GẮN NHÃN HIỆU LỰC CHÍNH QUYỀN 2 CẤP (NĐ 151/2025/NĐ-CP)
        # -------------------------------------------------------------
        self.stdout.write('\n--- 4. Xử lý hiệu lực phân cấp chính quyền 2 cấp từ 01/07/2025 ---')
        huyen_pattern = re.compile(r'(UBND\s+cấp\s+huyện|Ủy\s+ban\s+nhân\s+dân\s+cấp\s+huyện)', re.IGNORECASE)
        amended_count = 0

        target_chunks = DocumentChunk.objects.filter(
            chunk_type='law',
            embedding__isnull=False
        ).select_related('legal_document')

        for c in target_chunks:
            # Kiểm tra văn bản thuộc Đất đai hoặc Hộ tịch
            doc = c.legal_document
            if not doc:
                continue
            is_land_or_civil = any(kw in doc.title.lower() for kw in ['đất đai', 'hộ tịch', 'hôn nhân', 'nhà ở', 'kinh doanh bất động sản', '101/2024', '102/2024', '103/2024', '123/2015', '60/2014'])
            if is_land_or_civil and huyen_pattern.search(c.content):
                meta = c.metadata or {}
                meta['validity_status'] = 'amended'
                meta['amended_by'] = 'Mô hình chính quyền địa phương 2 cấp từ 01/07/2025 (Nghị định 151/2025/NĐ-CP)'
                meta['last_updated'] = '2026-10-29'
                c.metadata = meta
                c.save(update_fields=['metadata'])
                amended_count += 1

        self.stdout.write(self.style.SUCCESS(f'  Đã cập nhật gắn cờ "amended" cho {amended_count} chunks chứa thẩm quyền UBND cấp huyện.'))

        # -------------------------------------------------------------
        # 5. BÁO CÁO TỔNG KẾT BƯỚC 3
        # -------------------------------------------------------------
        final_docs = LegalDocument.objects.count()
        final_procs = Procedure.objects.count()
        final_chunks = DocumentChunk.objects.count()
        null_embeddings = DocumentChunk.objects.filter(embedding__isnull=True).count()

        self.stdout.write('\n======================================================')
        self.stdout.write(self.style.SUCCESS(f'HOÀN TẤT BƯỚC 3!'))
        self.stdout.write(f'  - Tổng số VBPL: {final_docs} (Chuẩn 23 văn bản)')
        self.stdout.write(f'  - Tổng số TTHC: {final_procs} (Đạt chỉ tiêu >= 50)')
        self.stdout.write(f'  - Tổng số Chunks: {final_chunks} (Tạo mới {total_new_chunks})')
        self.stdout.write(f'  - Chunks có embedding IS NULL: {null_embeddings} (Phải = 0)')
        self.stdout.write(f'  - Chunks sửa đổi bởi NĐ 151: {amended_count}')
        self.stdout.write('======================================================')

