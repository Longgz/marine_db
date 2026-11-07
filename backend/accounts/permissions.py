from rest_framework.permissions import BasePermission, SAFE_METHODS


def role_permission(check, safe_for_all=False):
    """Tạo permission theo vai trò. check(user) -> bool. safe_for_all: GET/HEAD cho mọi người đã đăng nhập."""
    class _P(BasePermission):
        def has_permission(self, request, view):
            u = request.user
            if not (u and u.is_authenticated):
                return False
            if safe_for_all and request.method in SAFE_METHODS:
                return True
            return bool(check(u))
    return _P

IsEditor = role_permission(lambda u: u.is_editor)
IsReviewer = role_permission(lambda u: u.is_reviewer)
IsAdminRole = role_permission(lambda u: u.is_admin_role)
AdminWriteElseRead = role_permission(lambda u: u.is_admin_role, safe_for_all=True)
EditorWriteElseRead = role_permission(lambda u: u.is_editor, safe_for_all=True)
