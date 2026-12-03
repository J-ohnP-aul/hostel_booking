
import base64
import json
import os
import urllib.request
import urllib.error

key = os.environ["DARAJA_CONSUMER_KEY"]
secret = os.environ["DARAJA_CONSUMER_SECRET"]
auth = base64.b64encode(f"{key}:{secret}".encode()).decode()
request = urllib.request.Request(
    "https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials",
    headers={"Authorization": f"Basic {auth}"},
)

try:
    with urllib.request.urlopen(request, timeout=20) as response:
        data = json.loads(response.read())
        print("OAuth HTTP status:", response.status)
        print("Access token received:", bool(data.get("access_token")))
except urllib.error.HTTPError as error:
    print("OAuth HTTP status:", error.code)
    print("Response:", error.read().decode(errors="replace"))
except Exception as error:
    print("OAuth request failed:", type(error).__name__, str(error))
