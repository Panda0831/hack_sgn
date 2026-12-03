from django.urls import path

from apps.projects import views

app_name = "projects"

urlpatterns = [
    path("", views.ProjectListView.as_view(), name="list"),
    path("nouveau/", views.ProjectCreateView.as_view(), name="create"),
    path("<slug:slug>/", views.ProjectDetailView.as_view(), name="detail"),
    path("<slug:slug>/modifier/", views.ProjectUpdateView.as_view(), name="update"),
    path("<slug:slug>/supprimer/", views.ProjectDeleteView.as_view(), name="delete"),
]
