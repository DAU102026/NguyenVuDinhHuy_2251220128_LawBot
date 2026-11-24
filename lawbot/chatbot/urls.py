"""
URL configuration for LawBot AI Chatbot & REST API.
Danh mục 24 API theo Bảng 3.3 trong Đề cương luận văn.
"""

from django.urls import path
from chatbot import views

app_name = 'chatbot'

urlpatterns = [
    # =================================================================
    # NHÓM API NGƯỜI DÂN & CÔNG DÂN (CITIZEN & PUBLIC APIS: 1, 2, 4 - 13)
    # =================================================================
    
    # API 1: Health check & Service info (AllowAny)
    path('', views.index_view, name='index'),
    
    # API 2: Hỏi đáp pháp luật trực tiếp dạng Streaming SSE (SessionToken)
    path('api/chat/stream/', views.chat_stream_api, name='chat_stream_api'),
    
    # API 4: Danh sách phiên hội thoại theo X-Session-Token
    path('api/chat/sessions/', views.sessions_list_api, name='sessions_list_api'),
    
    # API 5: Tạo phiên hội thoại mới (AllowAny / IP Throttled 5/giờ)
    path('api/chat/sessions/new/', views.create_session_api, name='create_session_api'),
    
    # API 6: Chi tiết lịch sử phiên & API 7: Đổi tiêu đề phiên
    path('api/chat/sessions/<str:session_id>/', views.session_detail_api, name='session_detail_api'),
    
    # API 8: Xóa phiên hội thoại (SessionToken)
    path('api/chat/sessions/<str:session_id>/delete/', views.delete_session_api, name='delete_session_api'),
    
    # API 9: Đọc toàn văn điều luật trong Citation Drawer (AllowAny)
    path('api/chat/chunks/<int:chunk_id>/', views.chunk_detail_api, name='chunk_detail_api'),
    
    # API 10: Đánh giá Like/Dislike tin nhắn (SessionToken - bắt buộc kiểm tra quyền sở hữu)
    path('api/chat/messages/<int:message_id>/feedback/', views.message_feedback_api, name='message_feedback_api'),

    # Trạng thái máy chủ, CSDL và Gemini cho nút "Trực tuyến" trên giao diện (AllowAny, không gọi Gemini)
    path('api/health/', views.health_api, name='health_api'),
    
    # API 11: Tra cứu danh sách TTHC có lọc category, level, q (AllowAny)
    path('api/procedures/', views.procedures_list_api, name='procedures_list_api'),
    
    # API 12: Chi tiết TTHC: quy trình các bước & checklist hồ sơ (AllowAny)
    path('api/procedures/<int:procedure_id>/', views.procedure_detail_api, name='procedure_detail_api'),
    
    # API 13: Góp ý hệ thống chung ẩn danh (AllowAny)
    path('api/feedback/', views.feedback_create_api, name='feedback_create_api'),

    # =================================================================
    # NHÓM API QUẢN TRỊ VIÊN & THỰC NGHIỆM (ADMIN APIS: 3, 14 - 24)
    # =================================================================
    
    # API 3: Soi luồng RAG chuyên sâu cho Inspector Dashboard (IsAdminUser)
    path('api/query/', views.query_api, name='query_api'),
    
    # API 14: Đăng nhập Admin, cấp JWT token (AllowAny)
    path('api/admin/login/', views.admin_login_api, name='admin_login_api'),
    
    # API 15: Tải lên VBPL & Embedding theo batch (IsAdminUser)
    path('api/admin/documents/upload/', views.admin_document_upload_api, name='admin_document_upload_api'),
    
    # API 16: Cập nhật hiệu lực VBPL cấp văn bản (IsAdminUser)
    path('api/admin/documents/<int:document_id>/validity/', views.admin_document_validity_api, name='admin_document_validity_api'),
    
    # API 17: Cập nhật hiệu lực chunk cấp điều khoản (IsAdminUser)
    path('api/admin/chunks/<int:chunk_id>/validity/', views.admin_chunk_validity_api, name='admin_chunk_validity_api'),
    
    # API 18: Thêm mới TTHC (IsAdminUser)
    path('api/admin/procedures/', views.admin_procedure_create_api, name='admin_procedure_create_api'),
    
    # API 19: Chỉnh sửa TTHC (IsAdminUser)
    path('api/admin/procedures/<int:procedure_id>/', views.admin_procedure_update_api, name='admin_procedure_update_api'),
    
    # API 20: Quản lý câu hỏi chưa trả lời được (IsAdminUser)
    path('api/admin/unanswered-questions/', views.admin_unanswered_questions_api, name='admin_unanswered_questions_api'),
    path('api/admin/unanswered-questions/<int:message_id>/', views.admin_unanswered_questions_api, name='admin_unanswered_question_update_api'),
    
    # API 21: Thống kê hệ thống & Cảnh báo >90 ngày chưa rà soát (IsAdminUser)
    path('api/admin/system-stats/', views.admin_system_stats_api, name='admin_system_stats_api'),
    
    # API 22: Danh sách văn bản luật Admin phân trang & tìm kiếm (IsAdminUser)
    path('api/admin/documents/', views.admin_documents_list_api, name='admin_documents_list_api'),
    
    # API 23: Sửa VBPL & API 24: Xóa VBPL cascade chunks (IsAdminUser)
    path('api/admin/documents/<int:document_id>/', views.admin_document_detail_api, name='admin_document_detail_api'),
]
