from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models.deletion import ProtectedError
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from payment.daraja import DarajaRejected, DarajaUncertain, initiate_stk_push
from payment.forms import PhoneNumberForm
from payment.models import DarajaPayment
from payment.services import mark_payment_failed, mark_payment_request, mark_payment_unknown

from account.models import Profile
from .forms import PropertyForm, UnitForm
from .models import Booking, Property, Unit
from .services import (
    RentNotDue,
    UnitUnavailable,
    create_initial_booking,
    create_monthly_payment,
    end_tenancy,
    expire_pending_holds,
)


def staff_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapped


def _unit_status(unit, now=None):
    now = now or timezone.now()
    bookings = list(unit.bookings.all())
    if any(booking.status == Booking.Status.ACTIVE for booking in bookings):
        return 'Occupied', 'badge-neutral', False
    if any(
        booking.status == Booking.Status.PENDING_PAYMENT
        and (not booking.hold_expires_at or booking.hold_expires_at > now)
        for booking in bookings
    ):
        return 'Payment pending', 'badge-warning', False
    if unit.monthly_rent < 1:
        return 'Rent not set', 'badge-ghost', False
    return 'Available', 'badge-success', True


def _set_property_unit_statuses(properties, now=None):
    now = now or timezone.now()
    for property_obj in properties:
        available_units = []
        for unit in property_obj.units.all():
            label, badge_class, can_book = _unit_status(unit, now)
            unit.status_label = label
            unit.status_badge_class = badge_class
            unit.can_book = can_book
            if can_book:
                available_units.append(unit)
        property_obj.available_units = available_units
        property_obj.available_unit_count = len(available_units)
    return properties


def _property_queryset():
    return Property.objects.prefetch_related(
        Prefetch('units', queryset=Unit.objects.prefetch_related('bookings')),
    )


@staff_required
def management_dashboard(request):
    expire_pending_holds()
    properties = _set_property_unit_statuses(_property_queryset().all())
    units = Unit.objects.select_related('appartment').prefetch_related('bookings')
    for unit in units:
        label, badge_class, can_book = _unit_status(unit)
        unit.status_label = label
        unit.status_badge_class = badge_class
        unit.can_book = can_book
    context = {
        'properties': properties,
        'property_count': Property.objects.count(),
        'unit_count': Unit.objects.count(),
        'available_unit_count': sum(p.available_unit_count for p in properties),
        'active_tenancy_count': Booking.objects.filter(status=Booking.Status.ACTIVE).count(),
        'pending_booking_count': Booking.objects.filter(
            status=Booking.Status.PENDING_PAYMENT,
            hold_expires_at__gt=timezone.now(),
        ).count(),
        'units': units,
    }
    return render(request, 'properties/management_dashboard.html', context)


@login_required
def property_catalog(request):
    expire_pending_holds()
    properties = _set_property_unit_statuses(_property_queryset().all())
    properties = [property_obj for property_obj in properties if property_obj.available_units]
    return render(request, 'properties/property_catalog.html', {'properties': properties})


@login_required
def property_detail(request, pk):
    expire_pending_holds()
    property_obj = get_object_or_404(_property_queryset(), pk=pk)
    _set_property_unit_statuses([property_obj])
    return render(request, 'properties/property_detail.html', {
        'property': property_obj,
        'units': property_obj.units.all(),
        'phone_form': PhoneNumberForm(),
    })


@login_required
@require_POST
def booking_create(request, unit_id):
    form = PhoneNumberForm(request.POST)
    unit = get_object_or_404(Unit.objects.select_related('appartment'), pk=unit_id)
    if not form.is_valid():
        for error in form.errors.get('phone_number', []):
            messages.error(request, error)
        return redirect('property_detail', pk=unit.appartment_id)

    profile, _ = Profile.objects.get_or_create(user=request.user)
    try:
        booking, payment = create_initial_booking(
            unit_id=unit.pk,
            profile=profile,
            phone_number=form.cleaned_data['phone_number'],
        )
    except UnitUnavailable as error:
        messages.error(request, str(error))
        return redirect('property_detail', pk=unit.appartment_id)

    try:
        response = initiate_stk_push(payment)
    except DarajaRejected as error:
        mark_payment_failed(payment.pk, str(error))
        messages.error(request, str(error))
    except DarajaUncertain as error:
        mark_payment_unknown(payment.pk, str(error))
        messages.warning(
            request,
            'The payment request status is not yet known. The unit is held while staff check the transaction.',
        )
    else:
        mark_payment_request(payment.pk, response)
        messages.success(request, 'Payment prompt sent. Enter your M-Pesa PIN on your phone to pay the first month.')
    return redirect('payment_attempt_status', payment_id=payment.pk)


@login_required
def my_tenancy(request):
    expire_pending_holds()
    profile, _ = Profile.objects.get_or_create(user=request.user)
    bookings = profile.bookings.filter(
        status__in=[Booking.Status.ACTIVE, Booking.Status.PENDING_PAYMENT],
    ).select_related('unit', 'unit__appartment').prefetch_related('payments')
    today = timezone.localdate()
    for booking in bookings:
        payments = list(booking.payments.all())
        booking.latest_payment = payments[0] if payments else None
        current_period = booking.next_due_date.strftime('%Y-%m') if booking.next_due_date else None
        booking.payment_pending = any(
            payment.billing_period == current_period
            and payment.status in [
                DarajaPayment.Status.REQUESTED,
                DarajaPayment.Status.PENDING,
                DarajaPayment.Status.UNKNOWN,
                DarajaPayment.Status.MANUAL_REVIEW,
            ]
            for payment in payments
        )
        booking.rent_is_due = (
            booking.status == Booking.Status.ACTIVE
            and booking.next_due_date is not None
            and booking.next_due_date <= today
            and not booking.payment_pending
        )
        booking.rent_is_overdue = (
            booking.status == Booking.Status.ACTIVE
            and booking.next_due_date is not None
            and booking.next_due_date < today
        )
    return render(request, 'properties/my_tenancy.html', {
        'bookings': bookings,
        'today': today,
    })


@login_required
@require_POST
def monthly_rent_payment(request, booking_id):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    booking = get_object_or_404(Booking, pk=booking_id, user=profile)
    form = PhoneNumberForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors.get('phone_number', ['Enter a valid phone number.'])[0])
        return redirect('my_tenancy')

    try:
        booking, payment = create_monthly_payment(
            booking_id=booking.pk,
            phone_number=form.cleaned_data['phone_number'],
        )
    except (UnitUnavailable, RentNotDue) as error:
        messages.error(request, str(error))
        return redirect('my_tenancy')

    try:
        response = initiate_stk_push(payment)
    except DarajaRejected as error:
        mark_payment_failed(payment.pk, str(error))
        messages.error(request, str(error))
    except DarajaUncertain as error:
        mark_payment_unknown(payment.pk, str(error))
        messages.warning(request, 'The payment request is awaiting confirmation. Please do not start another payment yet.')
    else:
        mark_payment_request(payment.pk, response)
        messages.success(request, 'Rent prompt sent. Enter your M-Pesa PIN on your phone to pay.')
    return redirect('payment_attempt_status', payment_id=payment.pk)


@login_required
def payment_attempt_status(request, payment_id):
    expire_pending_holds()
    profile, _ = Profile.objects.get_or_create(user=request.user)
    payment = get_object_or_404(
        DarajaPayment.objects.select_related('booking', 'booking__unit', 'booking__unit__appartment'),
        pk=payment_id,
        booking__user=profile,
    )
    return render(request, 'properties/payment_status.html', {'payment': payment})


@staff_required
def tenancy_dashboard(request):
    expire_pending_holds()
    bookings = Booking.objects.select_related(
        'unit', 'unit__appartment', 'user__user', 'ended_by',
    ).prefetch_related('payments')
    return render(request, 'properties/tenancy_dashboard.html', {'bookings': bookings})


@staff_required
@require_POST
def tenancy_end(request, booking_id):
    booking = get_object_or_404(Booking, pk=booking_id)
    try:
        end_tenancy(booking_id=booking.pk, staff_user=request.user)
    except UnitUnavailable as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f'Tenancy for unit {booking.unit.unit_code} has ended.')
    return redirect('tenancy_dashboard')


@staff_required
def property_create(request):
    form = PropertyForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
    )
    if request.method == 'POST' and form.is_valid():
        property_obj = form.save()
        messages.success(request, f'{property_obj.name} was added.')
        return redirect('property_dashboard')
    return render(request, 'properties/object_form.html', {
        'form': form, 'title': 'Add property', 'back_url': 'property_dashboard',
    })


@staff_required
def property_edit(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)
    form = PropertyForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=property_obj,
    )
    if request.method == 'POST' and form.is_valid():
        property_obj = form.save()
        messages.success(request, f'{property_obj.name} was updated.')
        return redirect('property_dashboard')
    return render(request, 'properties/object_form.html', {
        'form': form, 'title': 'Edit property', 'back_url': 'property_dashboard',
    })


@staff_required
@require_POST
def property_delete(request, pk):
    property_obj = get_object_or_404(Property, pk=pk)
    name = property_obj.name
    try:
        property_obj.delete()
    except ProtectedError:
        messages.error(request, 'This property has tenancy or payment history and cannot be deleted.')
    else:
        messages.success(request, f'{name} and its units were deleted.')
    return redirect('property_dashboard')


@staff_required
def unit_create(request):
    form = UnitForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        unit = form.save()
        messages.success(request, f'Unit {unit.unit_code} was added.')
        return redirect('property_dashboard')
    return render(request, 'properties/object_form.html', {
        'form': form, 'title': 'Add unit', 'back_url': 'property_dashboard',
    })


@staff_required
def unit_edit(request, pk):
    unit = get_object_or_404(Unit, pk=pk)
    form = UnitForm(request.POST if request.method == 'POST' else None, instance=unit)
    if request.method == 'POST' and form.is_valid():
        if unit.bookings.filter(status__in=[Booking.Status.ACTIVE, Booking.Status.PENDING_PAYMENT]).exists():
            if form.cleaned_data['appartment'] != unit.appartment:
                form.add_error('appartment', 'End the current tenancy or payment hold before moving this unit.')
            if form.errors:
                return render(request, 'properties/object_form.html', {
                    'form': form, 'title': 'Edit unit', 'back_url': 'property_dashboard',
                })
        unit = form.save()
        messages.success(request, f'Unit {unit.unit_code} was updated.')
        return redirect('property_dashboard')
    return render(request, 'properties/object_form.html', {
        'form': form, 'title': 'Edit unit', 'back_url': 'property_dashboard',
    })


@staff_required
@require_POST
def unit_delete(request, pk):
    unit = get_object_or_404(Unit, pk=pk)
    unit_code = unit.unit_code
    try:
        unit.delete()
    except ProtectedError:
        messages.error(request, f'Unit {unit_code} has tenancy or payment history and cannot be deleted.')
    else:
        messages.success(request, f'Unit {unit_code} was deleted.')
    return redirect('property_dashboard')
