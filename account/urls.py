from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
  path('login/', views.user_login, name='login'),
  path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),
  path('signup/', views.register, name='signup'),
  path('', views.dashboard, name='dashboard'),
  path('profile/', views.edit, name='edit'),
]