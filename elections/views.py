from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db.models import Sum, Count
from django.utils import timezone
from django.views.decorators.cache import cache_page
from forum.models import Riding
from parties.models import Party, PartyMembership
from moderator.audit import log_action, log_denied
from moderator.permissions import can_manage_elections
from .models import (
    Election, RidingElectionResult, CandidateResult, RidingBoundary,
    RidingCandidacy, RidingNominationContest, RidingNominationCandidate, RidingNominationVote,
)
from .forms import RidingCandidacyForm, RidingNominationContestForm, RidingNominationCandidateForm


def election_list(request):
    """List all elections"""
    elections = Election.objects.all()
    
    # Separate federal and by-elections
    federal_elections = elections.filter(election_type='FEDERAL')
    by_elections = elections.filter(election_type='BY_ELECTION')
    
    context = {
        'federal_elections': federal_elections,
        'by_elections': by_elections,
    }
    return render(request, 'election_list.html', context)


@cache_page(60 * 5)
def election_detail(request, election_id):
    """Detailed view of an election with all results"""
    election = get_object_or_404(Election, pk=election_id)
    
    # Get all riding results
    riding_results = election.riding_results.all().select_related(
        'riding', 'winner', 'winner__party', 'winning_party'
    ).prefetch_related('riding__provinces').order_by('riding__name')
    
    # Get seat totals by party
    seat_totals = election.calculate_seat_totals()
    
    # Group results by province
    results_by_province = {}
    for result in riding_results:
        province = str(result.riding.provinces.first()) if result.riding.provinces.exists() else 'Unknown'
        if province not in results_by_province:
            results_by_province[province] = []
        results_by_province[province].append(result)
    
    # Calculate statistics
    total_votes = sum(r.total_votes_cast for r in riding_results)
    completed_ridings = riding_results.filter(winner__isnull=False).count()
    total_ridings = riding_results.count()
    
    context = {
        'election': election,
        'riding_results': riding_results,
        'results_by_province': results_by_province,
        'seat_totals': seat_totals,
        'total_votes': total_votes,
        'completed_ridings': completed_ridings,
        'total_ridings': total_ridings,
    }
    return render(request, 'election_detail.html', context)


@cache_page(60 * 5)
def riding_result_detail(request, result_id):
    """Detailed results for a specific riding in an election"""
    riding_result = get_object_or_404(RidingElectionResult, pk=result_id)
    
    # Get all candidates
    candidates = riding_result.candidate_results.all().select_related('candidate__user', 'party')
    
    # Get historical results for this riding
    historical_results = RidingElectionResult.objects.filter(
        riding=riding_result.riding
    ).exclude(pk=result_id).select_related('election', 'winner', 'winning_party').order_by('-election__election_date')
    
    context = {
        'riding_result': riding_result,
        'candidates': candidates,
        'historical_results': historical_results,
    }
    return render(request, 'riding_result_detail.html', context)


@cache_page(60 * 5)
def riding_election_history(request, riding_id):
    """Complete election history for a specific riding"""
    from forum.models import Riding
    
    riding = get_object_or_404(Riding, pk=riding_id)
    
    # Get all election results for this riding
    results = RidingElectionResult.objects.filter(
        riding=riding
    ).select_related('election', 'winner', 'winner__party', 'winning_party').order_by('-election__election_date')
    
    # Get party history (who won when)
    party_timeline = []
    for result in results:
        if result.winner:
            party_timeline.append({
                'election': result.election,
                'winner': result.winner,
                'party': result.winning_party,
                'votes': result.total_votes_cast,
                'turnout': result.turnout_percentage,
            })
    
    context = {
        'riding': riding,
        'results': results,
        'party_timeline': party_timeline,
    }
    return render(request, 'riding_history.html', context)


@cache_page(60 * 5)
def compare_elections(request):
    """Compare two or more elections"""
    election_ids = request.GET.getlist('elections')
    
    if not election_ids:
        # Show selection page
        all_elections = Election.objects.filter(election_type='FEDERAL', is_completed=True)
        context = {'all_elections': all_elections}
        return render(request, 'compare_select.html', context)
    
    # Get selected elections
    elections = Election.objects.filter(id__in=election_ids).order_by('election_date')
    
    if elections.count() < 2:
        context = {'error': 'Please select at least 2 elections to compare'}
        return render(request, 'compare_select.html', context)
    
    # Build comparison data
    comparison_data = {}
    
    for election in elections:
        seat_totals = election.calculate_seat_totals()
        comparison_data[election.id] = {
            'election': election,
            'seat_totals': seat_totals,
        }
    
    context = {
        'elections': elections,
        'comparison_data': comparison_data,
    }
    return render(request, 'compare_elections.html', context)


@cache_page(60 * 5)
def election_map(request, election_id):
    """Electoral map: ridings colored by winning party, using whichever
    boundaries are in effect as of this election (mod-drawn, see
    RidingBoundary). Uses Leaflet + OpenStreetMap - no API key needed."""
    election = get_object_or_404(Election, pk=election_id)
    riding_results = election.riding_results.select_related('riding').count()
    mapped_count = sum(
        1 for result in election.riding_results.select_related('riding')
        if RidingBoundary.objects.as_of(result.riding, election)
    )
    context = {
        'election': election,
        'total_ridings': riding_results,
        'mapped_ridings': mapped_count,
        'unmapped_ridings': riding_results - mapped_count,
    }
    return render(request, 'election_map.html', context)


@cache_page(60 * 5)
def election_map_data(request, election_id):
    """GeoJSON FeatureCollection of every riding that has a boundary in effect
    as of this election, colored by winning party. Ridings with no boundary
    drawn yet are left out - the map page reports how many are missing."""
    election = get_object_or_404(Election, pk=election_id)
    riding_results = election.riding_results.select_related(
        'riding', 'winner', 'winner__user', 'winning_party'
    )

    features = []
    for result in riding_results:
        boundary = RidingBoundary.objects.as_of(result.riding, election)
        if not boundary:
            continue
        party = result.winning_party
        features.append({
            'type': 'Feature',
            'geometry': boundary.boundary,
            'properties': {
                'riding_id': result.riding_id,
                'riding_name': result.riding.name,
                'winner': result.winner.user.username if result.winner else None,
                'party_name': party.get_name_display() if party else 'Independent/Vacant',
                'party_color': party.color if party else '#808080',
                'votes': result.total_votes_cast,
            },
        })

    return JsonResponse({'type': 'FeatureCollection', 'features': features})


@cache_page(60 * 5)
def party_election_history(request, party_id):
    """Show a party's performance across all elections"""
    from forum.models import PoliticalParty
    
    party = get_object_or_404(PoliticalParty, pk=party_id)
    
    # Get all elections where party won seats
    elections_data = []
    
    for election in Election.objects.filter(election_type='FEDERAL', is_completed=True).order_by('-election_date'):
        seats_won = election.riding_results.filter(winning_party=party).count()
        total_votes = sum(
            cr.votes for cr in CandidateResult.objects.filter(
                riding_result__election=election,
                party=party
            )
        )
        
        if seats_won > 0 or total_votes > 0:
            elections_data.append({
                'election': election,
                'seats': seats_won,
                'votes': total_votes,
            })
    
    context = {
        'party': party,
        'elections_data': elections_data,
    }
    return render(request, 'party_history.html', context)


# ============================================================================
# RIDING CANDIDACY (by-law s.9-10)
# ============================================================================

def _user_active_party(user):
    membership = PartyMembership.objects.filter(user=user, is_active=True).select_related('party').first()
    return membership.party if membership else None


@login_required
def declare_candidacy(request, election_id, riding_id):
    """Self-declare candidacy for a riding in an election. Party is taken from the
    user's active party membership, if any; otherwise it's an independent run."""
    election = get_object_or_404(Election, pk=election_id)
    riding = get_object_or_404(Riding, pk=riding_id)
    profile = request.user.profile

    existing = RidingCandidacy.objects.filter(election=election, riding=riding, candidate=profile).first()
    if existing and existing.status in ('PENDING', 'APPROVED'):
        messages.error(request, 'You have already declared candidacy in this riding for this election.')
        return redirect('elections:election_detail', election_id=election_id)

    if request.method == 'POST':
        form = RidingCandidacyForm(request.POST)
        if form.is_valid():
            candidacy = form.save(commit=False)
            candidacy.pk = existing.pk if existing else None
            candidacy.election = election
            candidacy.riding = riding
            candidacy.candidate = profile
            candidacy.party = _user_active_party(request.user)
            candidacy.status = 'PENDING'
            candidacy.reviewed_by = None
            candidacy.reviewed_at = None
            candidacy.save()

            log_action(request.user, 'create', candidacy, view_name='declare_candidacy')
            messages.success(request, f'Candidacy declared for {riding.name}. It is pending approval.')
            return redirect('elections:election_detail', election_id=election_id)
    else:
        form = RidingCandidacyForm()

    context = {
        'election': election,
        'riding': riding,
        'form': form,
    }
    return render(request, 'declare_candidacy.html', context)


@login_required
def withdraw_candidacy(request, pk):
    """Withdraw your own declared candidacy."""
    candidacy = get_object_or_404(RidingCandidacy, pk=pk, candidate__user=request.user)

    if request.method == 'POST':
        candidacy.withdraw()
        log_action(request.user, 'update', candidacy, view_name='withdraw_candidacy', changes={'status': ['PENDING/APPROVED', 'WITHDRAWN']})
        messages.success(request, 'Your candidacy has been withdrawn.')

    return redirect('elections:election_detail', election_id=candidacy.election_id)


@login_required
def manage_candidacies(request, election_id, riding_id):
    """Queue of pending candidacies for a riding - party leadership sees their own
    party's declarations, moderators see independents (and everything)."""
    election = get_object_or_404(Election, pk=election_id)
    riding = get_object_or_404(Riding, pk=riding_id)

    is_mod = can_manage_elections(request.user) or request.user.is_staff
    user_party = _user_active_party(request.user)

    pending = RidingCandidacy.objects.filter(election=election, riding=riding, status='PENDING').select_related('candidate__user', 'party')
    if not is_mod:
        if not user_party or not user_party.can_user_manage(request.user):
            messages.error(request, 'You do not have permission to manage candidacies here.')
            return redirect('elections:election_detail', election_id=election_id)
        pending = pending.filter(party=user_party)

    context = {
        'election': election,
        'riding': riding,
        'pending_candidacies': pending,
    }
    return render(request, 'manage_candidacies.html', context)


@login_required
def approve_candidacy(request, pk):
    """Approve a declared candidacy (party leadership or moderator)."""
    candidacy = get_object_or_404(RidingCandidacy, pk=pk)

    if not candidacy.can_user_review(request.user):
        log_denied(request.user, 'approve_candidacy', candidacy, view_name='approve_candidacy', reason='Not party leadership or moderator')
        messages.error(request, 'You do not have permission to approve this candidacy.')
        return redirect('elections:manage_candidacies', election_id=candidacy.election_id, riding_id=candidacy.riding_id)

    if request.method == 'POST':
        candidacy.approve(request.user)
        log_action(request.user, 'approve', candidacy, view_name='approve_candidacy')
        messages.success(request, f'{candidacy.candidate.user.username}\'s candidacy has been approved.')

    return redirect('elections:manage_candidacies', election_id=candidacy.election_id, riding_id=candidacy.riding_id)


@login_required
def reject_candidacy(request, pk):
    """Reject a declared candidacy (party leadership or moderator)."""
    candidacy = get_object_or_404(RidingCandidacy, pk=pk)

    if not candidacy.can_user_review(request.user):
        log_denied(request.user, 'reject_candidacy', candidacy, view_name='reject_candidacy', reason='Not party leadership or moderator')
        messages.error(request, 'You do not have permission to reject this candidacy.')
        return redirect('elections:manage_candidacies', election_id=candidacy.election_id, riding_id=candidacy.riding_id)

    if request.method == 'POST':
        candidacy.reject(request.user)
        log_action(request.user, 'reject', candidacy, view_name='reject_candidacy')
        messages.success(request, f'{candidacy.candidate.user.username}\'s candidacy has been rejected.')

    return redirect('elections:manage_candidacies', election_id=candidacy.election_id, riding_id=candidacy.riding_id)


# ============================================================================
# RIDING NOMINATION CONTESTS (by-law s.46)
# ============================================================================

@login_required
def call_nomination_contest(request, election_id, riding_id, party_id):
    """Call a nomination contest for a riding (s.46.3 - party leader/designated
    contact only)."""
    election = get_object_or_404(Election, pk=election_id)
    riding = get_object_or_404(Riding, pk=riding_id)
    party = get_object_or_404(Party, pk=party_id)

    if not party.can_user_manage(request.user):
        log_denied(request.user, 'call_nomination_contest', party, view_name='call_nomination_contest', reason='Not party leadership')
        messages.error(request, 'Only party leadership can call a nomination contest.')
        return redirect('elections:election_detail', election_id=election_id)

    if RidingNominationContest.objects.filter(election=election, riding=riding, party=party, is_active=True).exists():
        messages.error(request, 'There is already an active nomination contest for this riding.')
        return redirect('elections:election_detail', election_id=election_id)

    if request.method == 'POST':
        form = RidingNominationContestForm(request.POST)
        if form.is_valid():
            contest = form.save(commit=False)
            contest.election = election
            contest.riding = riding
            contest.party = party
            contest.called_by = request.user
            contest.save()

            log_action(request.user, 'create', contest, view_name='call_nomination_contest')
            messages.success(request, f'Nomination contest called for {riding.name}.')
            return redirect('elections:nomination_contest_detail', pk=contest.pk)
    else:
        default_closes = timezone.now() + timedelta(days=7)
        form = RidingNominationContestForm(initial={'opens_at': timezone.now(), 'closes_at': default_closes})

    context = {
        'election': election,
        'riding': riding,
        'party': party,
        'form': form,
    }
    return render(request, 'call_nomination_contest.html', context)


def nomination_contest_detail(request, pk):
    """Public, read-only view of a riding nomination contest."""
    contest = get_object_or_404(RidingNominationContest, pk=pk)
    candidates = contest.get_candidates()
    for candidate in candidates:
        candidate.vote_count = candidate.get_vote_count()

    can_vote = False
    already_nominated = False
    if request.user.is_authenticated:
        can_vote = contest.can_vote(request.user)
        already_nominated = RidingNominationCandidate.objects.filter(contest=contest, user_profile=request.user.profile).exists()

    context = {
        'contest': contest,
        'candidates': candidates,
        'can_vote': can_vote,
        'already_nominated': already_nominated,
    }
    return render(request, 'nomination_contest_detail.html', context)


@login_required
def nominate_for_riding(request, contest_id):
    """Self-nominate within a riding nomination contest."""
    contest = get_object_or_404(RidingNominationContest, pk=contest_id)
    profile = request.user.profile

    if not PartyMembership.objects.filter(user=request.user, party=contest.party, is_active=True).exists():
        messages.error(request, 'You must be a member of this party to run in its nomination contest.')
        return redirect('elections:nomination_contest_detail', pk=contest_id)

    if RidingNominationCandidate.objects.filter(contest=contest, user_profile=profile).exists():
        messages.error(request, 'You are already nominated in this contest.')
        return redirect('elections:nomination_contest_detail', pk=contest_id)

    if request.method == 'POST':
        form = RidingNominationCandidateForm(request.POST)
        if form.is_valid():
            candidate = form.save(commit=False)
            candidate.contest = contest
            candidate.user_profile = profile
            candidate.save()
            log_action(request.user, 'create', candidate, view_name='nominate_for_riding')

            messages.success(request, f'You have been nominated for {contest.riding.name}!')
            return redirect('elections:nomination_contest_detail', pk=contest_id)
    else:
        form = RidingNominationCandidateForm()

    context = {
        'contest': contest,
        'form': form,
    }
    return render(request, 'nominate_for_riding.html', context)


@login_required
def vote_in_nomination_contest(request, contest_id, candidate_id):
    """Cast a vote in a riding nomination contest."""
    contest = get_object_or_404(RidingNominationContest, pk=contest_id)
    candidate = get_object_or_404(RidingNominationCandidate, pk=candidate_id, contest=contest)

    if not contest.can_vote(request.user):
        messages.error(request, 'You cannot vote in this contest.')
        return redirect('elections:nomination_contest_detail', pk=contest_id)

    if request.method == 'POST':
        vote = RidingNominationVote.objects.create(contest=contest, candidate=candidate, voter=request.user)
        log_action(request.user, 'create', vote, view_name='vote_in_nomination_contest')
        messages.success(request, f'Vote cast for {candidate.user_profile.user.username}!')

    return redirect('elections:nomination_contest_detail', pk=contest_id)


@login_required
def close_nomination_contest(request, pk):
    """Close a nomination contest and calculate its winner (party leadership or staff)."""
    contest = get_object_or_404(RidingNominationContest, pk=pk)

    if not (request.user.is_staff or contest.party.can_user_manage(request.user)):
        log_denied(request.user, 'close_nomination_contest', contest, view_name='close_nomination_contest', reason='Not party leadership or staff')
        messages.error(request, 'Only party leadership or staff can close this contest.')
        return redirect('elections:nomination_contest_detail', pk=pk)

    if request.method == 'POST':
        contest.calculate_results()
        log_action(request.user, 'update', contest, view_name='close_nomination_contest', changes={'is_completed': [False, True]})
        messages.success(request, 'Nomination contest closed and results calculated.')

    return redirect('elections:nomination_contest_detail', pk=pk)