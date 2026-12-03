from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from apps.accounts.models import User


@admin.register(User)
class AccountUserAdmin(UserAdmin):
    add_fieldsets = UserAdmin.add_fieldsets + (("Compte Mobi’501", {"fields": ("email", "role")}),)
    fieldsets = UserAdmin.fieldsets + (("Compte Mobi’501", {"fields": ("role",)}),)
    list_display = (*UserAdmin.list_display, "role")
    list_filter = (*UserAdmin.list_filter, "role")

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
