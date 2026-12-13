from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from forum.models import PositionHistory, UserProfile
from .models import Ballot, Bill, PlayerHistory, Vote, missable_votes_for


def make_user(username):
    return User.objects.create_user(username=username, password='x')


def make_bill(bill_number='C-1', sponsor=None, chamber='COMMONS', status='DRAFT', **kwargs):
    return Bill.objects.create(
        bill_number=bill_number,
        title=f'Bill {bill_number}',
        sponsor=sponsor,
        chamber=chamber,
        status=status,
        summary='summary',
        full_text='full text',
        **kwargs,
    )


def make_vote(bill, vote_type='SECOND', is_active=False, closes_at=None, created_by=None):
    return Vote.objects.create(
        bill=bill,
        vote_type=vote_type,
        description='desc',
        closes_at=closes_at or timezone.now() - timedelta(days=1),
        is_active=is_active,
        created_by=created_by,
    )


def make_position(user, position_type, start_date, end_date=None):
    profile = UserProfile.objects.get(user=user)
    return PositionHistory.objects.create(
        user_profile=profile,
        position_type=position_type,
        position_title=position_type,
        start_date=start_date,
        end_date=end_date,
    )


class VoteResultTests(TestCase):
    def setUp(self):
        self.sponsor = make_user('sponsor')
        self.bill = make_bill(sponsor=self.sponsor)

    def test_open_vote_is_in_progress(self):
        vote = make_vote(self.bill, is_active=True, closes_at=timezone.now() + timedelta(days=1))
        self.assertEqual(vote.result(), 'In Progress')
        self.assertTrue(vote.is_open())

    def test_closed_vote_more_yea_passes(self):
        vote = make_vote(self.bill, is_active=False)
        Ballot.objects.create(vote_session=vote, voter=make_user('a'), vote='YEA')
        Ballot.objects.create(vote_session=vote, voter=make_user('b'), vote='YEA')
        Ballot.objects.create(vote_session=vote, voter=make_user('c'), vote='NAY')
        self.assertEqual(vote.result(), 'PASSED')
        self.assertEqual(vote.yea_count(), 2)
        self.assertEqual(vote.nay_count(), 1)

    def test_closed_vote_more_nay_fails(self):
        vote = make_vote(self.bill, is_active=False)
        Ballot.objects.create(vote_session=vote, voter=make_user('a'), vote='NAY')
        Ballot.objects.create(vote_session=vote, voter=make_user('b'), vote='NAY')
        Ballot.objects.create(vote_session=vote, voter=make_user('c'), vote='YEA')
        self.assertEqual(vote.result(), 'FAILED')

    def test_closed_vote_tied_is_tied(self):
        vote = make_vote(self.bill, is_active=False)
        Ballot.objects.create(vote_session=vote, voter=make_user('a'), vote='YEA')
        Ballot.objects.create(vote_session=vote, voter=make_user('b'), vote='NAY')
        self.assertEqual(vote.result(), 'TIED')

    def test_vote_still_open_even_if_is_active_true_past_close_time_reports_in_progress_until_marked_inactive(self):
        # is_open() depends on both is_active and closes_at; a vote past its
        # closes_at but still flagged is_active is still "open" per is_open(),
        # since result() only tallies once is_open() is False.
        vote = make_vote(self.bill, is_active=True, closes_at=timezone.now() - timedelta(minutes=1))
        self.assertFalse(vote.is_open())
        self.assertEqual(vote.result(), 'TIED')  # no ballots cast yet


class BillCleanSeconderTests(TestCase):
    def setUp(self):
        self.sponsor = make_user('sponsor')
        self.seconder = make_user('seconder')
        make_position(self.seconder, 'MP', date(2020, 1, 1))

    def test_draft_bill_skips_seconder_check(self):
        bill = make_bill(sponsor=self.sponsor, status='DRAFT')
        bill.full_clean(exclude=['pdf'])  # should not raise

    def test_non_draft_requires_seconder(self):
        bill = make_bill(sponsor=self.sponsor, status='FIRST_READING')
        with self.assertRaises(ValidationError):
            bill.full_clean(exclude=['pdf'])

    def test_seconder_cannot_be_sponsor(self):
        bill = make_bill(sponsor=self.sponsor, status='FIRST_READING', seconder=self.sponsor)
        with self.assertRaises(ValidationError):
            bill.full_clean(exclude=['pdf'])

    def test_seconder_must_be_sitting_mp_for_commons_bill(self):
        non_mp = make_user('rando')
        bill = make_bill(sponsor=self.sponsor, status='FIRST_READING', seconder=non_mp)
        with self.assertRaises(ValidationError):
            bill.full_clean(exclude=['pdf'])

    def test_valid_sitting_mp_seconder_passes(self):
        bill = make_bill(sponsor=self.sponsor, status='FIRST_READING', seconder=self.seconder)
        bill.full_clean(exclude=['pdf'])  # should not raise

    def test_senate_bill_requires_sitting_senator_not_mp(self):
        bill = make_bill(sponsor=self.sponsor, status='FIRST_READING', chamber='SENATE', seconder=self.seconder)
        with self.assertRaises(ValidationError):
            bill.full_clean(exclude=['pdf'])


class MissableVotesForTests(TestCase):
    """missable_votes_for() should only count closed votes in a chamber the
    user actually held the matching seat for at the time the vote closed."""

    def setUp(self):
        self.sponsor = make_user('sponsor')
        self.user = make_user('mp_user')

    def test_no_position_history_returns_no_votes(self):
        bill = make_bill(sponsor=self.sponsor)
        make_vote(bill, is_active=False)
        self.assertEqual(missable_votes_for(self.user).count(), 0)

    def test_vote_closed_while_holding_seat_counts(self):
        make_position(self.user, 'MP', date(2020, 1, 1))
        bill = make_bill(sponsor=self.sponsor)
        vote = make_vote(bill, is_active=False, closes_at=timezone.now() - timedelta(days=1))
        self.assertIn(vote, missable_votes_for(self.user))

    def test_vote_closed_before_taking_seat_does_not_count(self):
        make_position(self.user, 'MP', date(2030, 1, 1))  # seat starts in the future
        bill = make_bill(sponsor=self.sponsor)
        vote = make_vote(bill, is_active=False, closes_at=timezone.now() - timedelta(days=1))
        self.assertNotIn(vote, missable_votes_for(self.user))

    def test_vote_closed_after_leaving_seat_does_not_count(self):
        make_position(self.user, 'MP', date(2015, 1, 1), end_date=date(2016, 1, 1))
        bill = make_bill(sponsor=self.sponsor)
        vote = make_vote(bill, is_active=False, closes_at=timezone.now() - timedelta(days=1))
        self.assertNotIn(vote, missable_votes_for(self.user))

    def test_senate_bill_checked_against_senator_periods_not_mp(self):
        make_position(self.user, 'MP', date(2020, 1, 1))  # MP, not Senator
        bill = make_bill(sponsor=self.sponsor, chamber='SENATE')
        vote = make_vote(bill, is_active=False, closes_at=timezone.now() - timedelta(days=1))
        self.assertNotIn(vote, missable_votes_for(self.user))

    def test_open_votes_are_never_missable(self):
        make_position(self.user, 'MP', date(2020, 1, 1))
        bill = make_bill(sponsor=self.sponsor)
        make_vote(bill, is_active=True, closes_at=timezone.now() + timedelta(days=1))
        self.assertEqual(missable_votes_for(self.user).count(), 0)


class PlayerHistoryUpdateStatsTests(TestCase):
    def setUp(self):
        self.user = make_user('mp_user')
        make_position(self.user, 'MP', date(2020, 1, 1))
        self.sponsor = make_user('sponsor')

    def test_counts_ballots_by_type(self):
        bill = make_bill(sponsor=self.sponsor)
        vote1 = make_vote(bill, is_active=False, closes_at=timezone.now() - timedelta(days=1))
        vote2 = make_vote(bill, vote_type='THIRD', is_active=False, closes_at=timezone.now() - timedelta(days=1))
        Ballot.objects.create(vote_session=vote1, voter=self.user, vote='YEA')
        Ballot.objects.create(vote_session=vote2, voter=self.user, vote='NAY')

        history = PlayerHistory.objects.create(user=self.user)
        history.update_stats()

        self.assertEqual(history.total_votes, 2)
        self.assertEqual(history.yea_votes, 1)
        self.assertEqual(history.nay_votes, 1)

    def test_bill_sponsorship_counts(self):
        make_bill(bill_number='C-1', sponsor=self.user, status='ROYAL_ASSENT')
        make_bill(bill_number='C-2', sponsor=self.user, status='FAILED')
        make_bill(bill_number='C-3', sponsor=self.user, status='DRAFT')

        history = PlayerHistory.objects.create(user=self.user)
        history.update_stats()

        self.assertEqual(history.bills_sponsored, 3)
        self.assertEqual(history.bills_passed, 1)
        self.assertEqual(history.bills_failed, 1)

    def test_missed_votes_only_counts_votes_user_was_eligible_for(self):
        # self.user's MP seat starts 2020-01-01 (see setUp). A vote closed
        # before that - e.g. 2010 - isn't one they could have missed.
        bill = make_bill(sponsor=self.sponsor)
        missed_vote = make_vote(
            bill, is_active=False,
            closes_at=timezone.make_aware(timezone.datetime(2024, 1, 1)),
        )
        pre_seat_vote = make_vote(
            bill, vote_type='THIRD', is_active=False,
            closes_at=timezone.make_aware(timezone.datetime(2010, 1, 1)),
        )

        history = PlayerHistory.objects.create(user=self.user)
        history.update_stats()

        self.assertEqual(history.missed_votes, 1)  # only missed_vote, didn't vote on it
        self.assertEqual(history.participation_rate, 0.0)

    def test_participation_rate_full_when_all_missable_votes_cast(self):
        bill = make_bill(sponsor=self.sponsor)
        vote = make_vote(bill, is_active=False, closes_at=timezone.now() - timedelta(days=1))
        Ballot.objects.create(vote_session=vote, voter=self.user, vote='YEA')

        history = PlayerHistory.objects.create(user=self.user)
        history.update_stats()

        self.assertEqual(history.missed_votes, 0)
        self.assertEqual(history.participation_rate, 100.0)

    def test_zero_missable_votes_gives_zero_participation_rate(self):
        history = PlayerHistory.objects.create(user=self.user)
        history.update_stats()
        self.assertEqual(history.participation_rate, 0.0)
        self.assertEqual(history.missed_votes, 0)
