from django.urls import path

from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("connexion/", views.LoginView.as_view(), name="login"),
    path("inscription/", views.SignUpView.as_view(), name="signup"),
    path("deconnexion/", views.LogoutView.as_view(), name="logout"),
    path("profil/", views.ProfileView.as_view(), name="profile"),
    path("mot-de-passe/", views.PasswordChangeView.as_view(), name="password_change"),
]
