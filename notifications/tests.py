from datetime import date, timedelta
import itertools

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from forum.models import PositionHistory, UserProfile
from voting.models import Ballot, Bill, Vote
from .models import Notification

_username_counter = itertools.count()


def make_user(username=None):
    if username is None:
        username = f'user{next(_username_counter)}'
    return User.objects.create_user(username=username, password='x')


def make_mp(username=None, start_date=date(2020, 1, 1), end_date=None):
    user = make_user(username)
    profile = UserProfile.objects.get(user=user)
    PositionHistory.objects.create(
        user_profile=profile, position_type='MP', position_title='MP',
        start_date=start_date, end_date=end_date,
    )
    return user


def make_bill(sponsor=None, **kwargs):
    return Bill.objects.create(
        bill_number=kwargs.pop('bill_number', 'C-1'), title='A Bill', summary='s', full_text='t',
        sponsor=sponsor or make_user(), **kwargs
    )


class VoteOpenedSignalTests(TestCase):
    """Vote.save() fires notifications.signals.notify_vote_opened, which calls
    Notification.notify_mps_vote_opened() for every currently-sitting MP."""

    def make_vote(self, bill, **kwargs):
        return Vote.objects.create(
            bill=bill, vote_type=kwargs.pop('vote_type', 'SECOND'), description='d',
            closes_at=kwargs.pop('closes_at', timezone.now() + timedelta(hours=24)), **kwargs
        )

    def test_creating_an_active_vote_notifies_every_current_mp(self):
        mp1 = make_mp()
        mp2 = make_mp()
        bill = make_bill()

        vote = self.make_vote(bill)

        notified = set(
            Notification.objects.filter(notification_type='VOTE_OPENED').values_list('user_id', flat=True)
        )
        self.assertEqual(notified, {mp1.id, mp2.id})
        notification = Notification.objects.get(user=mp1, notification_type='VOTE_OPENED')
        self.assertEqual(notification.related_bill_id, bill.id)
        self.assertEqual(notification.related_vote_id, vote.id)

    def test_former_mp_is_not_notified(self):
        make_mp(end_date=date(2021, 1, 1))  # no longer sitting
        bill = make_bill()
        self.make_vote(bill)
        self.assertEqual(Notification.objects.filter(notification_type='VOTE_OPENED').count(), 0)

    def test_non_mp_user_is_not_notified(self):
        make_user()  # ordinary user, never an MP
        bill = make_bill()
        self.make_vote(bill)
        self.assertEqual(Notification.objects.filter(notification_type='VOTE_OPENED').count(), 0)

    def test_inactive_vote_does_not_notify(self):
        mp = make_mp()
        bill = make_bill()
        self.make_vote(bill, is_active=False)
        self.assertEqual(Notification.objects.filter(notification_type='VOTE_OPENED').count(), 0)


class NotifyVoteClosingSoonTests(TestCase):
    """Direct call (e.g. from a scheduled reminder job) - not signal-driven,
    unlike VOTE_OPENED above."""

    def make_vote(self, bill, **kwargs):
        return Vote.objects.create(
            bill=bill, vote_type=kwargs.pop('vote_type', 'SECOND'), description='d',
            closes_at=kwargs.pop('closes_at', timezone.now() + timedelta(hours=24)), **kwargs
        )

    def _closing_notified_user_ids(self):
        return set(
            Notification.objects.filter(notification_type='VOTE_CLOSING').values_list('user_id', flat=True)
        )

    def test_only_mps_who_have_not_voted_are_notified(self):
        voted_mp = make_mp()
        not_voted_mp = make_mp()
        bill = make_bill()
        vote = self.make_vote(bill)
        Ballot.objects.create(vote_session=vote, voter=voted_mp, vote='YEA')

        count = Notification.notify_vote_closing_soon(bill, vote)

        self.assertEqual(count, 1)
        self.assertEqual(self._closing_notified_user_ids(), {not_voted_mp.id})

    def test_all_voted_means_nobody_notified(self):
        mp = make_mp()
        bill = make_bill()
        vote = self.make_vote(bill)
        Ballot.objects.create(vote_session=vote, voter=mp, vote='NAY')

        count = Notification.notify_vote_closing_soon(bill, vote)
        self.assertEqual(count, 0)

    def test_votes_on_other_sessions_do_not_count_as_voted(self):
        mp = make_mp()
        bill = make_bill()
        other_vote = self.make_vote(bill, vote_type='FIRST')
        vote = self.make_vote(bill, vote_type='SECOND')
        # mp voted on a different vote session for this same bill, not this one
        Ballot.objects.create(vote_session=other_vote, voter=mp, vote='YEA')

        count = Notification.notify_vote_closing_soon(bill, vote)
        self.assertEqual(count, 1)
        self.assertEqual(self._closing_notified_user_ids(), {mp.id})


class NotificationMarkAsReadTests(TestCase):
    def test_mark_as_read_persists(self):
        user = make_user()
        notification = Notification.create_notification(
            user=user, notification_type='GENERAL', title='t', message='m',
        )
        self.assertFalse(notification.is_read)
        notification.mark_as_read()
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)


class NotifyBillSponsorTests(TestCase):
    def test_notifies_sponsor_with_default_link(self):
        sponsor = make_user()
        bill = make_bill(sponsor=sponsor)

        notification = Notification.notify_bill_sponsor(bill, 'Your bill passed!')

        self.assertEqual(notification.user, sponsor)
        self.assertEqual(notification.related_bill_id, bill.id)
        self.assertIn(str(bill.id), notification.link)
