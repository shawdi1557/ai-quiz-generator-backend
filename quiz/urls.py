from django.urls import path
from . import views

urlpatterns = [
    path("register/", views.register_user, name="register"),
    path("login/", views.login_user, name="login"),
    path("generate-quiz/", views.generate_quiz, name="generate_quiz"),
    path("submit-quiz/<int:quiz_id>/", views.submit_quiz, name="submit_quiz"),

    # FIXED DASHBOARD ROUTE
    path("dashboard/", views.dashboard_stats, name="dashboard_stats"),
]
