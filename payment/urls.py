from django.urls import path

from . import views

urlpatterns = [
    path('daraja/callback/', views.daraja_callback, name='daraja_callback'),
]
