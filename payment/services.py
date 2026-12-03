from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from properties.models import Booking

from .models import DarajaPayment


PAYMENT_CONFIRMATION_TIMEOUT = timedelta(minutes=2)


def expire_stale_payment_attempts():
    """Close pending requests that never received a Daraja callback."""
    now = timezone.now()
    cutoff = now - PAYMENT_CONFIRMATION_TIMEOUT
    stale_ids = list(DarajaPayment.objects.filter(
        status__in=[DarajaPayment.Status.REQUESTED, DarajaPayment.Status.PENDING],
        created_at__lte=cutoff,
    ).values_list('pk', flat=True))

    for payment_id in stale_ids:
        with transaction.atomic():
            payment = DarajaPayment.objects.select_for_update().select_related('booking').get(pk=payment_id)
            if payment.status not in [DarajaPayment.Status.REQUESTED, DarajaPayment.Status.PENDING]:
                continue
            if payment.created_at > cutoff:
                continue

            payment.status = DarajaPayment.Status.EXPIRED
            payment.result_description = 'No payment confirmation was received within 2 minutes. This request expired.'
            payment.completed_at = now
            payment.save(update_fields=['status', 'result_description', 'completed_at'])

            if (
                payment.billing_period == 'initial'
                and payment.booking.status == Booking.Status.PENDING_PAYMENT
            ):
                Booking.objects.filter(
                    pk=payment.booking_id,
                    status=Booking.Status.PENDING_PAYMENT,
                ).update(status=Booking.Status.EXPIRED, hold_expires_at=None)


def mark_payment_request(payment_id, response):
    DarajaPayment.objects.filter(pk=payment_id).update(
        status=DarajaPayment.Status.PENDING,
        merchant_request_id=response.get('MerchantRequestID', ''),
        checkout_request_id=response.get('CheckoutRequestID'),
        result_description=response.get('ResponseDescription', ''),
        gateway_response=response,
    )


def mark_payment_failed(payment_id, description):
    with transaction.atomic():
        payment = DarajaPayment.objects.select_for_update().select_related('booking').get(pk=payment_id)
        if payment.status in [DarajaPayment.Status.SUCCEEDED, DarajaPayment.Status.MANUAL_REVIEW]:
            return
        payment.status = DarajaPayment.Status.FAILED
        payment.result_description = description[:2000]
        payment.completed_at = timezone.now()
        payment.save(update_fields=['status', 'result_description', 'completed_at'])
        if payment.billing_period == 'initial' and payment.booking.status == Booking.Status.PENDING_PAYMENT:
            Booking.objects.filter(pk=payment.booking_id).update(
                status=Booking.Status.EXPIRED,
                hold_expires_at=None,
            )


def mark_payment_unknown(payment_id, description):
    with transaction.atomic():
        payment = DarajaPayment.objects.select_for_update().select_related('booking').get(pk=payment_id)
        if payment.status in [DarajaPayment.Status.SUCCEEDED, DarajaPayment.Status.FAILED]:
            return
        payment.status = DarajaPayment.Status.UNKNOWN
        payment.result_description = description[:2000]
        payment.save(update_fields=['status', 'result_description'])
        if payment.billing_period == 'initial' and payment.booking.status == Booking.Status.PENDING_PAYMENT:
            # Do not release a unit if Daraja may have accepted the charge.
            Booking.objects.filter(pk=payment.booking_id).update(hold_expires_at=None)


def _mark_manual_review(payment, payload, result_code, description, receipt=None):
    payment.status = DarajaPayment.Status.MANUAL_REVIEW
    payment.gateway_response = payload
    payment.result_code = result_code
    payment.result_description = description[:2000]
    payment.completed_at = timezone.now()
    if receipt:
        payment.mpesa_receipt = str(receipt)[:30]
    payment.save(update_fields=[
        'status', 'gateway_response', 'result_code', 'result_description', 'completed_at',
        *(['mpesa_receipt'] if receipt else []),
    ])
    if payment.billing_period == 'initial' and payment.booking.status == Booking.Status.PENDING_PAYMENT:
        Booking.objects.filter(pk=payment.booking_id).update(hold_expires_at=None)


def process_stk_callback(payload):
    body = payload.get('Body')
    if not isinstance(body, dict):
        return False
    callback = body.get('stkCallback')
    if not isinstance(callback, dict):
        return False
    checkout_id = callback.get('CheckoutRequestID')
    if not checkout_id:
        return False

    with transaction.atomic():
        try:
            payment = DarajaPayment.objects.select_for_update().select_related('booking').get(
                checkout_request_id=checkout_id,
            )
        except DarajaPayment.DoesNotExist:
            return False
        if payment.status == DarajaPayment.Status.SUCCEEDED:
            return True

        callback_metadata = callback.get('CallbackMetadata') or {}
        if not isinstance(callback_metadata, dict):
            callback_metadata = {}
        callback_data = callback_metadata.get('Item', [])
        if not isinstance(callback_data, list):
            callback_data = []
        metadata = {
            item.get('Name'): item.get('Value')
            for item in callback_data
            if isinstance(item, dict) and item.get('Name')
        }
        result_code = callback.get('ResultCode')
        result_description = str(callback.get('ResultDesc', ''))

        if str(result_code) != '0':
            if payment.status == DarajaPayment.Status.FAILED:
                return True
            payment.gateway_response = payload
            payment.result_code = result_code
            payment.result_description = result_description[:2000]
            payment.completed_at = timezone.now()
            payment.status = DarajaPayment.Status.FAILED
            payment.save(update_fields=[
                'gateway_response', 'result_code', 'result_description', 'completed_at', 'status',
            ])
            if payment.billing_period == 'initial' and payment.booking.status == Booking.Status.PENDING_PAYMENT:
                Booking.objects.filter(pk=payment.booking_id).update(
                    status=Booking.Status.EXPIRED,
                    hold_expires_at=None,
                )
            return True

        try:
            callback_amount = int(metadata.get('Amount'))
        except (TypeError, ValueError):
            callback_amount = None
        callback_phone = str(metadata.get('PhoneNumber', ''))
        if callback_phone.startswith('0'):
            callback_phone = f'254{callback_phone[1:]}'
        receipt = metadata.get('MpesaReceiptNumber')
        if (
            callback_amount != payment.amount_kes
            or callback_phone != payment.phone_number
            or not receipt
        ):
            _mark_manual_review(payment, payload, result_code, 'Successful callback details did not match the payment request.', receipt)
            return True
        receipt = str(receipt)[:30]
        if DarajaPayment.objects.filter(mpesa_receipt=receipt).exclude(pk=payment.pk).exists():
            _mark_manual_review(payment, payload, result_code, 'This M-Pesa receipt is already linked to another payment.')
            return True

        booking = payment.booking
        if payment.billing_period == 'initial':
            if booking.status != Booking.Status.PENDING_PAYMENT or (
                booking.hold_expires_at and booking.hold_expires_at <= timezone.now()
            ):
                _mark_manual_review(payment, payload, result_code, 'Payment succeeded after its unit hold expired.')
                return True
            started_at = timezone.now()
            start_day = timezone.localdate(started_at)
            booking.status = Booking.Status.ACTIVE
            booking.started_at = started_at
            booking.rent_due_day = start_day.day
            from properties.services import month_after
            booking.next_due_date = month_after(start_day, booking.rent_due_day)
            booking.hold_expires_at = None
            booking.save(update_fields=[
                'status', 'started_at', 'rent_due_day', 'next_due_date', 'hold_expires_at',
            ])
        else:
            if booking.status != Booking.Status.ACTIVE or not booking.next_due_date:
                _mark_manual_review(payment, payload, result_code, 'Payment succeeded for a tenancy that is no longer active.')
                return True
            paid_period = booking.next_due_date.strftime('%Y-%m')
            if paid_period != payment.billing_period:
                _mark_manual_review(payment, payload, result_code, 'Payment period no longer matches the next rent due.')
                return True
            other_success = DarajaPayment.objects.filter(
                booking=booking,
                billing_period=payment.billing_period,
                status=DarajaPayment.Status.SUCCEEDED,
            ).exists()
            if other_success:
                _mark_manual_review(payment, payload, result_code, 'More than one payment succeeded for the same rent period.')
                return True
            from properties.services import month_after
            booking.next_due_date = month_after(booking.next_due_date, booking.rent_due_day)
            booking.save(update_fields=['next_due_date'])

        payment.status = DarajaPayment.Status.SUCCEEDED
        payment.gateway_response = payload
        payment.result_code = result_code
        payment.result_description = result_description[:2000]
        payment.mpesa_receipt = receipt
        payment.completed_at = timezone.now()
        payment.save(update_fields=[
            'status', 'gateway_response', 'result_code', 'result_description',
            'mpesa_receipt', 'completed_at',
        ])
        return True
