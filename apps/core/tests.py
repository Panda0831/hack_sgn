from django.test import TestCase
from django.urls import reverse


class LandingViewTests(TestCase):
    def test_landing_renders(self):
        response = self.client.get(reverse("core:landing"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pensé pour")
        self.assertContains(response, "Envoyer la demande")
        self.assertIn("form", response.context)
        self.assertEqual(list(response.context["marquee_repeats"]), [0, 1, 2, 3])

    def test_contact_form_shows_success_message(self):
        response = self.client.post(
            reverse("core:landing"),
            {
                "name": "Ada",
                "email": "ada@example.com",
                "service": "site",
                "budget": "5-15",
                "message": "Nous avons une idée de produit à prototyper ce week-end.",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.endswith("#contact"))

        followup = self.client.get(response.url)
        self.assertContains(followup, "Message reçu")
