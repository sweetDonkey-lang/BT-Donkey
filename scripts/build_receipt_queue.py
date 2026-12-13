"""Generate n8n/workflows/receipt-queue.json from receipt-ingest.json.

The queue workflow reads receipts that the phone app uploaded straight to Supabase
(status 'pending'), so the phone never needs to reach the machine running n8n.
It reuses the ingest workflow's lookup, AI and parsing nodes unchanged, so there is
one copy of the prompt, schema and provider logic.

    python scripts/build_receipt_queue.py
"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ingest = json.loads((ROOT / "n8n/workflows/receipt-ingest.json").read_text(encoding="utf-8"))
src = {n["name"]: n for n in ingest["nodes"]}

SB = "={{ $env.SUPABASE_URL }}"
AUTH = [
    {"name": "apikey", "value": "={{ $env.SUPABASE_SERVICE_ROLE_KEY }}"},
    {"name": "Authorization", "value": "=Bearer {{ $env.SUPABASE_SERVICE_ROLE_KEY }}"},
    {"name": "Prefer", "value": "return=representation"},
]
CLAIMED = "$('Got one?').first().json"


def node(name, type_, version, position, parameters, **extra):
    n = {"id": name.lower().replace(" ", "-").replace("?", ""), "name": name, "type": type_,
         "typeVersion": version, "position": position, "parameters": parameters}
    n.update(extra)
    return n


def reuse(name, position, **changes):
    n = copy.deepcopy(src[name])
    n["position"] = position
    n.pop("webhookId", None)
    for old, new in changes.items():
        n["parameters"]["jsCode"] = n["parameters"]["jsCode"].replace(old, new)
    return n


def http(name, position, method, url, **params):
    p = {"method": method, "url": url, "sendHeaders": True,
         "headerParameters": {"parameters": AUTH}, "options": params.pop("options", {})}
    p.update(params)
    return node(name, "n8n-nodes-base.httpRequest", 4.2, position, p)


nodes = [
    node("Every 2 minutes", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 300],
         {"rule": {"interval": [{"field": "minutes", "minutesInterval": 2}]}}),
    http("Claim next receipt", [220, 300], "POST", f"{SB}/rest/v1/rpc/claim_next_receipt",
         sendBody=True, specifyBody="json", jsonBody="{}"),
    node("Got one?", "n8n-nodes-base.code", 2, [440, 300],
         {"mode": "runOnceForAllItems",
          "jsCode": "// Nothing waiting: stop quietly.\nreturn $input.all().filter(i => i.json.id).slice(0, 1);\n"}),
    http("Clear old items", [660, 300], "DELETE",
         f"{SB}/rest/v1/receipt_items?receipt_id=eq.{{{{ {CLAIMED}.id }}}}"),
    http("Download photo", [880, 300], "GET", f"{SB}/storage/v1/object/{{{{ {CLAIMED}.image_path }}}}",
         options={"response": {"response": {"responseFormat": "file", "outputPropertyName": "receipt"}}}),
    reuse("Load categories", [1100, 300]),
    reuse("Load rules", [1320, 300]),
    reuse("Keep photo", [1430, 500]),
    reuse("Build AI request", [1540, 300],
          **{"$('Store image').first().json.Key": f"{CLAIMED}.image_path",
             # Free-tier Gemini is sometimes overloaded (503). From the second try on, use a different model.
             "const model = $env.RECEIPT_MODEL || {":
                 f"const fallback = provider === 'gemini' && {CLAIMED}.attempts > 1;\n"
                 "const model = fallback ? ($env.RECEIPT_FALLBACK_MODEL || 'gemini-3.8-flash') : $env.RECEIPT_MODEL || {"}),
    reuse("AI extract", [1760, 300]),
    reuse("Parse extraction", [1980, 300],
          # A busy or failed AI call goes back in the queue (read again in 2 minutes) until the 3rd try.
          **{"status: 'failed', model: req.model, error }":
             f"status: {CLAIMED}.attempts < 3 ? 'pending' : 'failed', model: req.model, error }}"}),
    http("Update receipt", [2200, 300], "PATCH", f"{SB}/rest/v1/receipts?id=eq.{{{{ {CLAIMED}.id }}}}",
         sendBody=True, specifyBody="json", jsonBody="={{ JSON.stringify($json.receipt) }}"),
    reuse("Attach receipt id", [2420, 300]),
    reuse("Save items", [2640, 300]),
]
# "Clear old items" returns nothing; keep the chain going. Lookups run once, not per row.
for n in nodes:
    if n["name"] == "Clear old items":
        n["alwaysOutputData"] = True
    if n["name"] in ("Claim next receipt", "Clear old items", "Download photo"):
        n["executeOnce"] = True
    if n["name"] == "AI extract":
        # Free-tier Gemini sometimes answers 503 "high demand"; try again before giving up.
        # Keep the worst case (2 tries x 3 min) under the 10-minute stuck-receipt window.
        n.update(retryOnFail=True, maxTries=2, waitBetweenTries=10000)
        n["parameters"]["options"]["timeout"] = 180000
        n["onError"] = "continueRegularOutput"  # hand the error to Parse extraction, which re-queues it
assert "Store image" not in json.dumps(nodes), "a reused node still points at the webhook flow"
assert "RECEIPT_FALLBACK_MODEL" in json.dumps(nodes), "model fallback was not applied"
assert "attempts < 3 ? 'pending'" in json.dumps(nodes), "re-queue on failure was not applied"


def link(a, b, index=0):
    connections.setdefault(a, {"main": [[]]})["main"][0].append({"node": b, "type": "main", "index": index})


connections = {}
chain = ["Every 2 minutes", "Claim next receipt", "Got one?", "Clear old items", "Download photo",
         "Load categories", "Load rules"]
for a, b in zip(chain, chain[1:]):
    link(a, b)
link("Load rules", "Keep photo", 0)        # waits for the lookups
link("Download photo", "Keep photo", 1)    # carries the photo through
chain = ["Keep photo", "Build AI request", "AI extract", "Parse extraction", "Update receipt",
         "Attach receipt id", "Save items"]
for a, b in zip(chain, chain[1:]):
    link(a, b)

wf = {"name": "Receipt queue: phone uploads to categorised line items", "nodes": nodes,
      "connections": connections, "settings": {"executionOrder": "v1"}, "active": False}
out = ROOT / "n8n/workflows/receipt-queue.json"
out.write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {out.relative_to(ROOT)}")
