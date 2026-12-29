from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from apps.staff.services import ban_message, staff_of

from . import services, tokens
from .models import Account, RefreshToken
from .serializers import LoginSerializer, RegisterSerializer, ResetPasswordSerializer, TokenSerializer


def client_ip(request) -> str | None:
    return BaseThrottle().get_ident(request) or None  # honours NUM_PROXIES


def session_response(account: Account, refresh: str) -> Response:
    response = Response(
        {"access": tokens.issue_access_token(account), "username": account.username, "permissions": sorted(staff_of(account.pk).permissions)}
    )
    response.set_cookie(
        settings.REFRESH_COOKIE,
        refresh,
        max_age=int(settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
        path="/api/auth",
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite="Strict",
    )
    return response


class PublicView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def validated(self, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data


class RegisterView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        services.register(**self.validated(RegisterSerializer))
        return Response({"detail": "Check your email to activate your account."}, status=status.HTTP_201_CREATED)


class VerifyEmailView(PublicView):
    def post(self, request):
        if not services.verify_email(self.validated(TokenSerializer)["token"]):
            return Response({"detail": "This link is invalid or has expired."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Email confirmed. You can log in now."})


class ResendVerificationView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email"

    def post(self, request):
        login = str(request.data.get("login", ""))[:254]
        account = Account.objects.filter(Q(username__iexact=login) | Q(email__iexact=login), email_verified_at=None).first()
        if account:
            services.send_verification_email(account)
        return Response({"detail": "If that account needs confirming, a new link is on its way."})


class ForgotPasswordView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reset"

    def post(self, request):
        login = str(request.data.get("login", ""))[:254]
        account = Account.objects.filter(Q(username__iexact=login) | Q(email__iexact=login), is_active=True, cpu="").first()
        if account:
            services.send_reset_email(account)
        return Response({"detail": "If that account exists, a link to choose a new password is on its way."})


class ResetPasswordView(PublicView):
    def post(self, request):
        data = self.validated(ResetPasswordSerializer)
        try:
            done = services.reset_password(data["token"], data["password"])
        except DjangoValidationError as error:
            return Response({"password": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        if not done:
            return Response({"detail": "This link is invalid or has expired."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Your new password is set. You can log in now."})


class LoginView(PublicView):
    def post(self, request):
        data = self.validated(LoginSerializer)
        ip = client_ip(request)
        try:
            account = services.check_login(data["login"], data["password"], ip)
        except services.TooManyAttempts:
            return Response(
                {"detail": "Too many failed attempts. Try again in 15 minutes."}, status=status.HTTP_429_TOO_MANY_REQUESTS
            )
        if account is None:
            return Response({"detail": "Wrong username or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if account.email_verified_at is None:
            return Response(
                {"detail": "Confirm your email before logging in.", "code": "email_unverified"},
                status=status.HTTP_403_FORBIDDEN,
            )
        if banned := ban_message(account.pk):
            return Response({"detail": banned, "code": "banned"}, status=status.HTTP_403_FORBIDDEN)
        return session_response(
            account, tokens.issue_refresh_token(account, ip, request.headers.get("User-Agent", ""))
        )


class RefreshView(PublicView):
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE)
        rotated = raw and tokens.rotate_refresh_token(raw, client_ip(request), request.headers.get("User-Agent", ""))
        if not rotated or ban_message(rotated[0].pk):
            return Response({"detail": "Not logged in."}, status=status.HTTP_401_UNAUTHORIZED)
        return session_response(*rotated)


class LogoutView(PublicView):
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE)
        token = raw and RefreshToken.objects.filter(token_hash=tokens.hash_token(raw)).first()
        if token:
            tokens.revoke_family(token.family_id)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        response.delete_cookie(settings.REFRESH_COOKIE, path="/api/auth", samesite="Strict")
        return response
