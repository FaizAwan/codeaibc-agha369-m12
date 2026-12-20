from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path, include, reverse_lazy
from outlet.views import ShopLoginView, admin_login

urlpatterns = [
    path("admin/login/", admin_login),
    path("admin/", admin.site.urls),
    path("accounts/login/", ShopLoginView.as_view(), name="login"),
    path("accounts/logout/", auth.LogoutView.as_view(), name="logout"),
    path("accounts/password_change/", auth.PasswordChangeView.as_view(
        template_name="registration/shop_password.html", success_url=reverse_lazy("dashboard")), name="password_change"),
    path("", include("outlet.urls")),
]
