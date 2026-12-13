import itertools

from django.contrib.auth.models import User
from django.test import TestCase

from .models import PressRelease

_username_counter = itertools.count()


def make_user(username=None):
    if username is None:
        username = f'user{next(_username_counter)}'
    return User.objects.create_user(username=username, password='x')


def make_release(title='A Statement', content='<p>Hello <b>world</b></p>', author=None, **kwargs):
    return PressRelease.objects.create(
        title=title, content=content, author=author or make_user(), **kwargs
    )


class PressReleaseSlugTests(TestCase):
    def test_slug_is_generated_from_title(self):
        release = make_release(title='A Bold New Policy')
        self.assertEqual(release.slug, 'a-bold-new-policy')

    def test_duplicate_title_gets_unique_suffixed_slug(self):
        first = make_release(title='Same Title')
        second = make_release(title='Same Title')
        self.assertEqual(first.slug, 'same-title')
        self.assertEqual(second.slug, 'same-title-1')

    def test_three_duplicate_titles_each_get_distinct_slugs(self):
        first = make_release(title='Repeat')
        second = make_release(title='Repeat')
        third = make_release(title='Repeat')
        self.assertEqual({first.slug, second.slug, third.slug}, {'repeat', 'repeat-1', 'repeat-2'})

    def test_explicit_slug_is_not_overwritten(self):
        release = PressRelease.objects.create(
            title='Custom Slug Title', content='x', author=make_user('author2'), slug='my-custom-slug',
        )
        self.assertEqual(release.slug, 'my-custom-slug')


class PressReleaseExcerptTests(TestCase):
    def test_excerpt_auto_generated_strips_html_tags(self):
        release = make_release(content='<p>Hello <b>world</b></p>')
        self.assertEqual(release.excerpt, 'Hello world')

    def test_explicit_excerpt_is_not_overwritten(self):
        release = make_release(content='<p>Full content</p>', excerpt='Custom excerpt')
        self.assertEqual(release.excerpt, 'Custom excerpt')

    def test_long_content_excerpt_truncated_to_500_chars(self):
        release = make_release(content='<p>' + ('x' * 600) + '</p>')
        self.assertEqual(len(release.excerpt), 500)


class PressReleaseContentSanitizingTests(TestCase):
    def test_script_tag_is_stripped(self):
        release = make_release(content='<p>Hi</p><script>alert(1)</script>')
        self.assertNotIn('<script', release.content)

    def test_event_handler_attribute_is_stripped(self):
        release = make_release(content='<img src="x.jpg" onerror="alert(1)">')
        self.assertNotIn('onerror', release.content)

    def test_javascript_link_is_stripped(self):
        release = make_release(content='<a href="javascript:alert(1)">click</a>')
        self.assertNotIn('javascript:', release.content)

    def test_quill_formatting_survives(self):
        release = make_release(content='<h1>Title</h1><p><strong>bold</strong> <em>italic</em></p><ul><li>a</li></ul>')
        self.assertIn('<h1>Title</h1>', release.content)
        self.assertIn('<strong>bold</strong>', release.content)
        self.assertIn('<li>a</li>', release.content)

    def test_data_uri_image_survives(self):
        release = make_release(content='<img src="data:image/jpeg;base64,abc123">')
        self.assertIn('data:image/jpeg;base64,abc123', release.content)


class PressReleaseTagsAndViewsTests(TestCase):
    def test_get_tags_list_splits_and_strips(self):
        release = make_release(tags='policy,  finance ,budget')
        self.assertEqual(release.get_tags_list(), ['policy', 'finance', 'budget'])

    def test_get_tags_list_empty_when_blank(self):
        release = make_release(tags='')
        self.assertEqual(release.get_tags_list(), [])

    def test_increment_views_updates_db_and_in_memory_count(self):
        release = make_release()
        self.assertEqual(release.view_count, 0)
        release.increment_views()
        self.assertEqual(release.view_count, 1)
        release.refresh_from_db()
        self.assertEqual(release.view_count, 1)
        release.increment_views()
        release.refresh_from_db()
        self.assertEqual(release.view_count, 2)
