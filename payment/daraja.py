import base64
import json
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings


class DarajaError(Exception):
    """Base error for Daraja requests."""


class DarajaRejected(DarajaError):
    """Daraja definitively rejected a request."""


class DarajaUncertain(DarajaError):
    """The request may have reached Daraja but its response was lost."""


def _settings():
    if settings.DARAJA_ENVIRONMENT not in {'sandbox', 'production'}:
        raise DarajaRejected('DARAJA_ENVIRONMENT must be sandbox or production.')
    required = {
        'DARAJA_CONSUMER_KEY': getattr(settings, 'DARAJA_CONSUMER_KEY', ''),
        'DARAJA_CONSUMER_SECRET': getattr(settings, 'DARAJA_CONSUMER_SECRET', ''),
        'DARAJA_SHORTCODE': getattr(settings, 'DARAJA_SHORTCODE', ''),
        'DARAJA_PASSKEY': getattr(settings, 'DARAJA_PASSKEY', ''),
        'DARAJA_CALLBACK_URL': getattr(settings, 'DARAJA_CALLBACK_URL', ''),
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise DarajaRejected('Daraja is not configured. Set the required payment environment variables.')
    if settings.DARAJA_ENVIRONMENT == 'production' and not settings.DARAJA_CALLBACK_URL.startswith('https://'):
        raise DarajaRejected('The production Daraja callback URL must use HTTPS.')
    return required


def _request_json(url, *, data=None, headers=None, timeout=20):
    request = urllib.request.Request(
        url,
        data=json.dumps(data).encode('utf-8') if data is not None else None,
        headers=headers or {},
        method='POST' if data is not None else 'GET',
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as error:
        body = error.read().decode('utf-8', errors='replace')
        try:
            details = json.loads(body)
        except ValueError:
            details = {}
        if not isinstance(details, dict):
            details = {}
        description = details.get('errorMessage') or details.get('error_description') or 'Daraja rejected the request.'
        if error.code >= 500:
            raise DarajaUncertain('Daraja returned a server error. The payment status must be checked before retrying.') from error
        raise DarajaRejected(description) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise DarajaUncertain('Daraja did not return a response. The payment status must be checked before retrying.') from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DarajaUncertain('Daraja returned an unreadable response. The payment status must be checked before retrying.') from error


def _access_token(required):
    credentials = f"{required['DARAJA_CONSUMER_KEY']}:{required['DARAJA_CONSUMER_SECRET']}".encode('utf-8')
    auth = base64.b64encode(credentials).decode('ascii')
    base_url = settings.DARAJA_BASE_URL.rstrip('/')
    url = f'{base_url}/oauth/v1/generate?grant_type=client_credentials'
    request = urllib.request.Request(url, headers={'Authorization': f'Basic {auth}'})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode('utf-8'))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise DarajaRejected('Could not authenticate with Daraja. Check the configured credentials.') from error
    if not isinstance(payload, dict):
        raise DarajaRejected('Daraja returned an invalid access-token response.')
    token = payload.get('access_token')
    if not token:
        raise DarajaRejected('Daraja did not return an access token.')
    return token


def initiate_stk_push(payment):
    required = _settings()
    shortcode = required['DARAJA_SHORTCODE']
    timestamp = datetime.now(ZoneInfo(settings.TIME_ZONE)).strftime('%Y%m%d%H%M%S')
    password_source = f"{shortcode}{required['DARAJA_PASSKEY']}{timestamp}".encode('utf-8')
    password = base64.b64encode(password_source).decode('ascii')
    period_reference = 'INITIAL' if payment.billing_period == 'initial' else payment.billing_period.replace('-', '')
    reference = f'{payment.booking_id:x}{period_reference}'[-12:]
    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': settings.DARAJA_TRANSACTION_TYPE,
        'Amount': str(payment.amount_kes),
        'PartyA': payment.phone_number,
        'PartyB': shortcode,
        'PhoneNumber': payment.phone_number,
        'CallBackURL': required['DARAJA_CALLBACK_URL'],
        'AccountReference': reference,
        'TransactionDesc': f'Rent {payment.billing_period}'[:20],
    }
    response = _request_json(
        f"{settings.DARAJA_BASE_URL.rstrip('/')}/mpesa/stkpush/v1/processrequest",
        data=payload,
        headers={
            'Authorization': f"Bearer {_access_token(required)}",
            'Content-Type': 'application/json',
        },
    )
    if not isinstance(response, dict):
        raise DarajaUncertain('Daraja returned an unreadable STK response. Check the payment status before retrying.')
    if str(response.get('ResponseCode')) != '0' or not response.get('CheckoutRequestID'):
        message = response.get('ResponseDescription') or response.get('errorMessage') or 'Daraja rejected the STK Push.'
        raise DarajaRejected(message)
    return response
