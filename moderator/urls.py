from django.urls import path
from . import views

app_name = 'moderator'

urlpatterns = [
    # Main dashboard
    path('', views.moderator_dashboard, name='dashboard'),
    
    # Debug
    path('debug/', views.debug_permissions, name='debug'),
    
    # Election management
    path('elections/', views.election_dashboard, name='election_dashboard'),
    path('elections/create/', views.create_election, name='create_election'),
    path('elections/<int:election_id>/results/', views.add_results, name='add_results'),
    path('elections/<int:election_id>/bulk-add/', views.bulk_add_results, name='bulk_add_results'),
    path('elections/<int:election_id>/polling/modifiers/', views.run_compute_modifiers, name='run_compute_modifiers'),
    path('elections/<int:election_id>/polling/national/', views.run_national_poll, name='run_national_poll'),
    path('elections/<int:election_id>/polling/regional/', views.run_regional_poll, name='run_regional_poll'),
    path('elections/<int:election_id>/polling/apply/', views.run_apply_to_ridings, name='run_apply_to_ridings'),
    path('elections/<int:election_id>/polling/seats/', views.run_allocate_seats, name='run_allocate_seats'),
    path('elections/result/<int:result_id>/candidates/', views.add_candidates, name='add_candidates'),
    path('elections/<int:election_id>/complete/', views.complete_election, name='complete_election'),
    
    # Cabinet management
    path('cabinet/', views.cabinet_dashboard, name='cabinet_dashboard'),
    path('cabinet/create/', views.mod_create_cabinet, name='mod_create_cabinet'),
    path('cabinet/<int:cabinet_id>/edit/', views.mod_edit_cabinet, name='mod_edit_cabinet'),
    path('cabinet/<int:cabinet_id>/add-position/', views.mod_add_position, name='mod_add_position'),
    path('cabinet/position/<int:position_id>/edit/', views.mod_edit_position, name='mod_edit_position'),
    path('cabinet/position/<int:position_id>/remove/', views.mod_remove_position, name='mod_remove_position'),

    # Bill management
    path('bills/', views.bill_dashboard, name='bill_dashboard'),
    path('bills/vote/<int:vote_id>/force-close/', views.mod_force_close_vote, name='mod_force_close_vote'),
    path('bills/ballot/<int:ballot_id>/delete/', views.mod_delete_ballot, name='mod_delete_ballot'),

    # Party management
    path('parties/', views.party_dashboard, name='party_dashboard'),
    path('parties/<int:party_id>/add-member/', views.mod_add_member, name='mod_add_member'),
    path('parties/member/<int:membership_id>/remove/', views.mod_remove_member, name='mod_remove_member'),
    path('parties/<int:party_id>/assign-role/', views.mod_assign_role, name='mod_assign_role'),
    path('parties/role/<int:role_id>/remove/', views.mod_remove_role, name='mod_remove_role'),
    path('parties/join-requests/<int:request_id>/approve/', views.mod_approve_join_request, name='mod_approve_join_request'),
    path('parties/join-requests/<int:request_id>/reject/', views.mod_reject_join_request, name='mod_reject_join_request'),

    # NPC management
    path('npcs/', views.npc_dashboard, name='npc_dashboard'),
    path('npcs/<int:pk>/edit/', views.mod_edit_npc, name='mod_edit_npc'),

    # Score management (moderator-only polling calculator)
    path('scores/', views.scores_dashboard, name='scores_dashboard'),
    path('scores/session/create/', views.session_create, name='session_create'),
    path('scores/player/<int:user_id>/', views.player_scores, name='player_scores'),
    path('scores/player/<int:user_id>/lt/', views.update_lt, name='update_lt'),
    path('scores/player/<int:user_id>/add/', views.add_score_entry, name='add_score_entry'),
    path('scores/entry/<int:entry_id>/delete/', views.delete_score_entry, name='delete_score_entry'),
    path('scores/queue/', views.grading_queue, name='grading_queue'),
    path('scores/queue/suggest/', views.ai_suggest_score, name='ai_suggest_score'),
    path('scores/entry/<int:entry_id>/approve/', views.approve_score_entry, name='approve_score_entry'),

    # Position history management (Speaker, Whip, House Leader, Critic, committee roles, etc.)
    path('positions/', views.position_dashboard, name='position_dashboard'),
    path('positions/add/', views.mod_add_position_history, name='mod_add_position_history'),
    path('positions/<int:position_id>/edit/', views.mod_edit_position_history, name='mod_edit_position_history'),
    path('positions/<int:position_id>/end/', views.mod_end_position_history, name='mod_end_position_history'),

    # User management
    path('users/', views.user_dashboard, name='user_dashboard'),
    path('users/<int:profile_id>/edit/', views.mod_edit_user_profile, name='mod_edit_user_profile'),

    # Electoral map (riding boundaries)
    path('map/', views.map_dashboard, name='map_dashboard'),
    path('map/rescan-predecessors/', views.rescan_predecessors, name='rescan_predecessors'),
    path('map/<int:election_id>/riding/<int:riding_id>/draw/', views.draw_riding_boundary, name='draw_riding_boundary'),

    # Audit log
    path('audit/', views.audit_log, name='audit_log'),
]