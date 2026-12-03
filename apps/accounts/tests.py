from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class AccountTests(TestCase):
    def test_signup_creates_user_and_logs_in(self):
        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "hacker",
                "email": "hacker@example.com",
                "password1": "Sup3r-Secret-!xd",
                "password2": "Sup3r-Secret-!xd",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:profile"))
        user = User.objects.get(username="hacker")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_profile_requires_login(self):
        response = self.client.get(reverse("accounts:profile"))
        expected = f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"

        self.assertRedirects(response, expected)

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bon retour")
