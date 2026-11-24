"""
Chặn dò mật khẩu ở trang đăng nhập Django Admin (/admin/login/).

API đăng nhập quản trị (/api/admin/login/) đã khóa IP sau 5 lần sai trong 15 phút; trang /admin/login/ mặc định
của Django thì không giới hạn. Hàm dưới bọc AdminSite.login, dùng chung bộ đếm 'rl:login_fail:<ip>' với API nên
sai ở trang này hay ở API đều cộng vào cùng một giới hạn.
"""
from django.core.cache import cache
from django.http import HttpResponse


def install(site):
    from chatbot.views import (get_client_ip, hit_rate_limit, login_blocked, format_wait,
                               LIMIT_LOGIN_FAILURES, LOGIN_FAILURE_WINDOW)
    original_login = site.login

    def guarded_login(request, extra_context=None):
        if request.method != 'POST':
            return original_login(request, extra_context)
        ip = get_client_ip(request)
        blocked, retry_after = login_blocked(ip)
        if blocked:
            resp = HttpResponse(f'Đăng nhập sai quá {LIMIT_LOGIN_FAILURES} lần. Vui lòng thử lại sau '
                                f'{format_wait(retry_after)}.', status=429, content_type='text/plain; charset=utf-8')
            resp['Retry-After'] = str(retry_after)
            return resp
        response = original_login(request, extra_context)
        key = f'rl:login_fail:{ip}'
        if request.user.is_authenticated and request.user.is_staff:
            cache.delete_many([key, f'{key}:start'])
        else:
            hit_rate_limit(key, LIMIT_LOGIN_FAILURES, LOGIN_FAILURE_WINDOW)
        return response

    site.login = guarded_login
