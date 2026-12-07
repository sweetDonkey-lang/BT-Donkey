# Connecting Wise

Wise gives individuals a personal API token. Because you live in the EU, reading balance statements also needs Strong Customer Authentication (SCA): Wise sends a one-time code, and the workflow proves it's you by signing that code with a private key whose public half you've registered with Wise.

1. **Create a read-only token.** Wise website → Settings → Developer tools → API tokens → Add new token, choose *Read only*. Put it in `WISE_API_TOKEN`.
2. **Find your profile id.**
   `curl -H "Authorization: Bearer $WISE_API_TOKEN" https://api.wise.com/v2/profiles` and copy the `id` of your personal profile into `WISE_PROFILE_ID`.
3. **Make a key pair** (stays on your machine):
   ```bash
   openssl genrsa -out wise_private.pem 2048
   openssl rsa -pubout -in wise_private.pem -out wise_public.pem
   ```
4. **Register the public key.** Settings → Developer tools → API tokens → Manage public keys → upload `wise_public.pem`.
5. **Store the private key** in `.env` on one line:
   ```bash
   echo "WISE_PRIVATE_KEY=\"$(awk 'NF {sub(/\r/, ""); printf "%s\\n",$0;}' wise_private.pem)\"" >> .env
   ```
6. Import `n8n/workflows/wise-sync.json`, run it once by hand, then activate it. It runs every morning at 06:00 Berlin time and re-reads the last 14 days, so re-runs never create duplicates.
