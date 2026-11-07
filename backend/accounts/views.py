from django.contrib.auth import authenticate
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response


def user_json(u):
    return {"id": u.id, "username": u.username, "ho_ten": u.get_full_name() or u.username, "role": u.role}


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    u = authenticate(username=request.data.get("username", ""), password=request.data.get("password", ""))
    if not u or not u.is_active:
        return Response({"detail": "Sai tên đăng nhập hoặc mật khẩu."}, status=400)
    token, _ = Token.objects.get_or_create(user=u)
    return Response({"token": token.key, "user": user_json(u)})


@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(user_json(request.user))
