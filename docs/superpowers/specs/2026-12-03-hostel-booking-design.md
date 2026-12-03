# Hostel Booking and Rent Design

## Intent

Let normal users find an available property and unit, pay the first month of
rent through Safaricom Daraja STK Push, and continue paying monthly. Give staff
tools to manage properties, units, and tenancy endings.

## Agreed user experience

1. The user logs in at any time and sees a welcoming dashboard with a clear
   link to browse available properties.
2. The property list shows properties with at least one available unit,
   including property images and available-unit counts.
3. Selecting a property shows its units and current statuses, together with
   each unit's monthly rent.
4. The user chooses an available unit, enters a Safaricom phone number, and
   starts an STK Push for the first full month of rent. The user approves the
   payment on their phone with their M-Pesa PIN.
5. The system keeps the unit temporarily held while the initial payment is
   pending. A verified successful Daraja callback activates the tenancy. A
   failed or expired initial payment releases the hold.
6. For each later monthly rent payment, the resident starts another STK Push
   from their account and approves it on their phone.
7. Staff are the only users who can end a tenancy. Once staff end it, its unit
   becomes available again.

The application never collects or stores an M-Pesa PIN. A browser return page
or client-provided status does not count as proof of payment; Daraja's verified
server callback is authoritative.

## Booking and availability rules

- There is no date-range availability search and no checkout date. A unit is
  available when it has no unexpired initial-payment hold and no active
  tenancy.
- Unit status is derived from its booking records rather than a separate
  `booked` boolean: available, payment pending, or occupied.
- Only one active or unexpired pending booking may claim a unit at a time.
- A pending initial payment holds a unit for a short fixed window (proposed:
  10 minutes). Expired holds do not block new bookings, even if no cleanup job
  has run yet.

- An active tenancy remains attached to the unit when rent is late or a later
  payment fails. Staff decide when the tenancy ends; late payment alone never
  makes the unit available.
- A tenancy records its start date for rent tracking, but the user does not
  select a stay date range when booking.

## Rent and payments

- Staff set a monthly rent amount on each unit, in KES.
- The first successful payment is one full month of rent and starts the
  tenancy. There is no deposit or prorating in this version.
- The agreed monthly rent is copied onto the tenancy when it starts. Editing a
  unit's advertised price affects future tenancies, not an existing resident's
  agreed rent.
- Later rent is due monthly, anchored to the successful first-payment date;
  for months without that numbered day, use the final calendar day. This is a
  builder proposal for predictable billing and can be changed before build.
- Keep every monthly charge/payment as a separate record with its billing
  period, amount, phone, Daraja references, receipt, and payment state. Store
  no PIN. Callback handling must be idempotent so duplicate callbacks cannot
  confirm or record a charge twice.
- A resident can see the current tenancy, agreed rent, next due date, payment
  state/history, and start a payment for the current due month.
- Failed or unconfirmed monthly payments show as due/overdue and can be retried
  without ending the tenancy.

## Staff experience

- Use Django's existing `is_staff` permission for staff-only screens.
- Staff retain the in-app property and unit create, edit, and delete dashboard.
- Add a tenancy view where staff can see active/pending tenancies and their
  payment state/history, then end an active tenancy with confirmation.
- Ending a tenancy records its end time and the staff user who ended it.
- The built-in Django `/admin/` remains available for technical administration.

## Approaches considered

1. Use Django views/forms/templates and the existing database models, extending
   them with booking, payment, rent, and tenancy fields. Connect Daraja behind
   a server-side payment service. This matches the existing project.
2. Add a separate frontend/backend or a subscription/payment platform. This
   adds a new stack and external dependency before the simple operational flow
   is established.

Use approach 1. It preserves the current Django architecture and keeps payment
confirmation and unit allocation in the same application.

## Scope boundaries

- No date-based search, check-out date, deposits, rent proration, automatic
  standing orders, or automatic tenancy termination for non-payment.
- No online user tenancy cancellation; the resident contacts staff, and staff
  end the tenancy in the system.
- Payment confirmation must be verified server-side. Daraja credentials and
  callback validation belong in environment configuration, never source code.
- Existing staff-only property/unit CRUD remains part of the system.

## Existing project constraints

- The project is Django templates with vanilla browser code and SQLite in the
  current development configuration.
- `Property`, `Unit`, and `Booking` models already exist, but booking and
  payment flows are incomplete. The `payment` app is currently empty.
- `Booking` currently has date-range fields and `Unit` has a `booked` flag;
  this design replaces those semantics with an ongoing tenancy and booking
  derived availability.
- The Daraja integration must accept asynchronous callbacks over a reachable
  HTTPS endpoint in deployment. Payment must not be marked successful only
  because a client is redirected back to the site.
