from django.urls import path
from chatbot import views

app_name = 'chatbot'

urlpatterns = [
    # Giao diện chính (Dual-mode: Chat AI + RAG Inspector)
    path('', views.index_view, name='index'),
    
    # API tra cứu chi tiết (Dành cho Inspector & Soi luồng RAG)
    path('api/query/', views.query_api, name='query_api'),
    
    # API Chat Streaming (Server-Sent Events)
    path('api/chat/stream/', views.chat_stream_api, name='chat_stream_api'),
    
    # API Quản lý phiên trò chuyện (Chat Sessions & Memory)
    path('api/chat/sessions/', views.sessions_list_api, name='sessions_list_api'),
    path('api/chat/sessions/new/', views.create_session_api, name='create_session_api'),
    path('api/chat/sessions/<str:session_id>/', views.session_detail_api, name='session_detail_api'),
    path('api/chat/sessions/<str:session_id>/delete/', views.delete_session_api, name='delete_session_api'),
    
    # API Lấy chi tiết căn cứ pháp lý (Citation Drawer)
    path('api/chat/chunks/<int:chunk_id>/', views.chunk_detail_api, name='chunk_detail_api'),
    
    # API Đánh giá phản hồi (Like/Dislike Message Feedback)
    path('api/chat/messages/<int:message_id>/feedback/', views.message_feedback_api, name='message_feedback_api'),
]
