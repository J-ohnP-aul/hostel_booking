from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db.models import Q
from django.utils import timezone

# Create your models here.

class Property(models.Model):
  name = models.CharField(max_length=100)
  image = models.ImageField(upload_to='images/')
  description = models.TextField(blank=True)
  
  class Meta:
    ordering = ['name']
    verbose_name = 'Property'
    verbose_name_plural = 'Properties'

  def __str__(self):
      return self.name
    
class Unit(models.Model):
  appartment = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='units')
  unit_code = models.CharField(max_length=50, unique=True)
  description = models.TextField(blank=True)
  monthly_rent = models.PositiveIntegerField(
    default=0,
    validators=[MinValueValidator(1)],
    help_text='Monthly rent in whole Kenyan shillings.',
  )
  
  class Meta:
    ordering = ['unit_code']
    verbose_name = 'Unit'
    verbose_name_plural = 'Units'

  def __str__(self):
    return self.unit_code

class Booking(models.Model):
  class Status(models.TextChoices):
    PENDING_PAYMENT = 'pending_payment', 'Pending payment'
    ACTIVE = 'active', 'Active tenancy'
    ENDED = 'ended', 'Ended tenancy'
    EXPIRED = 'expired', 'Expired payment hold'

  unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name='bookings')
  user = models.ForeignKey('account.Profile', on_delete=models.PROTECT, related_name='bookings')
  monthly_rent = models.PositiveIntegerField(
    default=0,
    validators=[MinValueValidator(1)],
  )
  phone_number = models.CharField(max_length=12, blank=True, default='')
  status = models.CharField(
    max_length=20,
    choices=Status.choices,
    default=Status.PENDING_PAYMENT,
  )
  created_at = models.DateTimeField(default=timezone.now, editable=False)
  hold_expires_at = models.DateTimeField(blank=True, null=True)
  started_at = models.DateTimeField(blank=True, null=True)
  next_due_date = models.DateField(blank=True, null=True)
  rent_due_day = models.PositiveSmallIntegerField(default=1)
  ended_at = models.DateTimeField(blank=True, null=True)
  ended_by = models.ForeignKey(
    settings.AUTH_USER_MODEL,
    on_delete=models.SET_NULL,
    blank=True,
    null=True,
    related_name='ended_hostel_tenancies',
  )

  class Meta:
    ordering = ['-created_at']
    constraints = [
      models.UniqueConstraint(
        fields=['unit'],
        condition=Q(status__in=['pending_payment', 'active']),
        name='one_open_tenancy_per_unit',
      ),
    ]
  
  def __str__(self):
    return f'{self.unit.unit_code} for {self.user.user.username} ({self.get_status_display()})'
