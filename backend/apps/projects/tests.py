from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.projects.models import Project


class ProjectCRUDTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", email="owner@example.test", password="Sup3r-Secret-!xd")
        self.other = User.objects.create_user(username="other", email="other@example.test", password="Sup3r-Secret-!xd")
        self.project = Project.objects.create(
            owner=self.owner,
            title="Atlas",
            tagline="Une carte des idées.",
            description="Prototype de démonstration.",
            status=Project.Status.BUILDING,
            stack="Django · CSS",
        )

    @staticmethod
    def form_data(**overrides):
        data = {
            "title": "Nouveau projet",
            "tagline": "Une accroche claire.",
            "description": "Une description suffisamment longue pour le formulaire.",
            "status": Project.Status.IDEA,
            "stack": "Django · Alpine.js",
            "link": "",
            "accent": Project.Accent.CYAN,
        }
        data.update(overrides)
        return data

    def test_slug_is_generated(self):
        self.assertEqual(self.project.slug, "atlas")
        self.assertEqual(self.project.stack_list, ["Django", "CSS"])

    def test_list_search(self):
        response = self.client.get(reverse("projects:list"), {"q": "atlas"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Atlas")
        self.assertEqual(list(response.context["projects"]), [self.project])

    def test_create_sets_owner(self):
        self.client.force_login(self.other)
        response = self.client.post(reverse("projects:create"), self.form_data())

        self.assertEqual(response.status_code, 302)
        created = Project.objects.get(slug="nouveau-projet")
        self.assertEqual(created.owner, self.other)

    def test_owner_can_update(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("projects:update", args=[self.project.slug]),
            self.form_data(title="Atlas v2"),
        )

        self.assertEqual(response.status_code, 302)
        self.project.refresh_from_db()
        self.assertEqual(self.project.title, "Atlas v2")

    def test_other_user_cannot_update(self):
        self.client.force_login(self.other)
        response = self.client.get(
            reverse("projects:update", args=[self.project.slug])
        )

        self.assertEqual(response.status_code, 403)

    def test_owner_can_delete(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("projects:delete", args=[self.project.slug])
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
