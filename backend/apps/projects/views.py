from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from apps.projects.forms import ProjectForm
from apps.projects.models import Project


class ProjectListView(ListView):
    model = Project
    template_name = "projects/project_list.html"
    context_object_name = "projects"
    paginate_by = 9

    def get_queryset(self):
        queryset = Project.objects.select_related("owner").order_by("-created_at")
        query = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "")

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(tagline__icontains=query)
                | Q(description__icontains=query)
                | Q(stack__icontains=query)
            )
        if status in Project.Status.values:
            queryset = queryset.filter(status=status)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = self.request.GET.get("q", "").strip()
        context["status"] = self.request.GET.get("status", "")
        context["statuses"] = Project.Status.choices
        return context


class ProjectDetailView(DetailView):
    model = Project
    template_name = "projects/project_detail.html"
    context_object_name = "project"


class ProjectCreateView(LoginRequiredMixin, CreateView):
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"
    context_object_name = "project"

    def form_valid(self, form):
        form.instance.owner = self.request.user
        messages.success(self.request, "Projet créé. Bravo ! ⚡")
        return super().form_valid(form)


class OwnerRequiredMixin(UserPassesTestMixin):
    """Seul le propriétaire (ou un staff) peut modifier/supprimer."""

    def test_func(self):
        project = self.get_object()
        return project.owner_id == self.request.user.pk or self.request.user.is_staff


class ProjectUpdateView(LoginRequiredMixin, OwnerRequiredMixin, UpdateView):
    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"
    context_object_name = "project"

    def form_valid(self, form):
        messages.success(self.request, "Projet mis à jour.")
        return super().form_valid(form)


class ProjectDeleteView(LoginRequiredMixin, OwnerRequiredMixin, DeleteView):
    model = Project
    template_name = "projects/project_confirm_delete.html"
    context_object_name = "project"
    success_url = reverse_lazy("projects:list")

    def delete(self, request, *args, **kwargs):
        messages.success(self.request, "Projet supprimé.")
        return super().delete(request, *args, **kwargs)
