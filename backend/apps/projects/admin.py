from django.contrib import admin

from apps.projects.models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "status", "accent", "created_at")
    list_filter = ("status", "accent", "created_at")
    search_fields = ("title", "tagline", "stack")
    prepopulated_fields = {"slug": ("title",)}
