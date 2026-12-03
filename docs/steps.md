The tunnel URL is generated when cloudflared starts, and Django needs that URL for its callback and host settings. So start the tunnel first, then start Django with the URL it prints.

### Terminal 1: prepare Django

cd ~/Desktop/python/hostel_booking
pipenv shell
python manage.py migrate

Export your sandbox Daraja settings in this terminal. Use your credentials locally; don’t paste them into chat:

export DARAJA_ENVIRONMENT='sandbox'
export DARAJA_CONSUMER_KEY='<your consumer key>'
export DARAJA_CONSUMER_SECRET='<your consumer secret>'
export DARAJA_SHORTCODE='174379'
export DARAJA_PASSKEY='<your full passkey>'
export DARAJA_TRANSACTION_TYPE='CustomerPayBillOnline'

Leave this terminal open. Get the tunnel URL next, before starting Django.

### Terminal 2: start Cloudflare Tunnel

Open a second terminal and run:

cd ~/Desktop/python/hostel_booking
cloudflared tunnel --url http://127.0.0.1:8000

Keep it running. Copy the HTTPS URL it prints, for example:

https://your-current-name.trycloudflare.com

### Back in Terminal 1: configure the tunnel URL and run Django

Replace the example hostname below with the exact URL printed in Terminal 2:

export DARAJA_CALLBACK_URL='https://your-current-name.trycloudflare.com/payments/daraja/callback/'
export DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1,your-current-name.trycloudflare.com"
export DJANGO_CSRF_TRUSTED_ORIGINS='https://your-current-name.trycloudflare.com'

python manage.py runserver 0.0.0.0:8000
Keep both terminals running. Visit https://your-current-name.trycloudflare.com/properties/ to browse properties. The app reads these environment variables when Django starts, so if the tunnel URL changes, update those three URL settings and restart Django.
