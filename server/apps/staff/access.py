"""What every staff-only view has in common."""

from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework.views import APIView

from apps.accounts.views import client_ip

from . import services
from .roles import PERMISSIONS, Staff


class MayDoThis(BasePermission):
    def has_permission(self, request, view):
        permission = view.permission
        return view.staff.may(permission if isinstance(permission, str) else permission.get(request.method, ""))


class StaffView(APIView):
    """`permission` is one key from roles.py, or one for each method."""

    permission: str | dict[str, str]
    permission_classes = [*APIView.permission_classes, MayDoThis]

    def one_of(self, known: dict[str, str], name: str) -> str:
        """Looks up a name from the address."""
        if name not in known:
            raise NotFound
        return known[name]

    @property
    def staff(self) -> Staff:
        if not hasattr(self, "_staff"):
            self._staff = services.staff_of(self.request.user.pk)
        return self._staff

    def require(self, permission: str) -> None:
        if not self.staff.may(permission):
            raise PermissionDenied(f"Your role does not allow this: {PERMISSIONS[permission].lower()}.")

    def require_rank(self, account_id: int, or_self: bool = False) -> None:
        """Staff only act on people whose rank is below their own."""
        if or_self and account_id == self.request.user.pk:
            return
        if not self.staff.outranks(services.staff_of(account_id)):
            raise PermissionDenied("You can only do this to somebody whose rank is below yours.")

    @property
    def signature(self) -> dict:
        """Who is asking, for commands and the audit log."""
        return {"actor": self.request.user, "ip": client_ip(self.request)}
