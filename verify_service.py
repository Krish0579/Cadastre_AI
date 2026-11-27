"""Public deed-verification service.

A tiny FastAPI app sharing the same SQLite registry as the Streamlit app.
The QR printed on every Patta encodes ``<public-url>/verify?token=…`` and
resolves here — so buyers, banks and field officers can verify a deed from
any phone, without running the Streamlit workspace.

Run:  .venv/bin/python -m uvicorn verify_service:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import html
import os
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

from cadastre_core.services import store
from cadastre_core.services.docs import parse_token, verify_hash, verify_signature

os.environ.setdefault("CADASTREAI_DB", os.path.join("data", "cadastreai.db"))
store.init_db()

app = FastAPI(title="CadastreAI Public Verification", version="2.0.0")

_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>CadastreAI — Deed Verification</title>
<style>
  body {{ margin:0; font-family:-apple-system,'Segoe UI',Roboto,sans-serif;
    background:radial-gradient(900px 420px at 85% -8%, #e7f6ff 0%, transparent 60%),
               radial-gradient(700px 380px at -10% 12%, #e5ecff 0%, transparent 55%), #f2f6ff;
    color:#101a3c; min-height:100vh; display:flex; align-items:center; justify-content:center; }}
  .card {{ background:#fff; border:1px solid #e3eaf8; border-radius:22px; box-shadow:0 18px 44px rgba(30,58,138,.14);
    max-width:560px; width:92%; padding:30px 32px; }}
  .brand {{ display:flex; align-items:center; gap:12px; margin-bottom:18px; }}
  .logo {{ width:42px; height:42px; border-radius:12px; display:flex; align-items:center; justify-content:center;
    background:linear-gradient(135deg,#4338ca,#6d28d9,#0891b2); color:#fff; font-size:1.25rem; font-weight:800; }}
  .brand b {{ font-size:1.05rem; }} .brand span {{ display:block; font-size:.66rem; letter-spacing:.14em; color:#7c8db0; font-weight:700; }}
  .verdict {{ border-radius:14px; padding:14px 18px; font-weight:800; font-size:1.02rem; margin-bottom:16px; }}
  .ok    {{ background:rgba(22,163,74,.10); color:#15803d; border:1px solid rgba(22,163,74,.35); }}
  .bad   {{ background:rgba(220,38,38,.10); color:#b91c1c; border:1px solid rgba(220,38,38,.35); }}
  .warn  {{ background:rgba(217,119,6,.12); color:#b45309; border:1px solid rgba(217,119,6,.35); }}
  table {{ width:100%; border-collapse:collapse; font-size:.86rem; }}
  td {{ padding:7px 9px; border-bottom:1px solid #edf1fa; }}
  td:first-child {{ color:#5c6b8f; font-weight:700; width:44%; }}
  .mono {{ font-family:ui-monospace,Menlo,monospace; font-size:.68rem; word-break:break-all; color:#334; }}
  .foot {{ margin-top:16px; font-size:.72rem; color:#8ea0c4; line-height:1.5; }}
</style></head><body><div class="card">
  <div class="brand"><div class="logo">⌖</div><div><b>CadastreAI Enterprise</b><span>PUBLIC DEED REGISTRY · VERIFICATION</span></div></div>
  {verdict}
  {details}
  <div class="foot">Administrative verification against the CadastreAI deed registry. Statutory issuance remains
  subject to the competent land authority. Digest: SHA-256 · Signature: RSA-PSS · Chain: tamper-evident.</div>
</div></body></html>"""


def _verdict(ok: bool, title: str, sub: str) -> str:
    cls = "ok" if ok else "bad"
    return f'<div class="verdict {cls}">{title}<div style="font-weight:600;font-size:.8rem;margin-top:2px">{sub}</div></div>'


def _details(rows: list) -> str:
    if not rows:
        return ""
    body = "".join(
        f'<tr><td>{html.escape(str(k))}</td><td class="{"mono" if "digest" in str(k).lower() or "signature" in str(k).lower() else ""}">{html.escape(str(v))}</td></tr>'
        for k, v in rows
    )
    return f"<table>{body}</table>"


def _lookup(token: str) -> tuple:
    parsed = parse_token(token)
    if parsed is None:
        return False, "❌ Malformed token", "Expected CADASTREAI|parcel|digest|YYYY-MM-DD.", []
    record = store.find_deed_by_prefix(parsed["digest_prefix"])
    if record is None:
        return False, "⚠️ Not found in registry", f"No deed with digest prefix {parsed['digest_prefix']}.", []
    payload = record["payload"]
    digest = record["digest"]
    recomputed = verify_hash(payload)
    sig_ok = verify_signature(digest, record.get("signature"))
    if recomputed != digest:
        return False, "🚨 TAMPERED", "Payload hash does not match the registered digest.", []
    if sig_ok is False:
        return False, "🚨 INVALID SIGNATURE", "The digital signature does not verify.", []
    if payload.get("parcel_id") != parsed["parcel_id"]:
        return False, "🚨 MISMATCH", "Token parcel does not match the registered deed.", []
    chain = store.chain_valid()
    sub = "Signature and digest verified against the public registry."
    if not chain["intact"]:
        sub += f" Registry chain has {len(chain['broken'])} broken link(s)."
    rows = [
        ("Survey No", payload.get("survey_no")),
        ("Parcel ID", payload.get("parcel_id")),
        ("Owner / Holder", payload.get("owner")),
        ("Village", payload.get("village")),
        ("Land class", payload.get("land_use")),
        ("Measured area (ha)", payload.get("area_ha")),
        ("Issued (UTC)", payload.get("issued_utc")),
        ("Digest", digest),
        ("Signature", "valid ✓" if sig_ok else ("unsigned" if sig_ok is None else "INVALID ✗")),
        ("Chain", "intact ✓" if chain["intact"] else "BROKEN ✗"),
    ]
    return True, "✅ VALID — deed verified", sub, rows


def _page_for(token: str) -> HTMLResponse:
    ok, title, sub, rows = _lookup(token)
    verdict = _verdict(ok, title, sub)
    return HTMLResponse(_PAGE.format(verdict=verdict, details=_details(rows)))


@app.get("/health")
def health() -> JSONResponse:
    chain = store.chain_valid()
    return JSONResponse({"status": "ok", "deeds": chain["deeds"], "chain_intact": chain["intact"]})


@app.get("/verify")
def verify_query(token: str = Query(...)) -> HTMLResponse:
    return _page_for(token)


@app.get("/verify/{digest_prefix}")
def verify_path(digest_prefix: str) -> HTMLResponse:
    record = store.find_deed_by_prefix(digest_prefix)
    token = "CADASTREAI|||" if record is None else ""
    if record is not None:
        payload = record["payload"]
        token = f"CADASTREAI|{payload.get('parcel_id','')}|{record['digest'][:16].upper()}|{str(payload.get('issued_utc',''))[:10]}"
    return _page_for(token)


@app.get("/")
def landing() -> HTMLResponse:
    chain = store.chain_valid()
    verdict = _verdict(True, "CadastreAI Public Verification", f"Registry online · {chain['deeds']} deeds · chain {'intact' if chain['intact'] else 'BROKEN'}")
    details = _details([("Usage", "Scan a deed QR or open /verify?token=CADASTREAI|…"), ("Health", "/health")])
    return HTMLResponse(_PAGE.format(verdict=verdict, details=details))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("VERIFY_PORT", "8000")))
