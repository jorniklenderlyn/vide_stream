"""SQLAlchemy Admin (sqladmin) back-office, restricted to admin users.

Reuses the Casdoor session cookie for auth: a request is allowed into /admin
only if the cookie holds a valid JWT whose user resolves to the admin role.
"""
from __future__ import annotations

from casbin_sqlalchemy_adapter import CasbinRule
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse

from .auth import sdk
from .config import settings
from .db import engine
from .models import Payment, User, Video


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:  # noqa: D401 - unused (we use Casdoor)
        return False

    async def logout(self, request: Request) -> bool:
        return True

    async def authenticate(self, request: Request):
        token = request.cookies.get(settings.session_cookie_name)
        if not token:
            return RedirectResponse(request.url_for("auth_login"), status_code=302)
        try:
            claims = sdk().parse_jwt_token(token)
        except Exception:
            return RedirectResponse(request.url_for("auth_login"), status_code=302)

        name = (claims.get("name") or "").lower()
        email = (claims.get("email") or "").lower()
        if name in settings.admin_user_set or email in settings.admin_user_set:
            return True
        # Authenticated but not an admin.
        return RedirectResponse(settings.frontend_url, status_code=302)


class UserAdmin(ModelView, model=User):
    column_list = [User.id, User.name, User.email, User.role, User.created_at]
    column_searchable_list = [User.name, User.email]
    name = "User"
    name_plural = "Users"
    icon = "fa-solid fa-user"


class VideoAdmin(ModelView, model=Video):
    column_list = [Video.id, Video.title, Video.owner_id, Video.price_cents, Video.status, Video.size]
    column_searchable_list = [Video.title]
    name = "Video"
    name_plural = "Videos"
    icon = "fa-solid fa-film"


class PaymentAdmin(ModelView, model=Payment):
    column_list = [Payment.id, Payment.user_id, Payment.video_id, Payment.amount_cents, Payment.status, Payment.created_at]
    name = "Payment"
    name_plural = "Payments"
    icon = "fa-solid fa-credit-card"


class CasbinRuleAdmin(ModelView, model=CasbinRule):
    column_list = [CasbinRule.id, CasbinRule.ptype, CasbinRule.v0, CasbinRule.v1, CasbinRule.v2]
    name = "Casbin Rule"
    name_plural = "Casbin Policies"
    icon = "fa-solid fa-lock"


def mount_admin(app) -> None:
    admin = Admin(
        app,
        engine,
        authentication_backend=AdminAuth(secret_key=settings.session_secret),
        title="StreamS3 Admin",
    )
    admin.add_view(UserAdmin)
    admin.add_view(VideoAdmin)
    admin.add_view(PaymentAdmin)
    admin.add_view(CasbinRuleAdmin)
