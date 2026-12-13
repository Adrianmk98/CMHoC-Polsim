from django.urls import path
from . import views

app_name = 'elections'

urlpatterns = [
    path('', views.election_list, name='election_list'),
    path('<int:election_id>/', views.election_detail, name='election_detail'),
    path('<int:election_id>/map/', views.election_map, name='election_map'),
    path('<int:election_id>/map/data/', views.election_map_data, name='election_map_data'),
    path('result/<int:result_id>/', views.riding_result_detail, name='riding_result_detail'),
    path('riding/<int:riding_id>/history/', views.riding_election_history, name='riding_history'),
    path('compare/', views.compare_elections, name='compare_elections'),
    path('party/<int:party_id>/history/', views.party_election_history, name='party_history'),

    # Riding candidacy
    path('<int:election_id>/riding/<int:riding_id>/declare/', views.declare_candidacy, name='declare_candidacy'),
    path('candidacy/<int:pk>/withdraw/', views.withdraw_candidacy, name='withdraw_candidacy'),
    path('<int:election_id>/riding/<int:riding_id>/candidacies/', views.manage_candidacies, name='manage_candidacies'),
    path('candidacy/<int:pk>/approve/', views.approve_candidacy, name='approve_candidacy'),
    path('candidacy/<int:pk>/reject/', views.reject_candidacy, name='reject_candidacy'),

    # Riding nomination contests
    path('<int:election_id>/riding/<int:riding_id>/party/<int:party_id>/call-contest/', views.call_nomination_contest, name='call_nomination_contest'),
    path('contest/<int:pk>/', views.nomination_contest_detail, name='nomination_contest_detail'),
    path('contest/<int:contest_id>/nominate/', views.nominate_for_riding, name='nominate_for_riding'),
    path('contest/<int:contest_id>/vote/<int:candidate_id>/', views.vote_in_nomination_contest, name='vote_nomination'),
    path('contest/<int:pk>/close/', views.close_nomination_contest, name='close_nomination_contest'),
]