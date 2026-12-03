import json
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .services import process_stk_callback


logger = logging.getLogger(__name__)


@csrf_exempt
@require_POST
def daraja_callback(request):
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        logger.warning('Daraja sent an invalid callback body.')
        return JsonResponse({'ResultCode': 1, 'ResultDesc': 'Invalid callback body.'}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({'ResultCode': 1, 'ResultDesc': 'Invalid callback object.'}, status=400)

    if not process_stk_callback(payload):
        checkout_id = payload.get('Body', {}).get('stkCallback', {}).get('CheckoutRequestID')
        logger.warning('Received an unrecognized Daraja checkout callback: %s', checkout_id)
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})
