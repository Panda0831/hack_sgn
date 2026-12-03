import logging

from django.contrib import messages
from django.urls import reverse, reverse_lazy
from django.views.generic import FormView

from apps.core.forms import ContactForm
from apps.projects.models import Project

logger = logging.getLogger(__name__)


class LandingView(FormView):
    """Landing page principale, avec formulaire de contact intégré."""

    template_name = "core/landing.html"
    form_class = ContactForm
    success_url = reverse_lazy("core:landing")

    def get_success_url(self):
        return f"{reverse('core:landing')}#contact"

    def form_valid(self, form):
        # Point d'extension : brancher ici un envoi d'e-mail, un webhook Slack, etc.
        logger.info(
            "Demande de contact : %s <%s> (%s)",
            form.cleaned_data["name"],
            form.cleaned_data["email"],
            form.cleaned_data["service"],
        )
        messages.success(
            self.request,
            "Message reçu ! Nous revenons vers vous très vite. ⚡",
        )
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        projects = Project.objects.select_related("owner").order_by("-created_at")
        context["projects"] = projects[:3]
        context["projects_count"] = projects.count()
        context["marquee_repeats"] = range(4)
        return context
