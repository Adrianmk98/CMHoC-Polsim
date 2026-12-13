from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Chirp


def make_user(username, is_staff=False):
    return User.objects.create_user(username=username, password='x', is_staff=is_staff)


class ChirpPostingTests(TestCase):
    def test_anonymous_post_redirects_to_login_without_creating_chirp(self):
        response = self.client.post(reverse('chirps:feed'), {'content': 'hello'})
        self.assertRedirects(response, reverse('login'))
        self.assertEqual(Chirp.objects.count(), 0)

    def test_logged_in_user_can_post_a_chirp(self):
        user = make_user('poster')
        self.client.force_login(user)
        response = self.client.post(reverse('chirps:feed'), {'content': 'hello world'})
        self.assertRedirects(response, reverse('chirps:feed'))
        self.assertEqual(Chirp.objects.count(), 1)
        chirp = Chirp.objects.first()
        self.assertEqual(chirp.author, user)
        self.assertEqual(chirp.content, 'hello world')

    def test_blank_content_is_not_posted(self):
        user = make_user('poster')
        self.client.force_login(user)
        self.client.post(reverse('chirps:feed'), {'content': ''})
        self.assertEqual(Chirp.objects.count(), 0)


class ChirpDeleteTests(TestCase):
    def setUp(self):
        self.author = make_user('author')
        self.other_user = make_user('other')
        self.staff_user = make_user('mod', is_staff=True)
        self.chirp = Chirp.objects.create(author=self.author, content='mine')

    def test_anonymous_cannot_delete(self):
        url = reverse('chirps:delete', kwargs={'pk': self.chirp.pk})
        response = self.client.post(url)
        self.assertNotEqual(response.status_code, 200)
        self.assertTrue(Chirp.objects.filter(pk=self.chirp.pk).exists())

    def test_author_can_delete_own_chirp(self):
        self.client.force_login(self.author)
        url = reverse('chirps:delete', kwargs={'pk': self.chirp.pk})
        self.client.post(url)
        self.assertFalse(Chirp.objects.filter(pk=self.chirp.pk).exists())

    def test_other_user_cannot_delete_someone_elses_chirp(self):
        self.client.force_login(self.other_user)
        url = reverse('chirps:delete', kwargs={'pk': self.chirp.pk})
        self.client.post(url)
        self.assertTrue(Chirp.objects.filter(pk=self.chirp.pk).exists())

    def test_staff_can_delete_any_chirp(self):
        self.client.force_login(self.staff_user)
        url = reverse('chirps:delete', kwargs={'pk': self.chirp.pk})
        self.client.post(url)
        self.assertFalse(Chirp.objects.filter(pk=self.chirp.pk).exists())

    def test_get_request_does_not_delete(self):
        # chirp_delete only deletes on POST - a bare GET (e.g. an accidental
        # link prefetch) must not destroy the chirp.
        self.client.force_login(self.author)
        url = reverse('chirps:delete', kwargs={'pk': self.chirp.pk})
        self.client.get(url)
        self.assertTrue(Chirp.objects.filter(pk=self.chirp.pk).exists())
