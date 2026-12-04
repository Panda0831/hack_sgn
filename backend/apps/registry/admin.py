from django import forms
from django.contrib import admin
from django.utils import timezone

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.registry.models import (
    Assignment,
    CertificateTemplate,
    Decision,
    Document,
    Driver,
    Owner,
    Status,
    ValidationAudit,
    Vehicle,
)
from apps.registry.services import update_vehicle, validate_registry_object
from apps.registry.storage import validate_upload


class DecisionForm(forms.ModelForm):
    decision = forms.ChoiceField(
        choices=[("", "Conserver la décision actuelle"), *Decision.choices], required=False
    )
    reason = forms.CharField(max_length=500, required=False, label="Motif")

    def clean(self):
        cleaned = super().clean()
        # The Django admin wraps change forms in an atomic transaction.
        self.instance = type(self.instance).objects.select_for_update().get(pk=self.instance.pk)
        decision = cleaned.get("decision")
        if decision:
            if self.instance.status != Status.PENDING:
                raise forms.ValidationError("Ce dossier a déjà été traité.")
            if decision == Decision.REJECT and not cleaned.get("reason", "").strip():
                self.add_error("reason", "Un motif est obligatoire en cas de refus.")
            if (
                isinstance(self.instance, Document)
                and decision == Decision.APPROVE
                and self.instance.expires_on < timezone.now().date()
            ):
                raise forms.ValidationError("Un document expiré ne peut être approuvé.")
        return cleaned


class VehicleDecisionForm(DecisionForm):
    photo_upload = forms.FileField(
        required=False, label="Nouvelle photo privée", widget=forms.FileInput
    )

    def clean_photo_upload(self):
        photo = self.cleaned_data.get("photo_upload")
        if photo:
            validate_upload(photo, images_only=True)
        return photo


class RegistryDecisionAdmin(admin.ModelAdmin):
    form = DecisionForm
    actions = None

    def get_readonly_fields(self, request, obj=None):
        return [
            field.name for field in self.model._meta.fields
            if field.name not in {"file", "photo"}
        ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return (
            super().has_change_permission(request, obj)
            and get_user_role(request.user) in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)
        )

    def save_model(self, request, obj, form, change):
        if isinstance(obj, Vehicle) and form.cleaned_data.get("photo_upload"):
            obj = update_vehicle(actor=request.user, vehicle=obj, photo=form.cleaned_data["photo_upload"])
        if form.cleaned_data.get("decision"):
            validate_registry_object(
                obj=obj, actor=request.user, decision=form.cleaned_data["decision"],
                reason=form.cleaned_data.get("reason", ""),
            )


@admin.register(Owner)
class OwnerAdmin(RegistryDecisionAdmin):
    list_display = ("id", "user", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__email",)


@admin.register(Driver)
class DriverAdmin(RegistryDecisionAdmin):
    list_display = ("id", "user", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__email",)


@admin.register(Vehicle)
class VehicleAdmin(RegistryDecisionAdmin):
    form = VehicleDecisionForm
    list_display = ("registration_number", "type", "owner", "status", "created_at")
    list_filter = ("status", "type")
    search_fields = ("registration_number", "owner__user__email")
    exclude = ("photo",)


@admin.register(Document)
class DocumentAdmin(RegistryDecisionAdmin):
    list_display = ("id", "type", "status", "expires_on", "created_at")
    list_filter = ("status", "type")
    search_fields = ("id", "vehicle__registration_number", "driver__user__email")
    exclude = ("file",)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CertificateTemplate)
class CertificateTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "document_type",
        "version",
        "validity_days",
        "is_approved",
        "is_active",
    )
    list_filter = ("document_type", "is_approved", "is_active")
    search_fields = ("version",)
    readonly_fields = ("approved_by", "approved_at")

    def save_model(self, request, obj, form, change):
        if obj.is_approved:
            if obj.approved_at is None:
                obj.approved_at = timezone.now()
                obj.approved_by = request.user
        else:
            obj.approved_at = None
            obj.approved_by = None
        super().save_model(request, obj, form, change)


@admin.register(Assignment)
class AssignmentAdmin(ReadOnlyAdmin):
    list_display = ("id", "vehicle", "driver", "starts_at", "ends_at")
    list_filter = ("vehicle__type",)
    search_fields = ("vehicle__registration_number", "driver__user__email")


@admin.register(ValidationAudit)
class ValidationAuditAdmin(ReadOnlyAdmin):
    list_display = ("entity_type", "entity_id", "decision", "actor", "created_at")
    list_filter = ("entity_type", "decision")
    search_fields = ("entity_id", "actor__email")
