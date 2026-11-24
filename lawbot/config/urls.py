"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include

from chatbot import admin_guard

admin_guard.install(admin.site)   # khóa IP sau 5 lần đăng nhập sai, như API /api/admin/login/

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('chatbot.urls')),
]

# Tùy biến thương hiệu cho trang Quản trị Django
admin.site.site_header = "⚖️ LawBot AI - Cổng Quản Trị Hệ Thống Trợ Lý Pháp Lý"
admin.site.site_title = "LawBot AI Admin"
admin.site.index_title = "Bảng Điều Khiển Quản Trị Tri Thức & Hệ Thống RAG"

