# Getting N26 transactions in

N26 has no API for individual customers, so there are two routes.

## 1. CSV import (works today, no sign-up)

1. In the N26 app or web banking: **Me → Downloads → Bank statements → CSV**, pick a date range.
2. Import `n8n/workflows/n26-csv-import.json` in n8n and activate it.
3. Upload the file:
   `curl -F "file=@n26-export.csv" http://localhost:5678/webhook/n26-csv`

Re-uploading an overlapping range is safe: each row gets a stable id, so nothing is counted twice. English and German export headers are both understood.

## 2. Live sync through open banking (planned)

EU banks must expose account data to licensed providers under PSD2. GoCardless Bank Account Data (formerly Nordigen) used to be the free option but has stopped accepting new sign-ups. The plan is **Enable Banking**, which lets you link your own accounts for free and supports N26. It needs a one-time app registration and a bank consent that you renew every 180 days.
