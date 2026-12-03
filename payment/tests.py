from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta

from account.models import Profile
from payment.models import DarajaPayment
from payment.services import expire_stale_payment_attempts
from properties.models import Booking, Property, Unit


class ExpireStalePaymentTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username='tenant', password='test-pass')
        profile = Profile.objects.create(user=user)
        property_obj = Property.objects.create(name='Test House', image='images/test.png')
        unit = Unit.objects.create(appartment=property_obj, unit_code='A1', monthly_rent=100)
        self.booking = Booking.objects.create(
            unit=unit,
            user=profile,
            monthly_rent=100,
            phone_number='254700000000',
            status=Booking.Status.PENDING_PAYMENT,
            hold_expires_at=timezone.now() + timedelta(minutes=10),
        )
        self.payment = DarajaPayment.objects.create(
            booking=self.booking,
            billing_period='initial',
            amount_kes=100,
            phone_number='254700000000',
            status=DarajaPayment.Status.PENDING,
            checkout_request_id='ws_CO_test',
        )

    def test_stale_pending_attempt_expires_and_releases_initial_booking(self):
        old_time = timezone.now() - timedelta(minutes=3)
        DarajaPayment.objects.filter(pk=self.payment.pk).update(created_at=old_time)

        expire_stale_payment_attempts()

        self.payment.refresh_from_db()
        self.booking.refresh_from_db()
        self.assertEqual(self.payment.status, DarajaPayment.Status.EXPIRED)
        self.assertIsNotNone(self.payment.completed_at)
        self.assertEqual(self.booking.status, Booking.Status.EXPIRED)
        self.assertIsNone(self.booking.hold_expires_at)

    def test_recent_and_failed_attempts_are_not_changed(self):
        failed = DarajaPayment.objects.create(
            booking=self.booking,
            billing_period='2026-12',
            attempt_number=1,
            amount_kes=100,
            phone_number='254700000000',
            status=DarajaPayment.Status.FAILED,
            result_description='No response from user.',
        )

        expire_stale_payment_attempts()

        self.payment.refresh_from_db()
        failed.refresh_from_db()
        self.assertEqual(self.payment.status, DarajaPayment.Status.PENDING)
        self.assertEqual(failed.status, DarajaPayment.Status.FAILED)
