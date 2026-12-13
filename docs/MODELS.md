# Data model

All tables are Django ORM models (no raw SQL/other ORM). This tracks every model
and its relationships, grouped by app. See [ARCHITECTURE.md](ARCHITECTURE.md) for
how the apps fit together.

Notation: `FK` = ForeignKey, `O2O` = OneToOneField, `M2M` = ManyToManyField.

## forum

- **Province** — `code`, `region`.
- **Riding** — `name`, `population`, `lean` · M2M `provinces`→Province · FK
  `baseline_party`→PoliticalParty.
- **PoliticalParty** — fixed real-world party enum (LIB/CON/NDP/BQ/GRN/PPC/IND),
  `color`.
- **UserProfile** — O2O `user`→auth.User · FK `party`→parties.Party · FK
  `riding`→Riding.
- **PositionHistory** — FK `user_profile`→UserProfile · FK `riding_obj`→Riding ·
  `position_type`, `start_date`/`end_date`.
- **PartyHistory** — FK `user_profile`→UserProfile · FK `party`→parties.Party.
- **Cabinet** — FK `prime_minister`→auth.User · FK `government_party`→PoliticalParty.
- **CabinetPosition** — FK `cabinet`→Cabinet · FK `user_profile`→UserProfile.

## parties

- **Party** — `name`, `abbreviation`, `ideology` · FK
  `political_party`→forum.PoliticalParty · FK `leader`/`press_secretary`→auth.User.
- **PartyMembership** — FK `user`→auth.User · FK `party`→Party (one active
  membership per user, enforced by a unique constraint).
- **PartyRole** — FK `party`→Party · FK `user`→auth.User · FK
  `appointed_by`→auth.User.
- **LeadershipElection** — FK `party`→Party · FK `winner`→auth.User.
- **LeadershipCandidate** — FK `election`→LeadershipElection · FK
  `user`/`nominated_by`→auth.User.
- **LeadershipVote** — FK `election`→LeadershipElection · FK
  `candidate`→LeadershipCandidate · FK `voter`→auth.User.
- **ConfidenceVote** — FK `party`→Party · FK `target_leader`/`initiated_by`→auth.User.
- **ConfidenceBallot** — FK `confidence_vote`→ConfidenceVote · FK `voter`→auth.User.
- **JoinRequest** — FK `user`/`reviewed_by`→auth.User · FK `party`→Party.

## elections

Imports `forum.Riding`, `forum.UserProfile`, `forum.PoliticalParty`, `forum.Province`,
`forum.PositionHistory` directly.

- **Election** — `election_type`, `election_date` · FK `riding`→forum.Riding
  (by-elections only).
- **RidingElectionResult** — FK `election`→Election · FK `riding`→forum.Riding · FK
  `winner`/`previous_winner`→forum.UserProfile · FK
  `winning_party`/`previous_party`→forum.PoliticalParty.
- **CandidateResult** — FK `riding_result`→RidingElectionResult · FK
  `candidate`→forum.UserProfile · FK `party`→forum.PoliticalParty.
- **PartyModifier** — FK `election`→Election · FK `party`→forum.PoliticalParty.
- **NationalPoll** — FK `election`→Election · FK `party`→forum.PoliticalParty.
- **RegionalPoll** — FK `election`→Election · FK `party`→forum.PoliticalParty ·
  `region` (from `forum.Province.REGION_CHOICES`).
- **ElectionRegionSeats** — FK `election`→Election · `region`.
- **RegionalListSeat** — FK `election`→Election · FK `party`→forum.PoliticalParty ·
  `region`.

## voting

- **Bill** — `bill_number`, `chamber`, `status` · FK `sponsor`/`seconder`→auth.User.
- **Vote** — FK `bill`→Bill · FK `created_by`→auth.User.
- **Ballot** — FK `vote_session`→Vote · FK `voter`→auth.User.
- **PlayerHistory** — O2O `user`→auth.User (aggregated voting/bill stats).
- **BillDebatePost** — FK `bill`→Bill · FK `author`→auth.User.

## scores

- **ParliamentSession** — `name`, `start_date`/`end_date`, `is_active`.
- **PlayerLT** — FK `session`→ParliamentSession · FK `user`→auth.User.
- **ScoreEntry** — FK `session`→ParliamentSession · FK
  `user`/`created_by`→auth.User · loose (non-FK) integer ids: `bill_id`,
  `press_release_id`, `thread_id`, `debate_post_id`.

## press

Imports `forum.PoliticalParty` directly.

- **PressRelease** — FK `author`→auth.User · FK `party`→forum.PoliticalParty.
- **PressImage** — FK `press_release`→PressRelease.
- **PressComment** — FK `press_release`→PressRelease · FK `author`→auth.User.

## notifications

- **Notification** — FK `user`→auth.User · loose (non-FK) integer ids:
  `related_bill_id`, `related_vote_id`, `related_thread_id`, `related_user_id`.
- **NotificationPreference** — O2O `user`→auth.User.

## npcs

Imports `forum.UserProfile` directly.

- **NPCProfile** — O2O `user_profile`→forum.UserProfile · O2O
  `party`→parties.Party (set when the NPC is a party HQ account).

## chirps

- **Chirp** — FK `author`→auth.User.

## moderator

- **ModeratorProfile** — O2O `user`→auth.User · FK `granted_by`→auth.User.
- **AuditLog** — FK `actor`→auth.User · loose (non-FK) `target_type`/`target_id`.

## Hub nodes

- **`auth.User`** is the central node — almost every app FKs into it directly
  (sponsor, author, voter, actor, etc.).
- **`forum.UserProfile`** is the secondary hub: `elections` (candidate/winner),
  `npcs`, and `forum` itself (PositionHistory, PartyHistory, CabinetPosition) all
  key off it rather than `auth.User` directly.

## Loose (non-FK) references

A few models store plain integer ids instead of real foreign keys — no referential
integrity, no cascade behavior, and they can go stale if the target row is deleted:

- `scores.ScoreEntry` — `bill_id`, `press_release_id`, `thread_id`, `debate_post_id`
- `notifications.Notification` — `related_bill_id`, `related_vote_id`,
  `related_thread_id`, `related_user_id`
- `moderator.AuditLog` — `target_type` + `target_id` (generic, by design — it logs
  changes across many different model types)
