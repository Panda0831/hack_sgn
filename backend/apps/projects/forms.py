from django import forms

from apps.projects.models import Project


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = (
            "title",
            "tagline",
            "description",
            "status",
            "stack",
            "link",
            "accent",
        )
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Nom du projet"}),
            "tagline": forms.TextInput(
                attrs={"placeholder": "Une phrase qui donne envie d'essayer"}
            ),
            "description": forms.Textarea(
                attrs={"rows": 6, "placeholder": "Ce que fait le projet, pour qui, pourquoi…"}
            ),
            "stack": forms.TextInput(
                attrs={"placeholder": "Django · Alpine.js · CSS"}
            ),
            "link": forms.URLInput(attrs={"placeholder": "https://… (optionnel)"}),
        }
        help_texts = {
            "stack": "Sépare les technologies par des « · » pour un rendu en tags.",
            "link": "Laissez vide si le projet n'a pas encore d'adresse publique.",
        }
