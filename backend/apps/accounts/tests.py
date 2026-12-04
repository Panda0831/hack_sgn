from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User


class AccountTests(TestCase):
    def test_public_signup_is_disabled(self):
        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "hacker",
                "email": "hacker@example.com",
                "password1": "Sup3r-Secret-!xd",
                "password2": "Sup3r-Secret-!xd",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="hacker").exists())

    def test_profile_requires_login(self):
        response = self.client.get(reverse("accounts:profile"))
        expected = f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"

        self.assertRedirects(response, expected)

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bon retour")
