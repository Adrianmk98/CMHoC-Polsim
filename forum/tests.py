from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Cabinet, CabinetPosition, PoliticalParty, PositionHistory, Riding, UserProfile


def make_user(username):
    return User.objects.create_user(username=username, password='x')


class UserProfileTests(TestCase):
    def setUp(self):
        self.user = make_user('mp')
        self.profile = UserProfile.objects.get(user=self.user)

    def test_current_position_returns_open_ended_entry(self):
        PositionHistory.objects.create(
            user_profile=self.profile, position_type='MP', position_title='MP for Nowhere',
            start_date=date(2020, 1, 1), end_date=date(2021, 1, 1),
        )
        current = PositionHistory.objects.create(
            user_profile=self.profile, position_type='MP', position_title='MP for Somewhere',
            start_date=date(2021, 1, 2),
        )
        self.assertEqual(self.profile.current_position(), current)

    def test_current_position_none_when_all_positions_ended(self):
        PositionHistory.objects.create(
            user_profile=self.profile, position_type='MP', position_title='MP for Nowhere',
            start_date=date(2020, 1, 1), end_date=date(2021, 1, 1),
        )
        self.assertIsNone(self.profile.current_position())

    def test_past_positions_excludes_current(self):
        PositionHistory.objects.create(
            user_profile=self.profile, position_type='MP', position_title='Old',
            start_date=date(2020, 1, 1), end_date=date(2021, 1, 1),
        )
        PositionHistory.objects.create(
            user_profile=self.profile, position_type='MP', position_title='Current',
            start_date=date(2021, 1, 2),
        )
        past = self.profile.past_positions()
        self.assertEqual(past.count(), 1)
        self.assertEqual(past.first().position_title, 'Old')

    def test_get_riding_display_prefers_riding_object_over_name_field(self):
        riding = Riding.objects.create(name='Real Riding')
        self.profile.riding = riding
        self.profile.riding_name = 'Stale Name'
        self.assertEqual(self.profile.get_riding_display(), 'Real Riding')

    def test_get_riding_display_falls_back_to_name_field(self):
        self.profile.riding_name = 'Fallback Riding'
        self.assertEqual(self.profile.get_riding_display(), 'Fallback Riding')


class PositionHistoryDurationTests(TestCase):
    def setUp(self):
        self.profile = UserProfile.objects.get(user=make_user('mp'))

    def make_position(self, start_date, end_date=None):
        return PositionHistory.objects.create(
            user_profile=self.profile, position_type='MP', position_title='MP',
            start_date=start_date, end_date=end_date,
        )

    def test_is_current_true_when_no_end_date(self):
        position = self.make_position(date(2020, 1, 1))
        self.assertTrue(position.is_current())

    def test_is_current_false_once_ended(self):
        position = self.make_position(date(2020, 1, 1), date(2020, 6, 1))
        self.assertFalse(position.is_current())

    def test_duration_single_day_is_singular(self):
        position = self.make_position(date(2020, 1, 1), date(2020, 1, 2))
        self.assertEqual(position.duration(), '1 day')

    def test_duration_multiple_days_is_plural(self):
        position = self.make_position(date(2020, 1, 1), date(2020, 1, 4))
        self.assertEqual(position.duration(), '3 days')

    def test_duration_single_month_is_singular(self):
        position = self.make_position(date(2020, 1, 1), date(2020, 2, 1))
        self.assertEqual(position.duration(), '1 month')

    def test_duration_single_year_zero_months_is_singular_year_plural_zero_months(self):
        position = self.make_position(date(2020, 1, 1), date(2021, 1, 1))
        self.assertEqual(position.duration(), '1 year, 0 months')

    def test_duration_multiple_years_and_months(self):
        # duration() uses flat 365-day years / 30-day months, not calendar
        # months, so a calendar "2y 3mo" span can round to "2 years, 3 months"
        # or similar off-by-one results depending on leap days in range.
        start, end = date(2018, 1, 1), date(2020, 4, 1)
        position = self.make_position(start, end)
        delta_days = (end - start).days
        years, months = delta_days // 365, (delta_days % 365) // 30
        self.assertEqual(position.duration(), f'{years} years, {months} months')


class CabinetSingleCurrentTests(TestCase):
    def test_saving_new_current_cabinet_demotes_previous_one(self):
        first = Cabinet.objects.create(name='First Ministry', start_date=date(2020, 1, 1), is_current=True)
        second = Cabinet.objects.create(name='Second Ministry', start_date=date(2022, 1, 1), is_current=True)

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertFalse(first.is_current)
        self.assertTrue(second.is_current)
        self.assertEqual(Cabinet.objects.filter(is_current=True).count(), 1)

    def test_non_current_cabinet_save_does_not_touch_others(self):
        current = Cabinet.objects.create(name='Current Ministry', start_date=date(2020, 1, 1), is_current=True)
        Cabinet.objects.create(name='Historical Ministry', start_date=date(2010, 1, 1), is_current=False)

        current.refresh_from_db()
        self.assertTrue(current.is_current)


class CabinetPositionIsCurrentTests(TestCase):
    def setUp(self):
        self.profile = UserProfile.objects.get(user=make_user('minister'))

    def test_is_current_requires_both_open_ended_and_cabinet_current(self):
        active_cabinet = Cabinet.objects.create(name='Active', start_date=date(2020, 1, 1), is_current=True)
        position = CabinetPosition.objects.create(
            cabinet=active_cabinet, user_profile=self.profile, position_type='MINISTER',
            portfolio='Finance', title='Minister of Finance', start_date=date(2020, 1, 1),
        )
        self.assertTrue(position.is_current())

    def test_is_current_false_when_position_ended_even_if_cabinet_current(self):
        active_cabinet = Cabinet.objects.create(name='Active', start_date=date(2020, 1, 1), is_current=True)
        position = CabinetPosition.objects.create(
            cabinet=active_cabinet, user_profile=self.profile, position_type='MINISTER',
            portfolio='Finance', title='Minister of Finance',
            start_date=date(2020, 1, 1), end_date=date(2021, 1, 1),
        )
        self.assertFalse(position.is_current())

    def test_is_current_false_when_cabinet_no_longer_current_even_if_position_open_ended(self):
        old_cabinet = Cabinet.objects.create(name='Old', start_date=date(2010, 1, 1), is_current=False)
        position = CabinetPosition.objects.create(
            cabinet=old_cabinet, user_profile=self.profile, position_type='MINISTER',
            portfolio='Finance', title='Minister of Finance', start_date=date(2010, 1, 1),
        )
        self.assertFalse(position.is_current())

    def test_cabinet_member_count_only_counts_open_ended_positions(self):
        active_cabinet = Cabinet.objects.create(name='Active', start_date=date(2020, 1, 1), is_current=True)
        CabinetPosition.objects.create(
            cabinet=active_cabinet, user_profile=self.profile, position_type='MINISTER',
            portfolio='Finance', title='Minister of Finance', start_date=date(2020, 1, 1),
        )
        other_profile = UserProfile.objects.get(user=make_user('ex_minister'))
        CabinetPosition.objects.create(
            cabinet=active_cabinet, user_profile=other_profile, position_type='MINISTER',
            portfolio='Health', title='Minister of Health',
            start_date=date(2020, 1, 1), end_date=date(2021, 1, 1),
        )
        self.assertEqual(active_cabinet.member_count(), 1)
