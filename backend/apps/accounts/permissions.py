from rest_framework.permissions import BasePermission

from .models import Role


def _role_permission(name, *roles):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in roles)

    return type(name, (BasePermission,), {"has_permission": has_permission})


IsSuperAdmin = _role_permission("IsSuperAdmin", Role.SUPER_ADMIN)
IsPetugasKantin = _role_permission("IsPetugasKantin", Role.PETUGAS_KANTIN)
IsTablet = _role_permission("IsTablet", Role.TABLET)
IsSuperAdminOrPetugas = _role_permission(
    "IsSuperAdminOrPetugas", Role.SUPER_ADMIN, Role.PETUGAS_KANTIN
)
