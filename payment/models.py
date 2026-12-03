from django.db import models
from django.core.validators import MinValueValidator


class DarajaPayment(models.Model):
  class Status(models.TextChoices):
    REQUESTED = 'requested', 'Requested'
    PENDING = 'pending', 'Pending'
    SUCCEEDED = 'succeeded', 'Succeeded'
    FAILED = 'failed', 'Failed'
    EXPIRED = 'expired', 'Expired'
    UNKNOWN = 'unknown', 'Awaiting reconciliation'
    MANUAL_REVIEW = 'manual_review', 'Manual review required'

  booking = models.ForeignKey(
    'properties.Booking',
    on_delete=models.PROTECT,
    related_name='payments',
  )
  # "initial" is the first rent payment; later periods use YYYY-MM.
  billing_period = models.CharField(max_length=7)
  attempt_number = models.PositiveSmallIntegerField(default=1)
  amount_kes = models.PositiveIntegerField(validators=[MinValueValidator(1)])
  phone_number = models.CharField(max_length=12)
  status = models.CharField(max_length=16, choices=Status.choices, default=Status.REQUESTED)
  merchant_request_id = models.CharField(max_length=100, blank=True)
  checkout_request_id = models.CharField(max_length=100, blank=True, null=True, unique=True)
  mpesa_receipt = models.CharField(max_length=30, blank=True, null=True, unique=True)
  result_code = models.IntegerField(blank=True, null=True)
  result_description = models.TextField(blank=True)
  gateway_response = models.JSONField(default=dict, blank=True)
  created_at = models.DateTimeField(auto_now_add=True)
  completed_at = models.DateTimeField(blank=True, null=True)

  class Meta:
    ordering = ['-created_at']
    constraints = [
      models.UniqueConstraint(
        fields=['booking', 'billing_period', 'attempt_number'],
        name='unique_booking_payment_attempt',
      ),
    ]

  def __str__(self):
    return f'KES {self.amount_kes} for booking {self.booking_id} ({self.billing_period})'
