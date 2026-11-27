"""Deed Verification — public-registry token/digest/signature verification."""

from typing import Any, Dict

import streamlit as st

from ui.components import badge, hero, log_action


def render() -> None:
    import json

    from cadastre_core.services import store
    from cadastre_core.services.docs import deed_pdf, parse_token, verify_hash, verify_signature

    hero(
        "Registry verification",
        "Deed & QR Verification",
        "Verify a printed deed against the durable public registry: parse the QR token, recompute the "
        "SHA-256 digest, check the RSA-PSS signature and walk the tamper-evident chain.",
        ["Token parse", "SHA-256 recompute", "RSA-PSS check", "Chain walk"],
    )
    st.write("")

    st.markdown("#### 📱 Token verification")
    token = st.text_input("Verification token", value=st.session_state.get("last_deed", {}).get("token", ""), placeholder="CADASTREAI|parcel|digest|YYYY-MM-DD")
    if st.button("✅ Verify against registry", type="primary"):
        parsed = parse_token(token)
        if parsed is None:
            st.error("Malformed token — expected CADASTREAI|parcel|digest|YYYY-MM-DD.")
        else:
            record = store.find_deed_by_prefix(parsed["digest_prefix"])
            if record is None:
                st.error(f"No registry entry for digest prefix {parsed['digest_prefix']}.")
                log_action("Verify FAIL", f"{parsed['parcel_id']} prefix {parsed['digest_prefix']}")
            else:
                payload: Dict[str, Any] = record["payload"]
                digest = record["digest"]
                recomputed = verify_hash(payload)
                sig_ok = verify_signature(digest, record.get("signature"))
                chain = store.chain_valid()
                problems = []
                if recomputed != digest:
                    problems.append("digest mismatch — payload altered")
                if sig_ok is False:
                    problems.append("digital signature invalid")
                if payload.get("parcel_id") != parsed["parcel_id"]:
                    problems.append("token parcel mismatch")
                if problems:
                    st.error("🚨 FAILED — " + "; ".join(problems))
                    log_action("Verify FAIL", f"{payload.get('parcel_id')} {digest[:12]}")
                else:
                    sig_chip = badge("RSA SIGNATURE ✓", "good") if sig_ok else badge("unsigned", "warn")
                    chain_chip = badge("CHAIN INTACT", "good") if chain["intact"] else badge(f"CHAIN BROKEN ({len(chain['broken'])})", "danger")
                    st.markdown(
                        f'<div class="panel" style="border-left:5px solid #16a34a">'
                        f"<h4>✅ VALID — integrity verified</h4>"
                        f"<p style='margin:.2rem 0'><b>Survey {payload.get('survey_no')}</b> · {payload.get('owner')} · "
                        f"{payload.get('village')} · {payload.get('area_ha')} ha · {payload.get('land_use')}</p>"
                        f"<div class='sub'>{sig_chip} {chain_chip} · Issued {payload.get('issued_utc')} · "
                        f"Prev digest: {(payload.get('prev_digest') or 'genesis')[:16]}…</div></div>",
                        unsafe_allow_html=True,
                    )
                    log_action("Verify OK", f"{payload.get('parcel_id')} digest {digest[:12]}")
                    st.download_button(
                        "⬇️ Reissue signed PDF",
                        data=deed_pdf(payload, digest, str(payload.get("issued_utc", "")), record.get("signature")),
                        file_name=f"{payload.get('survey_no')}_patta_verification.pdf",
                        mime="application/pdf",
                    )

    st.divider()
    st.markdown("#### 🧮 Standalone digest check")
    st.caption("Recompute SHA-256 over a canonical payload JSON entirely offline.")
    payload_text = st.text_area("Payload JSON", value=json.dumps(st.session_state.get("last_deed", {}).get("payload", {}), indent=2), height=150)
    given = st.text_input("Digest to compare")
    if st.button("Compare digest"):
        try:
            computed = verify_hash(json.loads(payload_text))
            if given.strip() and computed == given.strip():
                st.success("DIGEST MATCH — payload integrity verified.")
            elif given.strip():
                st.error("DIGEST MISMATCH.")
            else:
                st.info(f"Computed digest: `{computed}`")
        except json.JSONDecodeError as exc:
            st.error(f"Invalid JSON: {exc}")

    st.divider()
    chain = store.chain_valid()
    deeds = store.list_deeds()
    st.markdown(f"#### 📚 Public registry ({chain['deeds']} deeds · chain {'intact ✓' if chain['intact'] else 'BROKEN ✗'})")
    if deeds:
        rows = [
            {
                "digest": d["digest"][:12] + "…",
                "parcel_id": d["payload"].get("parcel_id"),
                "survey_no": d["payload"].get("survey_no"),
                "owner": d["payload"].get("owner"),
                "area_ha": d["payload"].get("area_ha"),
                "signed": "✓" if d.get("signature") else "—",
                "issued": d["payload"].get("issued_utc"),
            }
            for d in deeds
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No deeds in the registry yet — issue one in the Patta / Chitta page (officer role).")
