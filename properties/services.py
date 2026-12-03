import calendar
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from payment.models import DarajaPayment

from .models import Booking, Unit


PAYMENT_HOLD = timedelta(minutes=10)


class UnitUnavailable(Exception):
    pass


class RentNotDue(Exception):
    pass


def month_after(day, anchor_day=None):
    anchor_day = anchor_day or day.day
    month_index = day.month
    year = day.year + (month_index // 12)
    month = (month_index % 12) + 1
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


def expire_pending_holds(unit_id=None):
    from payment.services import expire_stale_payment_attempts

    expire_stale_payment_attempts()
    now = timezone.now()
    expired = Booking.objects.filter(
        status=Booking.Status.PENDING_PAYMENT,
        hold_expires_at__lte=now,
    )
    if unit_id is not None:
        expired = expired.filter(unit_id=unit_id)
    expired.update(status=Booking.Status.EXPIRED)


def create_initial_booking(*, unit_id, profile, phone_number):
    now = timezone.now()
    try:
        with transaction.atomic():
            expire_pending_holds(unit_id)
            unit = Unit.objects.select_for_update().get(pk=unit_id)
            if unit.monthly_rent < 1:
                raise UnitUnavailable('This unit does not have a monthly rent set yet.')
            booking = Booking.objects.create(
                unit=unit,
                user=profile,
                monthly_rent=unit.monthly_rent,
                phone_number=phone_number,
                status=Booking.Status.PENDING_PAYMENT,
                hold_expires_at=now + PAYMENT_HOLD,
            )
            payment = DarajaPayment.objects.create(
                booking=booking,
                billing_period='initial',
                amount_kes=booking.monthly_rent,
                phone_number=phone_number,
            )
            return booking, payment
    except IntegrityError as error:
        raise UnitUnavailable('Another user is already booking this unit. Choose another available unit.') from error


def create_monthly_payment(*, booking_id, phone_number):
    today = timezone.localdate()
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking_id)
        if booking.status != Booking.Status.ACTIVE:
            raise UnitUnavailable('This tenancy is no longer active.')
        if not booking.next_due_date or booking.next_due_date > today:
            raise RentNotDue('Your next rent payment is not due yet.')
        billing_period = booking.next_due_date.strftime('%Y-%m')
        attempts = DarajaPayment.objects.filter(booking=booking, billing_period=billing_period)
        if attempts.filter(status__in=[
            DarajaPayment.Status.REQUESTED,
            DarajaPayment.Status.PENDING,
            DarajaPayment.Status.UNKNOWN,
            DarajaPayment.Status.MANUAL_REVIEW,
        ]).exists():
            raise UnitUnavailable('A payment for this month is already being processed.')
        if attempts.filter(status=DarajaPayment.Status.SUCCEEDED).exists():
            raise UnitUnavailable('Rent for this month has already been paid.')
        attempt_number = (
            attempts.order_by('-attempt_number').values_list('attempt_number', flat=True).first() or 0
        ) + 1
        payment = DarajaPayment.objects.create(
            booking=booking,
            billing_period=billing_period,
            attempt_number=attempt_number,
            amount_kes=booking.monthly_rent,
            phone_number=phone_number,
        )
        booking.phone_number = phone_number
        booking.save(update_fields=['phone_number'])
        return booking, payment


def end_tenancy(*, booking_id, staff_user):
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking_id)
        if booking.status != Booking.Status.ACTIVE:
            raise UnitUnavailable('Only an active tenancy can be ended.')
        booking.status = Booking.Status.ENDED
        booking.ended_at = timezone.now()
        booking.ended_by = staff_user
        booking.save(update_fields=['status', 'ended_at', 'ended_by'])
