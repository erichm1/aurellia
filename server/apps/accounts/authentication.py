from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from apps.staff.services import ban_message

from .models import Account
from .tokens import read_access_token


class AccessTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if len(parts) != 2 or parts[0].lower() != b"bearer":
            return None
        account_id = read_access_token(parts[1].decode("latin-1"))
        account = Account.objects.filter(pk=account_id, is_active=True).first() if account_id else None
        if account is None:
            raise AuthenticationFailed("Your session has expired. Please log in again.")
        if banned := ban_message(account.pk):
            raise AuthenticationFailed(banned)
        return account, None

    def authenticate_header(self, request):
        return "Bearer"  # makes DRF answer 401 rather than 403
