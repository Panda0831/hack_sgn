from django.urls import path

from apps.accounts import api

app_name = "accounts_api"
urlpatterns = [
    path("auth/register/", api.RegisterView.as_view(), name="register"),
    path("auth/login/", api.LoginView.as_view(), name="login"),
    path("auth/refresh/", api.RefreshView.as_view(), name="refresh"),
    path("auth/me/", api.MeView.as_view(), name="me"),
    path("auth/password-reset/request/", api.PasswordResetRequestView.as_view(), name="password-reset-request"),
    path("auth/password-reset/confirm/", api.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("auth/admin/users/", api.AdminUserListCreateView.as_view(), name="admin-users"),
    path("auth/admin/users/<uuid:pk>/", api.AdminUserDetailView.as_view(), name="admin-user-detail"),
]
