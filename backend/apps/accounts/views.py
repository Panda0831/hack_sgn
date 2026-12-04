from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.core.exceptions import PermissionDenied
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from apps.accounts.forms import SignUpForm
from apps.projects.models import Project


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("accounts:profile")

    def post(self, request, *args, **kwargs):
        raise PermissionDenied("La création de comptes est réservée à l’administration.")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Bienvenue ! Ton compte est prêt. 🎉")
        return response


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Bon retour, {self.request.user.username} !")
        return response


class LogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("core:landing")


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        my_projects = Project.objects.filter(owner=self.request.user).order_by("-created_at")
        context["my_projects"] = my_projects
        context["building_count"] = my_projects.filter(
            status=Project.Status.BUILDING
        ).count()
        return context


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Mot de passe mis à jour.")
        return response
