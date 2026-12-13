from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import (
    ConfidenceBallot,
    ConfidenceVote,
    JoinRequest,
    LeadershipCandidate,
    LeadershipElection,
    LeadershipVote,
    Party,
    PartyMembership,
    PartyRole,
)


def make_user(username):
    return User.objects.create_user(username=username, password='x')


def make_party(name='Test Party', abbreviation='TP', leader=None):
    return Party.objects.create(name=name, abbreviation=abbreviation, leader=leader)


def make_membership(user, party, is_active=True):
    return PartyMembership.objects.create(user=user, party=party, is_active=is_active)


class PartyCanUserManageTests(TestCase):
    def setUp(self):
        self.leader = make_user('leader')
        self.party = make_party(leader=self.leader)

    def test_leader_can_manage(self):
        self.assertTrue(self.party.can_user_manage(self.leader))

    def test_deputy_role_can_manage(self):
        deputy = make_user('deputy')
        PartyRole.objects.create(party=self.party, user=deputy, role='DEPUTY')
        self.assertTrue(self.party.can_user_manage(deputy))

    def test_ordinary_member_cannot_manage(self):
        member = make_user('member')
        make_membership(member, self.party)
        self.assertFalse(self.party.can_user_manage(member))

    def test_inactive_role_cannot_manage(self):
        ex_deputy = make_user('ex_deputy')
        PartyRole.objects.create(party=self.party, user=ex_deputy, role='DEPUTY', is_active=False)
        self.assertFalse(self.party.can_user_manage(ex_deputy))

    def test_non_management_role_cannot_manage(self):
        whip = make_user('whip')
        PartyRole.objects.create(party=self.party, user=whip, role='WHIP')
        self.assertFalse(self.party.can_user_manage(whip))


class PartyMembershipLeavePartyTests(TestCase):
    def test_leave_party_deactivates_membership_and_roles_and_updates_count(self):
        leader = make_user('leader')
        party = make_party(leader=leader)
        membership = make_membership(leader, party)
        PartyRole.objects.create(party=party, user=leader, role='LEADER')
        party.update_member_count()
        self.assertEqual(party.member_count, 1)

        membership.leave_party()

        membership.refresh_from_db()
        self.assertFalse(membership.is_active)
        self.assertIsNotNone(membership.left_at)
        self.assertFalse(PartyRole.objects.get(party=party, user=leader, role='LEADER').is_active)
        party.refresh_from_db()
        self.assertEqual(party.member_count, 0)


class LeadershipElectionTests(TestCase):
    def setUp(self):
        self.party = make_party()
        self.voter1 = make_user('voter1')
        self.voter2 = make_user('voter2')
        self.candidate_user = make_user('candidate1')
        for u in (self.voter1, self.voter2, self.candidate_user):
            make_membership(u, self.party)

    def make_election(self, opens_delta=timedelta(hours=-1), closes_delta=timedelta(hours=1)):
        now = timezone.now()
        return LeadershipElection.objects.create(
            party=self.party, title='Leadership Race',
            opens_at=now + opens_delta, closes_at=now + closes_delta,
        )

    def test_is_open_within_window(self):
        election = self.make_election()
        self.assertTrue(election.is_open())

    def test_is_open_false_before_opens_at(self):
        election = self.make_election(opens_delta=timedelta(hours=1), closes_delta=timedelta(hours=2))
        self.assertFalse(election.is_open())

    def test_is_open_false_after_closes_at(self):
        election = self.make_election(opens_delta=timedelta(hours=-2), closes_delta=timedelta(hours=-1))
        self.assertFalse(election.is_open())

    def test_non_member_cannot_vote(self):
        election = self.make_election()
        outsider = make_user('outsider')
        self.assertFalse(election.can_vote(outsider))

    def test_member_can_vote_once(self):
        election = self.make_election()
        self.assertTrue(election.can_vote(self.voter1))

    def test_member_cannot_vote_twice(self):
        election = self.make_election()
        candidate = LeadershipCandidate.objects.create(election=election, user=self.candidate_user)
        LeadershipVote.objects.create(election=election, candidate=candidate, voter=self.voter1)
        self.assertFalse(election.can_vote(self.voter1))

    def test_calculate_results_sets_winner_and_updates_party_leader(self):
        election = self.make_election()
        candidate_a = LeadershipCandidate.objects.create(election=election, user=self.candidate_user)
        other_user = make_user('candidate2')
        make_membership(other_user, self.party)
        candidate_b = LeadershipCandidate.objects.create(election=election, user=other_user)

        LeadershipVote.objects.create(election=election, candidate=candidate_a, voter=self.voter1)
        LeadershipVote.objects.create(election=election, candidate=candidate_a, voter=self.voter2)

        election.calculate_results()

        election.refresh_from_db()
        self.assertEqual(election.winner, self.candidate_user)
        self.assertEqual(election.total_votes, 2)
        self.assertTrue(election.is_completed)
        self.assertFalse(election.is_active)

        self.party.refresh_from_db()
        self.assertEqual(self.party.leader, self.candidate_user)
        self.assertTrue(
            PartyRole.objects.filter(party=self.party, user=self.candidate_user, role='LEADER', is_active=True).exists()
        )

    def test_calculate_results_with_no_candidates_does_nothing(self):
        election = self.make_election()
        election.calculate_results()
        election.refresh_from_db()
        self.assertFalse(election.is_completed)
        self.assertIsNone(election.winner)


class ConfidenceVoteTests(TestCase):
    def setUp(self):
        self.leader = make_user('leader')
        self.party = make_party(leader=self.leader)
        make_membership(self.leader, self.party)
        PartyRole.objects.create(party=self.party, user=self.leader, role='LEADER')
        self.initiator = make_user('initiator')
        make_membership(self.initiator, self.party)

    def make_vote(self, threshold=50):
        now = timezone.now()
        return ConfidenceVote.objects.create(
            party=self.party, target_leader=self.leader, reason='because',
            initiated_by=self.initiator,
            opens_at=now - timedelta(hours=1), closes_at=now + timedelta(hours=1),
            threshold_percentage=threshold,
        )

    def test_passes_removes_leader_and_triggers_new_election(self):
        vote = self.make_vote(threshold=50)
        voter1 = make_user('v1')
        voter2 = make_user('v2')
        make_membership(voter1, self.party)
        make_membership(voter2, self.party)
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter1, vote='NO_CONFIDENCE')
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter2, vote='NO_CONFIDENCE')

        vote.calculate_results()

        vote.refresh_from_db()
        self.assertEqual(vote.result, 'PASSED')
        self.assertTrue(vote.is_completed)

        self.party.refresh_from_db()
        self.assertIsNone(self.party.leader)
        self.assertFalse(
            PartyRole.objects.get(party=self.party, user=self.leader, role='LEADER').is_active
        )
        self.assertTrue(
            LeadershipElection.objects.filter(party=self.party, trigger='NO_CONFIDENCE').exists()
        )

    def test_fails_below_threshold_keeps_leader(self):
        vote = self.make_vote(threshold=60)
        voter1 = make_user('v1')
        voter2 = make_user('v2')
        make_membership(voter1, self.party)
        make_membership(voter2, self.party)
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter1, vote='NO_CONFIDENCE')
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter2, vote='CONFIDENCE')

        vote.calculate_results()

        vote.refresh_from_db()
        self.assertEqual(vote.result, 'FAILED')
        self.party.refresh_from_db()
        self.assertEqual(self.party.leader, self.leader)
        self.assertFalse(
            LeadershipElection.objects.filter(party=self.party, trigger='NO_CONFIDENCE').exists()
        )

    def test_no_ballots_leaves_result_blank_and_not_completed(self):
        vote = self.make_vote()
        vote.calculate_results()
        vote.refresh_from_db()
        self.assertEqual(vote.result, '')
        self.assertFalse(vote.is_completed)

    def test_exactly_at_threshold_passes(self):
        vote = self.make_vote(threshold=50)
        voter1 = make_user('v1')
        voter2 = make_user('v2')
        make_membership(voter1, self.party)
        make_membership(voter2, self.party)
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter1, vote='NO_CONFIDENCE')
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter2, vote='CONFIDENCE')
        # 50% no-confidence with threshold 50 should pass ("at least" the threshold)
        vote.threshold_percentage = 50
        vote.save()
        vote.calculate_results()
        vote.refresh_from_db()
        self.assertEqual(vote.result, 'PASSED')

    def test_already_voted_cannot_vote_again(self):
        vote = self.make_vote()
        voter1 = make_user('v1')
        make_membership(voter1, self.party)
        self.assertTrue(vote.can_vote(voter1))
        ConfidenceBallot.objects.create(confidence_vote=vote, voter=voter1, vote='CONFIDENCE')
        self.assertFalse(vote.can_vote(voter1))

    def test_non_member_cannot_vote(self):
        vote = self.make_vote()
        outsider = make_user('outsider')
        self.assertFalse(vote.can_vote(outsider))


class JoinRequestTests(TestCase):
    def setUp(self):
        self.party = make_party()
        self.reviewer = make_user('reviewer')
        self.applicant = make_user('applicant')

    def test_approve_creates_active_membership_and_updates_count(self):
        request = JoinRequest.objects.create(user=self.applicant, party=self.party)
        request.approve(self.reviewer)

        request.refresh_from_db()
        self.assertEqual(request.status, 'APPROVED')
        self.assertEqual(request.reviewed_by, self.reviewer)
        self.assertTrue(
            PartyMembership.objects.filter(user=self.applicant, party=self.party, is_active=True).exists()
        )
        self.party.refresh_from_db()
        self.assertEqual(self.party.member_count, 1)

    def test_cannot_approve_if_already_member_of_another_party(self):
        other_party = make_party(name='Other Party', abbreviation='OP')
        make_membership(self.applicant, other_party)

        request = JoinRequest.objects.create(user=self.applicant, party=self.party)
        with self.assertRaises(ValueError):
            request.approve(self.reviewer)

        request.refresh_from_db()
        self.assertEqual(request.status, 'PENDING')
        self.assertFalse(
            PartyMembership.objects.filter(user=self.applicant, party=self.party).exists()
        )

    def test_reject_sets_status_and_reviewer(self):
        request = JoinRequest.objects.create(user=self.applicant, party=self.party)
        request.reject(self.reviewer)

        request.refresh_from_db()
        self.assertEqual(request.status, 'REJECTED')
        self.assertEqual(request.reviewed_by, self.reviewer)
        self.assertFalse(
            PartyMembership.objects.filter(user=self.applicant, party=self.party).exists()
        )
