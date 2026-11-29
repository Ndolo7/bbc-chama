"""Password reset by email.

Django's built-in views do the work (single-use, time-limited tokens; the same
"check your email" page whether or not the address matches an account). The
link in the email is built from settings.APP_URL rather than the request's Host
header, so a forged Host can't point the link at another site, and it is always
the public https address even behind the reverse proxy.
"""
from django.conf import settings
from django.contrib.auth import forms as auth_forms, views as auth_views
from django.urls import reverse, reverse_lazy


class PasswordResetForm(auth_forms.PasswordResetForm):
    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        context['reset_url'] = context['app_url'] + reverse(
            'password_reset_confirm', kwargs={'uidb64': context['uid'], 'token': context['token']},
        )
        super().send_mail(subject_template_name, email_template_name, context, from_email, to_email,
                          html_email_template_name)


class PasswordResetView(auth_views.PasswordResetView):
    form_class = PasswordResetForm
    template_name = 'chama/password_reset/form.html'
    subject_template_name = 'chama/emails/password_reset_subject.txt'
    email_template_name = 'chama/emails/password_reset.txt'
    html_email_template_name = 'chama/emails/password_reset.html'
    success_url = reverse_lazy('password_reset_done')

    def form_valid(self, form):
        self.extra_email_context = {
            'app_url': settings.APP_URL.rstrip('/'),
            'expiry_hours': settings.PASSWORD_RESET_TIMEOUT // 3600,
        }
        return super().form_valid(form)


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'chama/password_reset/confirm.html'
    success_url = reverse_lazy('password_reset_complete')
