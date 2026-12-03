# Daraja setup

The app defaults to Daraja sandbox. Configure these environment variables in
the runtime environment; do not put real values in source control:

```text
DJANGO_DEBUG=true
DJANGO_SECRET_KEY=<local development value>
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DARAJA_ENVIRONMENT=sandbox
DARAJA_CONSUMER_KEY=<Daraja app consumer key>
DARAJA_CONSUMER_SECRET=<Daraja app consumer secret>
DARAJA_SHORTCODE=<Lipa na M-Pesa Online shortcode>
DARAJA_PASSKEY=<Lipa na M-Pesa Online passkey>
DARAJA_CALLBACK_URL=https://<public-host>/payments/daraja/callback/
DARAJA_TRANSACTION_TYPE=CustomerPayBillOnline
```

For production, set `DARAJA_ENVIRONMENT=production`, `DJANGO_DEBUG=false`,
provide a strong `DJANGO_SECRET_KEY`, and set `DJANGO_ALLOWED_HOSTS` to the
deployed host. The callback URL must be publicly reachable over HTTPS. Keep
using sandbox credentials until the Daraja app and shortcode are approved for
live transactions.
