from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views

from chama import accounts, pwa
from chama import views as chama_views

urlpatterns = [
    path('admin/', admin.site.urls),
    # Installable app: served from the root so the service worker controls every page
    path('manifest.webmanifest', pwa.manifest, name='pwa_manifest'),
    path('sw.js', pwa.service_worker, name='pwa_service_worker'),
    path('offline/', pwa.offline, name='pwa_offline'),
    path('install/', pwa.install_guide, name='pwa_install'),
    path('login/', auth_views.LoginView.as_view(template_name='chama/login.html'), name='login'),
    # Forgot password: emails a single-use reset link
    path('password-reset/', accounts.PasswordResetView.as_view(), name='password_reset'),
    path('password-reset/sent/', auth_views.PasswordResetDoneView.as_view(
        template_name='chama/password_reset/done.html'), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', accounts.PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='chama/password_reset/complete.html'), name='password_reset_complete'),
    path('demo/', chama_views.demo_login, name='demo_login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('', include('chama.urls')),
]
