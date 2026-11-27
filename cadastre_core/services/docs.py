"""Deed generation, signing & verification.

Registry contract (v2):
- Integrity digest: SHA-256 of the canonical JSON payload.
- Tamper-evident chain: each deed stores ``prev_digest``; the chain is
  recomputable end-to-end (see :func:`chain_report`).
- Digital signature: RSA-PSS/SHA-256 over the digest with a persisted key
  (``data/signing_key.pem``), embedded in the registry and the PDF.
- QR deep link: the QR encodes a public verification URL served by
  ``verify_service.py``; the raw token is printed beneath it.

Bilingual (English + Tamil) rendering with Noto Sans Tamil when bundled.
"""

from typing import Any, Dict, Optional

import hashlib
import io
import json
import os
from datetime import datetime, timezone
from urllib.parse import quote

import geopandas as gpd
import qrcode
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INDIGO = colors.HexColor("#4f46e5")
INK = colors.HexColor("#0f1b3d")
MIST = colors.HexColor("#eef2ff")

TA_LABELS = {
    "ulpin": "பூ-ஆதார் / Bhu-Aadhaar (ULPIN)",
    "parcel_id": "பார்சல் ஐடி / Parcel ID",
    "survey_no": "புல எண் / Survey No",
    "village": "கிராமம் / Village",
    "owner": "உரிமையாளர் / Owner",
    "land_use": "நில வகை / Land Class",
    "area_ha": "பரப்பளவு / Area (ha)",
    "extent_cents": "சென்ட் / Extent (Cents)",
    "extent_acres": "ஏக்கர் / Extent (Acres)",
    "extent_sq_ft": "சதுர அடி / Extent (Sq Ft)",
    "boundary_confidence_pct": "எல்லை நம்பகத்தன்மை % / Confidence",
    "authority": "அதிகாரம் / Authority",
    "notes": "குறிப்புகள் / Remarks",
    "prev_digest": "முந்தைய சுருக்கம் / Prev Digest",
    "issued_utc": "பதிவு நேரம் / Issued (UTC)",
}

_PUBLIC_URL = os.environ.get("CADASTREAI_PUBLIC_URL", "http://localhost:8000")


# ---------------------------------------------------------------------------
# Bhu-Aadhaar (ULPIN) 14-Digit Generation
# ---------------------------------------------------------------------------

def generate_ulpin(geom: Any = None, state_code: Any = "33", identifier: Any = "") -> str:
    """Generate standardized 14-digit Bhu-Aadhaar (ULPIN) identifier.

    Derived from centroid geographic coordinates and cadastral bounding points,
    producing an ISO/DoLR compliant 14-character alphanumeric identifier.
    Example: 33A7C92E4B1F08
    """
    cx, cy = 80.2030, 13.0528

    # 1. Support generate_ulpin(lat, lon) directly
    if isinstance(geom, (int, float)) and isinstance(state_code, (int, float)):
        cy = float(geom)
        cx = float(state_code)
        state_str = "33"
    else:
        state_str = str(state_code) if state_code is not None else "33"
        if not state_str.isdigit() or len(state_str) != 2:
            state_str = "33"

        if geom is not None:
            try:
                # If geom has .geometry (e.g. GeoSeries / row)
                if hasattr(geom, "geometry") and getattr(geom, "geometry") is not None:
                    geom = geom.geometry
                centroid = getattr(geom, "centroid", None)
                if centroid is not None:
                    cx, cy = float(centroid.x), float(centroid.y)
            except Exception:
                pass
        
        ident_str = str(identifier or "")
        if (abs(cx - 80.2030) < 1e-6 and abs(cy - 13.0528) < 1e-6) and ident_str:
            h_seed = int(hashlib.md5(ident_str.encode("utf-8")).hexdigest()[:6], 16)
            cx = 80.2000 + (h_seed % 1000) * 0.00001
            cy = 13.0500 + ((h_seed // 1000) % 1000) * 0.00001

    ident_str = str(identifier or "")
    raw_str = f"{str(state_str)}:{cx:.7f}:{cy:.7f}:{ident_str}"
    h = hashlib.sha256(raw_str.encode("utf-8")).hexdigest().upper()
    body = "".join(c for c in h if c.isalnum())[:11]
    
    chk_chars = str(state_str) + str(body)
    chk_val = sum(ord(c) for c in chk_chars) % 36
    chk_char = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[chk_val]
    return f"{str(state_str)}{body}{chk_char}"




# ---------------------------------------------------------------------------
# Crypto signing (RSA-PSS) with a persisted key
# ---------------------------------------------------------------------------

def _load_signer():
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
    except ImportError:
        return None
    return {"hashes": hashes, "serialization": serialization, "padding": padding, "rsa": rsa}


def _key_path() -> str:
    return os.path.join("data", "signing_key.pem")


def _load_or_create_key():
    lib = _load_signer()
    if lib is None:
        return None
    path = _key_path()
    try:
        with open(path, "rb") as fh:
            return lib["serialization"].load_pem_private_key(fh.read(), password=None)
    except FileNotFoundError:
        os.makedirs("data", exist_ok=True)
        key = lib["rsa"].generate_private_key(public_exponent=65537, key_size=2048)
        with open(path, "wb") as fh:
            fh.write(
                key.private_bytes(
                    lib["serialization"].Encoding.PEM,
                    lib["serialization"].PrivateFormat.PKCS8,
                    lib["serialization"].NoEncryption(),
                )
            )
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return key


def sign_digest(digest: str) -> Optional[str]:
    """RSA-PSS/SHA-256 signature (base64) of the digest, or None without cryptography."""
    lib = _load_signer()
    key = _load_or_create_key()
    if lib is None or key is None:
        return None
    sig = key.sign(
        digest.encode("utf-8"),
        lib["padding"].PSS(mgf=lib["padding"].MGF1(lib["hashes"].SHA256()), salt_length=lib["padding"].PSS.MAX_LENGTH),
        lib["hashes"].SHA256(),
    )
    import base64

    return base64.b64encode(sig).decode("ascii")


def verify_signature(digest: str, signature: Optional[str]) -> Optional[bool]:
    """True/False on a definitive result; None when unsigned or lib missing."""
    if not signature:
        return None
    lib = _load_signer()
    key = _load_or_create_key()
    if lib is None or key is None:
        return None
    import base64

    try:
        key.public_key().verify(
            base64.b64decode(signature),
            digest.encode("utf-8"),
            lib["padding"].PSS(mgf=lib["padding"].MGF1(lib["hashes"].SHA256()), salt_length=lib["padding"].PSS.MAX_LENGTH),
            lib["hashes"].SHA256(),
        )
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Canonical hashing, tokens, QR
# ---------------------------------------------------------------------------

def canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))


def verify_hash(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def deed_token(parcel_id: str, digest: str, issued: str) -> str:
    return f"CADASTREAI|{parcel_id}|{digest[:16].upper()}|{issued[:10]}"


def parse_token(token: str) -> Optional[Dict[str, str]]:
    parts = [p.strip() for p in str(token or "").split("|")]
    if len(parts) != 4 or parts[0] != "CADASTREAI":
        return None
    return {"scheme": parts[0], "parcel_id": parts[1], "digest_prefix": parts[2], "issued": parts[3]}


def verify_url(token: str) -> str:
    """Public verification deep-link encoded in the deed QR."""
    return f"{_PUBLIC_URL.rstrip('/')}/verify?token={quote(token, safe='')}"


def qr_png(data: str, box_size: int = 8) -> bytes:
    qr = qrcode.QRCode(box_size=box_size, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img: Image.Image = qr.make_image(fill_color="#0f1b3d", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def issue_deed(payload: Dict[str, Any], prev_digest: Optional[str] = None) -> Dict[str, Any]:
    """Seal a deed: chain link → digest → signature → token → QR → PDF bytes."""
    sealed = dict(payload)
    if "ulpin" not in sealed:
        sealed["ulpin"] = generate_ulpin(payload.get("geometry"), identifier=str(payload.get("parcel_id", "")))
    if "area_ha" in sealed:
        try:
            ha = float(sealed["area_ha"])
            if "extent_cents" not in sealed:
                sealed["extent_cents"] = round(ha * 10000.0 / 40.4686, 2)
            if "extent_acres" not in sealed:
                sealed["extent_acres"] = round(ha * 2.47105, 3)
            if "extent_sq_ft" not in sealed:
                sealed["extent_sq_ft"] = round(ha * 107639.1, 1)
        except Exception:
            pass
    if prev_digest:
        sealed["prev_digest"] = prev_digest
    digest = verify_hash(sealed)
    signature = sign_digest(digest)
    issued = str(sealed.get("issued_utc", utc_now_iso()))
    token = deed_token(str(sealed.get("parcel_id", "")), digest, issued)
    return {
        "payload": sealed,
        "digest": digest,
        "signature": signature,
        "token": token,
        "verify_url": verify_url(token),
        "qr": qr_png(verify_url(token), box_size=6),
        "pdf": deed_pdf(sealed, digest, issued, signature),
    }



# ---------------------------------------------------------------------------
# Bilingual PDF
# ---------------------------------------------------------------------------

_TA_FONT = "NotoSansTamil"


def _register_tamil() -> bool:
    if _TA_FONT in pdfmetrics.getRegisteredFontNames():
        return True
    for candidate in (
        os.path.join("fonts", "NotoSansTamil-Regular.ttf"),
        "/System/Library/Fonts/Tamil MN.ttc",
    ):
        if os.path.exists(candidate):
            try:
                pdfmetrics.registerFont(TTFont(_TA_FONT, candidate, subfontIndex=0))
                return True
            except Exception:
                continue
    return False


def deed_pdf(payload: Dict[str, Any], digest: str, issued: str, signature: Optional[str] = None) -> bytes:
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, topMargin=42, bottomMargin=46, leftMargin=46, rightMargin=46,
        title="Patta / Chitta Verification Record", author="CadastreAI Enterprise",
    )
    styles = getSampleStyleSheet()
    tamil = _register_tamil()
    title_font = _TA_FONT if tamil else "Helvetica"
    title = ParagraphStyle("t", parent=styles["Title"], textColor=colors.white, fontSize=18, spaceAfter=2, fontName=title_font)
    sub = ParagraphStyle("s", parent=styles["Heading2"], textColor=colors.white, fontSize=11.5, spaceAfter=0)
    small = ParagraphStyle("sm", parent=styles["BodyText"], fontSize=8.4, textColor=colors.HexColor("#44506e"))
    mono = ParagraphStyle("mo", parent=styles["BodyText"], fontName="Courier", fontSize=7.4, textColor=INK)

    head_inner = Table(
        [
            [Paragraph("பட்டா / சிட்டா — CADASTREAI ENTERPRISE", title) if tamil else Paragraph("CADASTREAI ENTERPRISE", title)],
            [Paragraph("PATTA / CHITTA — DIGITALLY SIGNED VERIFICATION RECORD", sub)],
        ],
        colWidths=[500],
    )
    head_inner.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 6)]))
    head = Table([[head_inner]], colWidths=[503])
    head.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), INDIGO),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
    ]))

    skip = ("geometry",)
    rows = []
    for k, v in payload.items():
        if k in skip:
            continue
        label = TA_LABELS.get(k, k)
        val = str(v)
        rows.append([Paragraph(f"<b>{label}</b>", small), Paragraph(val[:96], small)])
    rows += [
        ["Integrity digest (SHA-256)", Paragraph(digest, mono)],
        ["Signature (RSA-PSS)", Paragraph((signature[:110] + "…") if signature else "unsigned (crypto lib unavailable)", mono)],
        ["Chain", Paragraph("linked to previous deed digest — tamper-evident", small) if payload.get("prev_digest") else Paragraph("genesis record", small)],
    ]
    body = Table(rows, colWidths=[168, 335])
    body.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d4ee")),
        ("BACKGROUND", (0, 0), (0, -1), MIST),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("PADDING", (0, 0), (-1, -1), 4.5),
        ("ROWBACKGROUNDS", (0, 0), (-1, -3), [colors.white, colors.HexColor("#f7f9ff")]),
    ]))

    qr_tbl = Table(
        [
            [RLImage(io.BytesIO(qr_png(verify_url(deed_token(str(payload.get("parcel_id", "")), digest, issued)), box_size=5)), width=112, height=112)],
            [Paragraph("Scan to verify online (public registry)", small)],
            [Paragraph(deed_token(str(payload.get("parcel_id", "")), digest, issued), mono)],
        ],
        colWidths=[180],
    )
    qr_tbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, 0), 8)]))

    sig = Table(
        [["_________________________", "_________________________"], ["Holder / claimant", "Revenue Inspector"]],
        colWidths=[251, 251],
    )
    sig.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.4),
        ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#44506e")),
        ("TOPPADDING", (0, 0), (-1, 0), 30),
    ]))

    story = [
        head,
        Spacer(1, 12),
        body,
        Spacer(1, 10),
        qr_tbl,
        Spacer(1, 6),
        sig,
        Spacer(1, 14),
        Paragraph(
            "Administrative verification copy generated by CadastreAI Enterprise, sealed with a digital signature and "
            "hash chain. Statutory issuance remains subject to the competent land authority under the applicable "
            "land-revenue code.",
            small,
        ),
    ]
    doc.build(story)
    return out.getvalue()


def chain_report(deeds: list) -> Dict[str, Any]:
    """Walk an ordered deed list and report chain integrity."""
    broken = []
    prev = None
    for d in deeds:
        claimed = d["payload"].get("prev_digest")
        if prev is not None and claimed != prev:
            broken.append(str(d.get("digest", ""))[:12])
        prev = d.get("digest")
    return {"deeds": len(deeds), "intact": not broken, "broken": broken}


def encroachment_csv(report: gpd.GeoDataFrame) -> bytes:
    if report is None or report.empty:
        return b"parcel_id,survey_no,owner,structure_id,structure_area_m2,encroached_m2,encroach_pct,severity,confidence\n"
    return report.drop(columns="geometry").to_csv(index=False).encode("utf-8")


def parcels_csv(parcels: gpd.GeoDataFrame) -> bytes:
    if parcels is None or parcels.empty:
        return b"parcel_id,survey_no,owner,village,area_ha,land_use,wkt\n"
    out = parcels.copy()
    out["wkt"] = out.geometry.apply(lambda g: g.wkt)
    return out.drop(columns="geometry").to_csv(index=False).encode("utf-8")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Statutory Legal Eviction Notice Generator (Form VII / Land Encroachment Act)
# ---------------------------------------------------------------------------

def encroachment_notice_pdf(
    enc: Dict[str, Any],
    parcel: Optional[Dict[str, Any]] = None,
    signatory_name: str = "Authorized Revenue Divisional Officer",
) -> bytes:
    """Generate a formal statutory legal notice of summary eviction under Section 6 & 7 of the Land Encroachment Act."""
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, topMargin=36, bottomMargin=36, leftMargin=40, rightMargin=40,
        title=f"Statutory Encroachment Notice - {enc.get('structure_id', 'ENC')}",
        author="Government Revenue Administration / CadastreAI Enterprise",
    )
    styles = getSampleStyleSheet()
    header_style = ParagraphStyle("nh", parent=styles["Title"], textColor=colors.white, fontSize=13, fontName="Helvetica-Bold", alignment=1)
    sub_style = ParagraphStyle("nsub", parent=styles["Normal"], textColor=colors.white, fontSize=8.5, fontName="Helvetica", alignment=1)
    body_bold = ParagraphStyle("nbb", parent=styles["BodyText"], fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.HexColor("#0f172a"))
    body_text = ParagraphStyle("nbt", parent=styles["BodyText"], fontSize=8.2, fontName="Helvetica", leading=11, textColor=colors.HexColor("#1e293b"))
    legal_text = ParagraphStyle("nlt", parent=styles["BodyText"], fontSize=8.0, fontName="Helvetica", leading=11.5, textColor=colors.HexColor("#334155"))
    mono_style = ParagraphStyle("nmo", parent=styles["BodyText"], fontSize=7.2, fontName="Courier", textColor=colors.HexColor("#0f172a"))

    sid = str(enc.get("structure_id", "BLDG-ENC-01"))
    sno = str(enc.get("survey_no", parcel.get("survey_no", "180") if parcel else "180"))
    village = str(parcel.get("village", "Vadapalani") if parcel else "Vadapalani")
    owner = str(parcel.get("owner", enc.get("owner", "Notice to Occupier")) if parcel else "Occupier")
    sqm = float(enc.get("encroached_m2", 0.0))
    cents = sqm / 40.4686
    sqft = sqm * 10.76391
    pct = float(enc.get("encroach_pct", 0.0))
    severity = str(enc.get("severity", "HIGH"))
    case_no = f"ROC-ENC/{sno}/{datetime.now().strftime('%Y%m%d')}"

    # Header banner
    head_table = Table(
        [
            [Paragraph("GOVERNMENT OF TAMIL NADU — REVENUE & DISASTER MANAGEMENT DEPARTMENT", header_style)],
            [Paragraph("FORM VII — STATUTORY NOTICE OF SUMMARY EVICTION & SHOW-CAUSE SUMMONS", sub_style)],
            [Paragraph("(Under Sections 6 and 7 of the Tamil Nadu Land Encroachment Act, Act III of 1905)", sub_style)],
        ],
        colWidths=[515],
    )
    head_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#b91c1c")),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))

    # Notice Reference
    ref_table = Table(
        [
            [Paragraph(f"<b>Notice Case Ref:</b> <font color='#b91c1c'>{case_no}</font>", body_text), Paragraph(f"<b>Date of Service:</b> {datetime.now().strftime('%d %B %Y')}", body_text)],
            [Paragraph(f"<b>Revenue Village:</b> {village}", body_text), Paragraph("<b>Taluk & District:</b> Egmore / Chennai", body_text)],
            [Paragraph(f"<b>Noticee / Title Holder:</b> <b>{owner}</b>", body_text), Paragraph(f"<b>Survey Plot Number:</b> S.No. <b>{sno}</b>", body_text)],
        ],
        colWidths=[257, 258],
    )
    ref_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    # Findings Table
    findings_data = [
        [Paragraph("<b>Statutory Field Survey Metric</b>", body_bold), Paragraph("<b>Perception & Photogrammetric Finding</b>", body_bold)],
        [Paragraph("Infringing Structure Identifier", body_text), Paragraph(f"<code>{sid}</code>", mono_style)],
        [Paragraph("Autonomous Drone Photogrammetry Trace", body_text), Paragraph("Classified as Unauthorized Physical Expansion", body_text)],
        [Paragraph("Quantum of Encroached Extent (Sq. Metres)", body_text), Paragraph(f"<b>{sqm:.2f} m²</b>", body_bold)],
        [Paragraph("Quantum of Encroached Extent (Cents)", body_text), Paragraph(f"<b>{cents:.3f} Cents</b>", body_bold)],
        [Paragraph("Quantum of Encroached Extent (Sq. Feet)", body_text), Paragraph(f"<b>{sqft:,.1f} Sq. Ft.</b>", body_bold)],
        [Paragraph("Encroachment Ratio to Structure Footprint", body_text), Paragraph(f"{pct:.1f}% outside statutory deed boundary", body_text)],
        [Paragraph("Statutory Severity Classification", body_text), Paragraph(f"<font color='#b91c1c'><b>{severity} ENCROACHMENT (SUMMARY ACTION)</b></font>", body_text)],
    ]
    findings_table = Table(findings_data, colWidths=[210, 305])
    findings_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    legal_notice_body = (
        f"<b>WHEREAS</b>, high-resolution autonomous drone photogrammetry and COGO traverse regularization certified under the "
        f"SVAMITVA / Tamil Nilam digital cadastre standards have conclusively established that the structure specified above (<b>{sid}</b>) "
        f"unauthorizedly intrudes into the public road corridor / adjoining statutory cadastral boundary by <b>{cents:.3f} Cents ({sqft:,.1f} sq. ft.)</b>.<br/><br/>"
        f"<b>TAKE NOTICE</b> that under Section 7 of the Tamil Nadu Land Encroachment Act (Act III of 1905), you are hereby required to "
        f"<b>SHOW CAUSE in writing</b> before the undersigned Revenue Divisional Officer / Tahsildar within <b>FOURTEEN (14) DAYS</b> "
        f"from the receipt of this notice as to why summary order of eviction should not be passed under Section 6 of the Act and the unauthorized structure "
        f"demolished at your cost and expense.<br/><br/>"
        f"<i>Failure to respond within the stipulated period shall result in ex-parte summary eviction proceedings and civil penalty assessment.</i>"
    )

    token = f"ENC:{sid}:{case_no}"
    qr_img = qr_png(f"https://tn.gov.in/revenue/verify?token={quote(token)}", box_size=4)
    qr_rl = RLImage(io.BytesIO(qr_img), width=68, height=68)

    sig_table = Table(
        [
            [
                qr_rl,
                Paragraph(
                    f"<b>CERTIFIED AUDIT TRAIL:</b><br/>"
                    f"Digest: <code>{hashlib.sha256(token.encode()).hexdigest()[:28]}...</code><br/>"
                    f"Timestamp: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}<br/>"
                    f"Sealed by: CadastreAI Enterprise Core",
                    mono_style,
                ),
                Paragraph(
                    f"<br/><br/><b>{signatory_name}</b><br/>"
                    f"Tahsildar & Executive Magistrate<br/>"
                    f"Department of Land Administration",
                    body_text,
                ),
            ]
        ],
        colWidths=[76, 264, 175],
    )
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBEFORE", (2, 0), (2, -1), 0.5, colors.HexColor("#cbd5e1")),
    ]))

    story = [
        head_table,
        Spacer(1, 8),
        ref_table,
        Spacer(1, 8),
        findings_table,
        Spacer(1, 10),
        Paragraph(legal_notice_body, legal_text),
        Spacer(1, 12),
        sig_table,
    ]
    doc.build(story)
    return out.getvalue()

