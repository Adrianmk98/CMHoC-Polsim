import random
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from forum.models import (
    Cabinet, CabinetPosition,
    PoliticalParty, PositionHistory, Province, Riding,
    UserProfile,
)
from voting.models import Ballot, Bill, BillDebatePost, Vote
from press.models import PressComment, PressRelease
from parties.models import JoinRequest, Party, PartyMembership, PartyRole
from elections.models import CandidateResult, Election, RidingBoundary, RidingElectionResult
from elections.geo import find_overlapping_predecessors
from scores.models import ParliamentSession, PlayerLT, ScoreEntry
from npcs.models import NPCProfile

TEST_PASSWORD = "testpass123"

# How many ridings to generate per province/territory (roughly proportional to
# real seat counts, scaled down - ~163 total instead of the real 338, which is
# still a "big" dataset for testing pagination/maps/elections without taking
# forever to seed).
PROVINCE_RIDING_COUNTS = {
    "ON": 55, "QC": 38, "BC": 20, "AB": 17, "MB": 7, "SK": 7,
    "NS": 6, "NB": 5, "NL": 3, "PE": 2, "YT": 1, "NT": 1, "NU": 1,
}

PROVINCE_CITY_POOLS = {
    "ON": ["Toronto", "Ottawa", "Hamilton", "London", "Kitchener", "Windsor", "Mississauga",
           "Brampton", "Markham", "Vaughan", "Oshawa", "Barrie", "Kingston", "Sudbury",
           "Thunder Bay", "Niagara Falls", "Guelph", "Cambridge", "Sault Ste. Marie", "Peterborough"],
    "QC": ["Montreal", "Quebec City", "Laval", "Gatineau", "Longueuil", "Sherbrooke",
           "Saguenay", "Trois-Rivières", "Terrebonne", "Drummondville", "Saint-Jean", "Rimouski"],
    "BC": ["Vancouver", "Surrey", "Burnaby", "Richmond", "Kelowna", "Victoria", "Kamloops",
           "Nanaimo", "Abbotsford", "Prince George"],
    "AB": ["Calgary", "Edmonton", "Red Deer", "Lethbridge", "Medicine Hat", "Fort McMurray",
           "St. Albert", "Grande Prairie"],
    "MB": ["Winnipeg", "Brandon", "Steinbach"],
    "SK": ["Saskatoon", "Regina", "Moose Jaw"],
    "NS": ["Halifax", "Sydney", "Dartmouth"],
    "NB": ["Saint John", "Fredericton", "Moncton"],
    "NL": ["St. John's", "Corner Brook"],
    "PE": ["Charlottetown", "Summerside"],
    "YT": ["Whitehorse"],
    "NT": ["Yellowknife"],
    "NU": ["Iqaluit"],
}

RIDING_SUFFIXES = ["Centre", "North", "South", "East", "West", "Northeast", "Northwest", "Southeast", "Southwest"]

FIRST_NAMES = [
    "Sarah", "Marcus", "Priya", "Liam", "Fatima", "Jordan", "Elena", "Noah", "Grace", "Caleb",
    "Olivia", "Ethan", "Sophia", "Mason", "Ava", "Lucas", "Mia", "Benjamin", "Charlotte", "Henry",
    "Amara", "Dmitri", "Yuki", "Aaliyah", "Carlos", "Ingrid", "Tariq", "Nadia", "Kwame", "Ananya",
    "Connor", "Isabelle", "Owen", "Maya", "Felix", "Zara", "Gabriel", "Chloe", "Samuel", "Leila",
]
LAST_NAMES = [
    "Chen", "Dubois", "Sharma", "O'Brien", "Khan", "MacDonald", "Petrov", "Beaulieu", "Tremblay",
    "Nguyen", "Singh", "Kowalski", "Rossi", "Johansson", "Lefebvre", "Martinez", "Adebayo", "Okafor",
    "Ferreira", "Ivanov", "Kobayashi", "Hussain", "Larsen", "Costa", "Richter", "Novak", "Andersen",
    "Fontaine", "Girard", "Belanger", "Picard", "Gagnon", "Roy", "Morin", "Bouchard", "Pelletier",
    "MacKenzie", "Campbell", "Stewart", "Fraser",
]

PARTY_CODES = ["LIB", "CON", "NDP", "BQ", "GRN", "PPC", "IND"]

# Rough national vote-share weights used both to decide who wins each riding's
# seed MP seat, and to build a full winners-and-losers candidate slate for
# every riding's election result.
PARTY_WEIGHTS = {"LIB": 35, "CON": 35, "NDP": 15, "GRN": 5, "PPC": 3, "IND": 2}
QC_PARTY_WEIGHTS = {**PARTY_WEIGHTS, "BQ": 25}

DEFAULT_CONTESTING_PARTIES = ["LIB", "CON", "NDP", "GRN", "PPC"]
QC_CONTESTING_PARTIES = ["LIB", "CON", "NDP", "BQ", "GRN"]


def weighted_party_choice(province_code):
    weights = QC_PARTY_WEIGHTS if province_code == "QC" else PARTY_WEIGHTS
    codes, wts = zip(*weights.items())
    return random.choices(codes, weights=wts, k=1)[0]


# Rough real-world anchor point (lng, lat) per province/territory, used to lay
# out schematic (non-geographic) rectangular test polygons in a grid. These
# are placeholder shapes for exercising the map/boundary/predecessor features
# in tests - not real riding geography.
PROVINCE_ANCHORS = {
    "ON": (-85.0, 45.0), "QC": (-72.0, 47.0), "BC": (-123.0, 51.0), "AB": (-114.0, 53.0),
    "MB": (-97.0, 50.0), "SK": (-106.0, 51.0), "NS": (-63.0, 45.0), "NB": (-66.0, 46.0),
    "NL": (-57.0, 49.0), "PE": (-63.0, 46.3), "YT": (-135.0, 64.0), "NT": (-116.0, 65.0),
    "NU": (-85.0, 66.0),
}
GRID_CELL_WIDTH = 0.5
GRID_CELL_HEIGHT = 0.3
GRID_CELL_GAP = 0.05

# Provinces big enough to get a "retired" riding whose shape overlaps two of
# the active grid cells, so the overlap-based predecessor auto-detection has
# something real to find in seeded data.
RETIRED_RIDING_PROVINCES = ["ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB"]


class Command(BaseCommand):
    help = "Seed the database with realistic test data across every app (idempotent, safe to re-run)."

    def handle(self, *args, **options):
        with transaction.atomic():
            provinces = self.seed_provinces()
            ridings = self.seed_ridings(provinces)
            parties = self.seed_forum_parties()
            org_parties = self.seed_party_orgs(parties)
            users, user_party_codes = self.seed_users(ridings, org_parties)
            self.seed_party_leadership(org_parties, users, user_party_codes)
            self.seed_cabinet(users, user_party_codes, parties)
            bills = self.seed_bills(users)
            self.seed_votes_and_debates(bills, users)
            self.seed_press(parties, users)
            self.seed_leadership_and_confidence(org_parties, users)
            election = self.seed_elections(ridings, parties, users, user_party_codes)
            self.seed_boundaries(ridings, election)
            self.seed_scores(users)
            self.seed_npcs(ridings, org_parties)

        self.stdout.write(self.style.SUCCESS("Seed data complete."))

    # --- forum ---

    def seed_provinces(self):
        provinces = {}
        for code, _ in Province.PROVINCE_CHOICES:
            provinces[code], _ = Province.objects.get_or_create(code=code)
        self.stdout.write(f"Provinces: {len(provinces)}")
        return provinces

    def seed_ridings(self, provinces):
        ridings = []
        for province_code, count in PROVINCE_RIDING_COUNTS.items():
            pool = PROVINCE_CITY_POOLS[province_code]
            for name in self._generate_riding_names(pool, RIDING_SUFFIXES, count, seed=province_code):
                riding, created = Riding.objects.get_or_create(
                    name=name,
                    defaults={"population": random.randint(60000, 120000), "is_active": True},
                )
                if created:
                    riding.provinces.add(provinces[province_code])
                ridings.append(riding)
        self.stdout.write(f"Ridings: {len(ridings)}")
        return ridings

    @staticmethod
    def _generate_riding_names(city_pool, suffixes, count, seed):
        """Realistic-sounding riding names ("Toronto North", "Montreal East") built
        from a city pool x suffix pool. Shuffled with a seed tied to `seed`
        (the province code) rather than the global random state, so re-running
        this command always regenerates the *same* set of names per province -
        otherwise every run would create a brand new batch of ridings instead
        of recognizing the ones already seeded."""
        combos = [f"{city} {suffix}" for city in city_pool for suffix in suffixes]
        random.Random(seed).shuffle(combos)
        return combos[:count]

    def seed_forum_parties(self):
        parties = {}
        for code, _ in PoliticalParty.PARTY_CHOICES:
            colors = {
                "LIB": "#D71920", "CON": "#1A4782", "NDP": "#F37021", "BQ": "#00A2E2",
                "GRN": "#3D9B35", "PPC": "#2B2B2B", "IND": "#808080",
            }
            parties[code], _ = PoliticalParty.objects.get_or_create(
                name=code, defaults={"color": colors[code]}
            )
        self.stdout.write(f"Forum parties: {len(parties)}")
        return parties

    def seed_users(self, ridings, org_parties):
        """One elected MP per riding, party assigned by weighted national/Quebec
        vote-share so the overall caucus makeup looks roughly realistic."""
        users = []
        user_party_codes = {}
        for i, riding in enumerate(ridings):
            first, last = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
            username = f"test_mp_{i+1:03d}"
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "email": f"{username}@example.test"},
            )
            if created:
                user.set_password(TEST_PASSWORD)
                user.save()

            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.riding = riding
            profile.role = "MP"
            profile.bio = f"{first} {last} is the Member of Parliament for {riding.name}."
            profile.save()

            if created:
                # Party is only randomly chosen once, at creation - re-running this
                # command must never try to switch an existing user to a different
                # party, since the DB only allows one *active* membership per user.
                province_code = riding.provinces.first().code if riding.provinces.exists() else None
                party_code = weighted_party_choice(province_code)
                # Joining the org triggers the signal that fills in profile.party/PartyHistory
                # (independents have no joinable org, so they simply stay unaffiliated)
                org = org_parties.get(party_code)
                if org:
                    PartyMembership.objects.get_or_create(
                        user=user, party=org, defaults={"is_founding_member": True, "is_active": True},
                    )
            else:
                existing_membership = PartyMembership.objects.filter(user=user, is_active=True).select_related('party').first()
                party_code = existing_membership.party.abbreviation if existing_membership else None

            PositionHistory.objects.get_or_create(
                user_profile=profile, position_type="MP", position_title="Member of Parliament",
                defaults={"riding_obj": riding, "start_date": timezone.now().date() - timedelta(days=365)},
            )
            users.append(user)
            user_party_codes[user.username] = party_code
        self.stdout.write(f"Test MPs: {len(users)}")
        return users, user_party_codes

    def seed_cabinet(self, users, user_party_codes, parties):
        lib_members = [u for u in users if user_party_codes.get(u.username) == "LIB"]
        pool = lib_members if len(lib_members) >= 4 else users
        pm_user = pool[0]

        cabinet, created = Cabinet.objects.get_or_create(
            name="47th Canadian Ministry",
            defaults={
                "prime_minister": pm_user, "government_party": parties["LIB"],
                "start_date": timezone.now().date() - timedelta(days=200),
                "is_current": True, "description": "Test seed cabinet for the 47th Parliament.",
            },
        )
        portfolios = [
            ("PM", "Prime Minister", "Prime Minister", 1, pm_user),
            ("MINISTER", "Finance", "Minister of Finance", 2, pool[1]),
            ("MINISTER", "Foreign Affairs", "Minister of Foreign Affairs", 3, pool[2]),
            ("MINISTER", "Health", "Minister of Health", 4, pool[3] if len(pool) > 3 else pm_user),
        ]
        for position_type, portfolio, title, order, user in portfolios:
            profile = UserProfile.objects.get(user=user)
            CabinetPosition.objects.get_or_create(
                cabinet=cabinet, user_profile=profile, position_type=position_type, portfolio=portfolio,
                defaults={"title": title, "order": order, "start_date": cabinet.start_date},
            )
        self.stdout.write(f"Cabinet: {cabinet.name}")

    # --- voting ---

    def seed_bills(self, users):
        bill_specs = [
            ("C-10", "Budget Implementation Act, 2026", "DRAFT",
             "Implements measures from the 2026 federal budget."),
            ("C-15", "Affordable Housing Act", "SECOND_READING",
             "Establishes a national affordable housing strategy."),
            ("C-22", "Clean Energy Transition Act", "THIRD_READING",
             "Accelerates investment in renewable energy infrastructure."),
            ("C-30", "Veterans Support Enhancement Act", "ROYAL_ASSENT",
             "Expands support programs for veterans and their families."),
            ("C-41", "Digital Privacy Modernization Act", "FAILED",
             "Would have updated digital privacy protections; defeated at second reading."),
        ]
        bills = []
        for number, title, status, summary in bill_specs:
            bill, _ = Bill.objects.get_or_create(
                bill_number=number,
                defaults={
                    "title": title, "sponsor": random.choice(users), "status": status,
                    "summary": summary, "full_text": f"{summary}\n\n(Full legislative text omitted for test data.)",
                },
            )
            bills.append(bill)
        self.stdout.write(f"Bills: {len(bills)}")
        return bills

    def seed_votes_and_debates(self, bills, users):
        for bill in bills:
            for stage in ["FIRST_READING", "SECOND_READING"]:
                if bill.status in ("DRAFT",) and stage != "FIRST_READING":
                    continue
                for user in random.sample(users, k=min(3, len(users))):
                    BillDebatePost.objects.get_or_create(
                        bill=bill, reading_stage=stage, author=user,
                        defaults={"content": f"{user.first_name} {user.last_name} speaks on {bill.bill_number} "
                                              f"at the {stage.replace('_', ' ').lower()} stage."},
                    )
            if bill.status in ("THIRD_READING", "ROYAL_ASSENT", "FAILED"):
                vote, _ = Vote.objects.get_or_create(
                    bill=bill, vote_type="SECOND",
                    defaults={
                        "description": f"Second reading vote on {bill.bill_number}",
                        "closes_at": timezone.now() - timedelta(days=1),
                        "is_active": False, "created_by": users[0],
                    },
                )
                for user in users:
                    choice = "YEA" if bill.status != "FAILED" else random.choice(["YEA", "NAY"])
                    Ballot.objects.get_or_create(vote_session=vote, voter=user, defaults={"vote": choice})
        self.stdout.write("Debate posts and votes seeded.")

    # --- press ---

    def seed_press(self, parties, users):
        releases = [
            ("LIB", "Government Announces New Housing Investment", "ANNOUNCEMENT",
             "The government today announced a major new investment in affordable housing."),
            ("CON", "Opposition Responds to Budget Overspending", "RESPONSE",
             "The Official Opposition criticized the government's latest spending commitments."),
            ("NDP", "NDP Calls for Expanded Pharmacare Coverage", "POLICY",
             "The NDP is calling on the government to expand pharmacare to cover more conditions."),
        ]
        for party_code, title, category, content in releases:
            pr, created = PressRelease.objects.get_or_create(
                title=title,
                defaults={
                    "author": users[0], "party": parties[party_code], "content": content,
                    "category": category,
                },
            )
            if created:
                for user in random.sample(users, k=min(2, len(users))):
                    PressComment.objects.create(press_release=pr, author=user, content="Thanks for sharing this update.")
        self.stdout.write("Press releases seeded.")

    # --- parties (org app) ---

    def seed_party_orgs(self, parties):
        """Create the actual joinable party orgs - this is what UserProfile.party/PartyHistory
        point at. Leadership roles are assigned afterwards, once seed_users exists, by seed_leadership_roles."""
        org_specs = [
            ("Liberal Party of Canada", "LIB", "CENTER_LEFT"),
            ("Conservative Party of Canada", "CON", "RIGHT"),
            ("New Democratic Party", "NDP", "LEFT"),
            ("Bloc Québécois", "BQ", "CENTER_LEFT"),
            ("Green Party of Canada", "GRN", "LEFT"),
            ("People's Party of Canada", "PPC", "RIGHT"),
        ]
        org_parties = {}
        for name, code, ideology in org_specs:
            org, _ = Party.objects.get_or_create(
                name=name,
                defaults={
                    "abbreviation": code, "ideology": ideology,
                    "platform": f"The {name} platform for the 47th Parliament.",
                },
            )
            org_parties[code] = org
        self.stdout.write(f"Party orgs: {len(org_parties)}")
        return org_parties

    def seed_party_leadership(self, org_parties, users, user_party_codes):
        for code in ["LIB", "CON", "NDP", "BQ", "GRN", "PPC"]:
            org = org_parties.get(code)
            if not org:
                continue
            members = [u for u in users if user_party_codes.get(u.username) == code]
            if not members:
                continue
            leader = members[0]
            PartyRole.objects.get_or_create(
                party=org, user=leader, role="LEADER", defaults={"appointed_by": leader},
            )
            if len(members) > 1:
                press_sec = members[1]
                PartyRole.objects.get_or_create(
                    party=org, user=press_sec, role="PRESS", defaults={"appointed_by": leader},
                )

    def seed_leadership_and_confidence(self, org_parties, users):
        ndp = org_parties.get("NDP")
        if not ndp:
            return
        election, created = LeadershipElectionCompat(ndp)
        self.stdout.write("Leadership/confidence votes seeded.")

    # --- elections ---

    def seed_elections(self, ridings, parties, users, user_party_codes):
        """One full federal election with a real winners-and-losers candidate
        slate per riding: every riding gets 4-6 CandidateResult rows (the
        seeded MP plus freshly-created losing candidates), with vote shares
        weighted so the winner clearly wins but every loser gets real votes."""
        election, _ = Election.objects.get_or_create(
            name="46th General Election",
            defaults={
                "election_type": "FEDERAL", "election_date": timezone.now().date() - timedelta(days=400),
                "is_completed": True, "total_seats": len(ridings),
            },
        )

        profile_by_username = {u.username: UserProfile.objects.get(user=u) for u in users}
        candidate_counter = 0
        results_created = 0

        for riding, user in zip(ridings, users):
            if RidingElectionResult.objects.filter(election=election, riding=riding).exists():
                continue  # idempotent: don't re-seed a riding that already has a result

            winner_profile = profile_by_username[user.username]
            winner_party_code = user_party_codes.get(user.username)
            province_code = riding.provinces.first().code if riding.provinces.exists() else None
            contesting = list(QC_CONTESTING_PARTIES if province_code == "QC" else DEFAULT_CONTESTING_PARTIES)
            if winner_party_code and winner_party_code not in contesting:
                contesting.append(winner_party_code)

            # Give every contesting party a random base weight, then boost the
            # winner's so they clearly come out ahead - but every other party
            # still gets a real, non-zero vote total.
            weights = {code: random.uniform(0.4, 1.0) for code in contesting}
            weights[winner_party_code] = weights.get(winner_party_code, 0.4) * random.uniform(1.8, 2.6)
            total_weight = sum(weights.values())

            total_votes = random.randint(28000, 55000)
            result = RidingElectionResult.objects.create(
                election=election, riding=riding,
                winner=winner_profile, winning_party=parties.get(winner_party_code),
                total_votes_cast=total_votes,
                total_registered_voters=total_votes + random.randint(5000, 18000),
            )

            for code in contesting:
                votes = max(1, int(total_votes * (weights[code] / total_weight)))
                if code == winner_party_code:
                    candidate_profile = winner_profile
                    is_incumbent = True
                else:
                    candidate_counter += 1
                    first, last = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
                    username = f"test_candidate_{candidate_counter:04d}"
                    candidate_user, created = User.objects.get_or_create(
                        username=username,
                        defaults={"first_name": first, "last_name": last, "email": f"{username}@example.test"},
                    )
                    if created:
                        candidate_user.set_unusable_password()
                        candidate_user.save()
                    candidate_profile, _ = UserProfile.objects.get_or_create(user=candidate_user)
                    is_incumbent = False

                CandidateResult.objects.create(
                    riding_result=result, candidate=candidate_profile, party=parties.get(code),
                    votes=votes, is_winner=(code == winner_party_code), is_incumbent=is_incumbent,
                )
            results_created += 1

        self.stdout.write(
            f"Election results: {RidingElectionResult.objects.filter(election=election).count()} "
            f"({results_created} newly seeded), candidates: {CandidateResult.objects.filter(riding_result__election=election).count()}"
        )
        return election

    # --- riding boundaries / map ---

    def seed_boundaries(self, ridings, election):
        """Give every active riding a schematic (non-geographic) rectangular
        polygon laid out in a grid per province, plus a handful of retired
        ridings whose polygons deliberately overlap two active cells each -
        so the map, boundary-drawing, and overlap-based predecessor
        auto-detection features all have real test data without anyone
        having to hand-draw anything first."""
        retired_election, _ = Election.objects.get_or_create(
            name="45th General Election",
            defaults={
                "election_type": "FEDERAL",
                "election_date": timezone.now().date() - timedelta(days=1500),
                "is_completed": True,
            },
        )

        by_province = {}
        for riding in ridings:
            code = riding.provinces.first().code if riding.provinces.exists() else None
            if code:
                by_province.setdefault(code, []).append(riding)

        grid_cells = {}  # riding.id -> (lng0, lat0, lng1, lat1)
        for code, province_ridings in by_province.items():
            anchor_lng, anchor_lat = PROVINCE_ANCHORS.get(code, (-95.0, 55.0))
            cols = max(1, int(len(province_ridings) ** 0.5) + 1)
            for i, riding in enumerate(province_ridings):
                col, row = i % cols, i // cols
                lng0 = anchor_lng + col * (GRID_CELL_WIDTH + GRID_CELL_GAP)
                lat0 = anchor_lat + row * (GRID_CELL_HEIGHT + GRID_CELL_GAP)
                lng1, lat1 = lng0 + GRID_CELL_WIDTH, lat0 + GRID_CELL_HEIGHT
                grid_cells[riding.id] = (lng0, lat0, lng1, lat1)

                RidingBoundary.objects.get_or_create(
                    riding=riding, effective_election=election,
                    defaults={"boundary": self._rect_polygon(lng0, lat0, lng1, lat1)},
                )

        self.stdout.write(f"Riding boundaries: {RidingBoundary.objects.filter(effective_election=election).count()}")

        retired_count = 0
        for code in RETIRED_RIDING_PROVINCES:
            province_ridings = by_province.get(code)
            if not province_ridings or len(province_ridings) < 2:
                continue
            a, b = province_ridings[0], province_ridings[1]
            lng0_a, lat0_a, lng1_a, lat1_a = grid_cells[a.id]
            lng0_b, lat0_b, lng1_b, lat1_b = grid_cells[b.id]
            lng0, lng1 = min(lng0_a, lng0_b), max(lng1_a, lng1_b)
            lat0, lat1 = min(lat0_a, lat0_b), max(lat1_a, lat1_b)

            retired, created = Riding.objects.get_or_create(
                name=f"{a.name.split(' ')[0]}—{b.name.split(' ')[0]} (Former)",
                defaults={"is_active": False, "population": random.randint(55000, 90000)},
            )
            if created:
                province = a.provinces.first()
                if province:
                    retired.provinces.add(province)

            RidingBoundary.objects.get_or_create(
                riding=retired, effective_election=retired_election,
                defaults={"boundary": self._rect_polygon(lng0, lat0, lng1, lat1)},
            )
            retired_count += 1

            # Mirror what the live drawing tool does: auto-link predecessors
            # whose shape overlaps, now that this retired riding exists.
            for active_riding in (a, b):
                active_boundary = RidingBoundary.objects.filter(riding=active_riding, effective_election=election).first()
                if not active_boundary:
                    continue
                for predecessor in find_overlapping_predecessors(active_riding, active_boundary.boundary):
                    active_riding.predecessors.add(predecessor)

        self.stdout.write(f"Retired ridings with overlapping boundaries: {retired_count}")

    @staticmethod
    def _rect_polygon(lng0, lat0, lng1, lat1):
        return {
            "type": "Polygon",
            "coordinates": [[[lng0, lat0], [lng0, lat1], [lng1, lat1], [lng1, lat0], [lng0, lat0]]],
        }

    # --- scores ---

    def seed_scores(self, users):
        session, _ = ParliamentSession.objects.get_or_create(
            name="47th Parliament", defaults={"start_date": timezone.now().date() - timedelta(days=200), "is_active": True},
        )
        for user in users:
            PlayerLT.objects.get_or_create(session=session, user=user, defaults={"lt_score": random.randint(10, 100)})
            ScoreEntry.objects.get_or_create(
                session=session, user=user, score_type="DEBATE", description="Seeded test debate contribution",
                defaults={"score": random.randint(1, 10), "created_by": user},
            )
        self.stdout.write("Scores seeded.")

    # --- npcs ---

    def seed_npcs(self, ridings, org_parties):
        import os
        from django.conf import settings as dj_settings

        personas_dir = os.path.join(dj_settings.BASE_DIR, "npcs", "personas")
        persona_files = [
            ("1_green_eco_socialist.txt", "GRN", "npc_green_mp"),
            ("2_ndp_labour_organizer.txt", "NDP", "npc_ndp_mp"),
            ("3_liberal_pragmatist.txt", "LIB", "npc_liberal_mp"),
            ("4_bq_quebec_nationalist.txt", "BQ", "npc_bq_mp"),
            ("5_independent_swing_voter.txt", "IND", "npc_independent_mp"),
            ("6_conservative_fiscal_hawk.txt", "CON", "npc_conservative_mp"),
            ("7_ppc_populist_libertarian.txt", "PPC", "npc_ppc_mp"),
        ]
        used_ridings = ridings[len(persona_files) * -1:]
        created_count = 0
        for (filename, party_code, username), riding in zip(persona_files, used_ridings):
            if NPCProfile.objects.filter(user_profile__user__username=username).exists():
                continue
            path = os.path.join(personas_dir, filename)
            if not os.path.exists(path):
                continue
            with open(path, "r", encoding="utf-8") as f:
                persona_text = f.read().strip()

            user = User.objects.create(username=username)
            user.set_unusable_password()
            user.save()
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.riding = riding
            profile.role = "MP"
            profile.save()

            # IND has no joinable org - an independent NPC simply has no party membership
            org = org_parties.get(party_code)
            if org:
                PartyMembership.objects.get_or_create(
                    user=user, party=org, defaults={"is_active": True},
                )

            NPCProfile.objects.create(user_profile=profile, persona=persona_text)
            created_count += 1
        self.stdout.write(f"NPCs seeded: {created_count}")


def LeadershipElectionCompat(party):
    """Minimal leadership election + one confidence vote, created lazily so an import error here can't break the rest of seeding."""
    from parties.models import ConfidenceVote, LeadershipCandidate, LeadershipElection

    election, created = LeadershipElection.objects.get_or_create(
        party=party, title=f"{party.name} Leadership Review",
        defaults={"closes_at": timezone.now() + timedelta(days=14), "trigger": "SCHEDULED"},
    )
    if created and party.leader:
        LeadershipCandidate.objects.get_or_create(election=election, user=party.leader)

    if party.leader:
        ConfidenceVote.objects.get_or_create(
            party=party, target_leader=party.leader,
            defaults={
                "reason": "Routine test confidence vote seeded for QA purposes.",
                "initiated_by": party.leader, "closes_at": timezone.now() + timedelta(days=7),
            },
        )
    return election, created
