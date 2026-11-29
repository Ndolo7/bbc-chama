from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .demo import ensure_demo_data, sample_sms, seed_demo_data, use_demo_db
from .models import Contribution, Member, MonthlyTarget
from .parsers import parse_sms_text


class DemoModeTests(TestCase):
    databases = {'default', 'demo'}

    def setUp(self):
        self.real_member = Member.objects.create(
            name='RealPerson', email='real@example.org', joined_month=date(2025, 8, 1),
        )
        self.real_user = get_user_model().objects.create_user('treasurer', password='pw-12345!')

    def demo_login(self):
        return self.client.post(reverse('demo_login'))

    def test_demo_login_signs_in_and_seeds_isolated_data(self):
        resp = self.demo_login()
        self.assertRedirects(resp, reverse('chama:dashboard'))

        demo_user = get_user_model().objects.get(username='demo')
        self.assertFalse(demo_user.has_usable_password())
        self.assertFalse(demo_user.is_staff)

        # Demo data is in the demo DB only; the real DB is untouched.
        self.assertEqual(list(Member.objects.values_list('name', flat=True)), ['RealPerson'])
        self.assertFalse(Contribution.objects.exists())
        self.assertGreater(Member.objects.using('demo').count(), 0)
        self.assertGreater(Contribution.objects.using('demo').count(), 0)
        self.assertFalse(Member.objects.using('demo').filter(name='RealPerson').exists())

    def test_demo_user_sees_only_demo_data(self):
        self.demo_login()
        for url in [reverse('chama:dashboard'), reverse('chama:contributions'),
                    reverse('chama:reports'), reverse('chama:reports_all')]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, url)
            self.assertNotContains(resp, 'RealPerson')
            self.assertNotContains(resp, '80224053')
            self.assertContains(resp, 'Demo mode')
        demo_member = Member.objects.using('demo').first()
        resp = self.client.get(reverse('chama:member_detail', args=[demo_member.pk]))
        self.assertContains(resp, demo_member.name)

    def test_real_user_never_sees_demo_data(self):
        self.demo_login()
        self.client.logout()
        self.client.login(username='treasurer', password='pw-12345!')
        resp = self.client.get(reverse('chama:dashboard'))
        self.assertContains(resp, 'RealPerson')
        self.assertNotContains(resp, 'Amina Wanjiru')
        self.assertNotContains(resp, 'Demo mode')

    def test_demo_contribution_is_saved_to_demo_db(self):
        self.demo_login()
        resp = self.client.get(reverse('chama:add_contribution'))
        sms = resp.context['demo_sample_sms']
        parsed = self.client.post(reverse('chama:parse_sms'), {'sms_text': sms}).json()
        self.assertTrue(parsed['ok'])

        # The seed leaves the last members unpaid for last month.
        month = date.fromisoformat(parsed['contribution_month'])
        with use_demo_db():
            unpaid = Member.objects.exclude(contributions__contribution_month=month).first()
        before = Contribution.objects.using('demo').count()
        resp = self.client.post(reverse('chama:add_contribution'), {
            'member': unpaid.pk,
            'mpesa_code': parsed['code'],
            'amount': parsed['amount'],
            'transaction_date': parsed['transaction_date'][:16],
            'contribution_month': parsed['contribution_month'][:7],
            'sms_source': parsed['source'],
            'sms_text': sms,
        })
        self.assertRedirects(resp, reverse('chama:dashboard'))
        self.assertEqual(Contribution.objects.using('demo').count(), before + 1)
        self.assertFalse(Contribution.objects.exists())

    def test_demo_user_cannot_delete_or_use_admin(self):
        self.demo_login()
        contrib = Contribution.objects.using('demo').first()
        resp = self.client.post(reverse('chama:delete_contribution', args=[contrib.pk]))
        self.assertEqual(resp.status_code, 403)
        resp = self.client.get('/admin/')
        self.assertEqual(resp.status_code, 302)

    def test_demo_login_requires_post(self):
        self.assertEqual(self.client.get(reverse('demo_login')).status_code, 405)

    @override_settings(DEMO_ENABLED=False)
    def test_demo_disabled(self):
        self.assertEqual(self.demo_login().status_code, 404)
        self.assertNotContains(self.client.get(reverse('login')), 'Try the demo')

    def test_login_page_shows_demo_button(self):
        self.assertContains(self.client.get(reverse('login')), 'Try the demo')

    def test_repeat_logins_keep_data_and_sessions(self):
        self.demo_login()
        other = self.client_class()
        other.post(reverse('demo_login'))
        self.assertFalse(ensure_demo_data())  # fresh – not reseeded
        self.assertEqual(self.client.get(reverse('chama:dashboard')).status_code, 200)

    def test_stale_demo_data_is_reseeded(self):
        seed_demo_data()
        with use_demo_db():
            Contribution.objects.update(created_at=timezone.now() - timedelta(days=2))
        self.assertTrue(ensure_demo_data())

    def test_seed_covers_every_month_and_targets(self):
        seed_demo_data()
        with use_demo_db():
            self.assertEqual(MonthlyTarget.objects.count(), 2)
            months = set(Contribution.objects.values_list('contribution_month', flat=True))
            for c in Contribution.objects.all():
                parse_sms_text(c.sms_text)  # stored SMS texts are realistic/parseable
        self.assertIn(date(2025, 8, 1), months)

    def test_sample_sms_parses_to_last_month(self):
        seed_demo_data()
        with use_demo_db():
            parsed = parse_sms_text(sample_sms())
        today = date.today()
        last = date(today.year, today.month, 1) - timedelta(days=1)
        self.assertEqual(parsed['contribution_month'], date(last.year, last.month, 1).isoformat())


class LandingPageTests(TestCase):
    def test_visitors_see_landing_page(self):
        resp = self.client.get(reverse('chama:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'chama/landing.html')
        self.assertContains(resp, 'Member sign in')
        self.assertContains(resp, 'Try the demo')
        # The real paybill and account numbers are for members only.
        self.assertNotContains(resp, '788367')
        self.assertNotContains(resp, '80224053')

    @override_settings(DEMO_ENABLED=False)
    def test_landing_hides_demo_when_disabled(self):
        self.assertNotContains(self.client.get(reverse('chama:dashboard')), 'Try the demo')

    def test_members_see_dashboard(self):
        get_user_model().objects.create_user('member', password='pw-12345!')
        self.client.login(username='member', password='pw-12345!')
        resp = self.client.get(reverse('chama:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'chama/dashboard.html')

    def test_installed_app_skips_landing(self):
        resp = self.client.get(reverse('chama:dashboard') + '?source=pwa')
        self.assertRedirects(resp, '/login/?next=/', fetch_redirect_response=False)

    def test_other_pages_still_require_login(self):
        resp = self.client.get(reverse('chama:contributions'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])


class InstallableAppTests(TestCase):
    def test_manifest(self):
        resp = self.client.get('/manifest.webmanifest')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/manifest+json')
        import json
        data = json.loads(resp.content)
        self.assertEqual(data['name'], 'BBC Chama')
        self.assertEqual(data['display'], 'standalone')
        self.assertTrue(any(i['purpose'] == 'maskable' for i in data['icons']))

    def test_service_worker_served_from_root(self):
        resp = self.client.get('/sw.js')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('javascript', resp['Content-Type'])
        self.assertEqual(resp['Service-Worker-Allowed'], '/')
        self.assertContains(resp, '/offline/')

    def test_install_guide_and_offline_pages(self):
        self.assertContains(self.client.get('/install/'), 'Install BBC Chama on your phone')
        self.assertContains(self.client.get('/offline/'), "You're offline")

    def test_pages_link_the_manifest(self):
        self.assertContains(self.client.get('/'), 'rel="manifest"')
        self.assertContains(self.client.get('/login/'), 'rel="manifest"')


@override_settings(APP_URL='https://chama.example.com/')
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('wanjiru', email='wanjiru@example.com', password='old-pass-123!')

    def request_reset(self, email='wanjiru@example.com'):
        return self.client.post(reverse('password_reset'), {'email': email})

    def reset_path(self):
        import re
        body = mail.outbox[-1].body
        url = re.search(r'https://chama\.example\.com(/reset/\S+/)', body)
        self.assertIsNotNone(url, body)
        return url.group(1)

    def test_login_page_links_to_reset(self):
        self.assertContains(self.client.get(reverse('login')), reverse('password_reset'))

    def test_sends_email_with_link_on_app_url(self):
        resp = self.request_reset()
        self.assertRedirects(resp, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ['wanjiru@example.com'])
        self.assertEqual(msg.subject, 'Reset your BBC Chama password')
        self.assertIn('expires in 2 hours', msg.body)
        html = msg.alternatives[0][0]
        self.assertIn('https://chama.example.com/reset/', html)

    @override_settings(ALLOWED_HOSTS=['*'])
    def test_link_is_not_built_from_host_header(self):
        self.client.post(reverse('password_reset'), {'email': 'wanjiru@example.com'}, HTTP_HOST='evil.example')
        self.assertNotIn('evil.example', mail.outbox[0].body)

    def test_unknown_email_looks_the_same_but_sends_nothing(self):
        resp = self.request_reset('nobody@example.com')
        self.assertRedirects(resp, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

    def test_link_sets_new_password_once(self):
        self.request_reset()
        path = self.reset_path()
        form_page = self.client.get(path, follow=True)
        self.assertContains(form_page, 'Choose a new password')
        set_url = form_page.redirect_chain[-1][0]
        resp = self.client.post(set_url, {'new_password1': 'fresh-Pass-987', 'new_password2': 'fresh-Pass-987'})
        self.assertRedirects(resp, reverse('password_reset_complete'))
        self.assertTrue(self.client.login(username='wanjiru', password='fresh-Pass-987'))
        self.client.logout()
        # The link is single-use.
        self.assertContains(self.client.get(path, follow=True), 'This link has expired')

    def test_mismatched_passwords_show_error(self):
        self.request_reset()
        set_url = self.client.get(self.reset_path(), follow=True).redirect_chain[-1][0]
        resp = self.client.post(set_url, {'new_password1': 'fresh-Pass-987', 'new_password2': 'other-Pass-987'})
        self.assertContains(resp, 'didn’t match')

    def test_bad_link_shows_expired_page(self):
        resp = self.client.get(reverse('password_reset_confirm', kwargs={'uidb64': 'MQ', 'token': 'bad-token'}))
        self.assertContains(resp, 'This link has expired')
