from django.urls import path

from . import views

urlpatterns = [
    path('', views.property_catalog, name='property_catalog'),
    path('<int:pk>/', views.property_detail, name='property_detail'),
    path('book/<int:unit_id>/', views.booking_create, name='booking_create'),
    path('my-tenancy/', views.my_tenancy, name='my_tenancy'),
    path('my-tenancy/<int:booking_id>/pay/', views.monthly_rent_payment, name='monthly_rent_payment'),
    path('payment/<int:payment_id>/', views.payment_attempt_status, name='payment_attempt_status'),
    path('manage/', views.management_dashboard, name='property_dashboard'),
    path('manage/tenancies/', views.tenancy_dashboard, name='tenancy_dashboard'),
    path('manage/tenancies/<int:booking_id>/end/', views.tenancy_end, name='tenancy_end'),
    path('manage/properties/add/', views.property_create, name='property_create'),
    path('manage/properties/<int:pk>/edit/', views.property_edit, name='property_edit'),
    path('manage/properties/<int:pk>/delete/', views.property_delete, name='property_delete'),
    path('manage/units/add/', views.unit_create, name='unit_create'),
    path('manage/units/<int:pk>/edit/', views.unit_edit, name='unit_edit'),
    path('manage/units/<int:pk>/delete/', views.unit_delete, name='unit_delete'),
]
