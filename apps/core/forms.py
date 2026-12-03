from django import forms

SERVICE_CHOICES = [
    ("site", "Site web / landing page"),
    ("produit", "Produit digital / SaaS"),
    ("brand", "Identité de marque"),
    ("uiux", "UI / UX Design"),
    ("autre", "Autre idée"),
]

BUDGET_CHOICES = [
    ("", "Choisir une fourchette"),
    ("5-15", "5 k€ – 15 k€"),
    ("15-30", "15 k€ – 30 k€"),
    ("30-60", "30 k€ – 60 k€"),
    ("60+", "60 k€+"),
    ("nsp", "Pas encore défini"),
]


class ContactForm(forms.Form):
    """Formulaire de la section contact.

    Pas d'envoi d'e-mail par défaut : les hackathons n'ont pas besoin
    d'infrastructure mail. Voir `form_valid` dans la vue pour brancher
    votre backend plus tard.
    """

    name = forms.CharField(
        label="Votre nom",
        max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "Ada Lovelace", "autocomplete": "name"}),
    )
    email = forms.EmailField(
        label="E-mail",
        widget=forms.EmailInput(
            attrs={"placeholder": "ada@exemple.com", "autocomplete": "email"}
        ),
    )
    service = forms.ChoiceField(label="Votre besoin", choices=SERVICE_CHOICES)
    budget = forms.ChoiceField(label="Budget estimé", choices=BUDGET_CHOICES, required=False)
    message = forms.CharField(
        label="Parlez-nous de votre idée",
        min_length=20,
        widget=forms.Textarea(
            attrs={"rows": 5, "placeholder": "Une ou deux phrases suffisent pour démarrer…"}
        ),
    )
