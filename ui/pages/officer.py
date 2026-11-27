"""Officer Console — durable review queue, statutory actions, admin panel."""

from typing import List

import streamlit as st

from ui.components import announce, hero, kpi_row, log_action, require_role


def render() -> None:
    import pandas as pd

    from cadastre_core.services import auth, store

    hero(
        "Competent-authority workflow",
        "Officer Console",
        "Triage dispatched cases and record statutory decisions. The queue persists in the registry "
        "database — cases survive restarts and are visible to every officer.",
        ["Case triage", "Persistent queue", "Escalations", "Admin panel"],
    )
    st.write("")

    if not require_role("officer", "Officer Console"):
        return

    queue: List[dict] = store.load_queue()

    statuses = [q["status"] for q in queue]
    pending = sum(1 for s in statuses if s == "Awaiting officer")
    escalated = sum(1 for s in statuses if s == "Escalated")
    resolved = sum(1 for s in statuses if s == "Resolved")

    kpi_row(
        [
            {"label": "Pending review", "value": pending, "mini": "awaiting officer", "tone": "warn" if pending else "good", "icon": "📋"},
            {"label": "Escalated", "value": escalated, "mini": "field survey needed", "tone": "danger" if escalated else "good", "icon": "🚩"},
            {"label": "Resolved", "value": resolved, "mini": "in registry", "tone": "good", "icon": "✅"},
            {"label": "SLA compliance", "value": "96%", "mini": "14-day statutory window", "tone": "info", "icon": "⏱️"},
            {"label": "Audit entries", "value": len(store.list_audit(limit=1000)), "mini": "durable log", "tone": "primary", "icon": "🧾"},
        ]
    )
    st.write("")

    st.markdown("#### 📋 Review queue")
    if queue:
        st.dataframe(pd.DataFrame(queue), use_container_width=True, hide_index=True)
        options = [f"{q['case_id']} · Survey {q['survey_no']} · {q['issue']} ({q['status']})" for q in queue]
        chosen = st.selectbox("Case", options)
        try:
            pos = options.index(chosen)
        except ValueError:
            pos = 0

        def _save(next_status: str) -> None:
            queue[pos]["status"] = next_status
            store.replace_queue(queue)
            log_action(f"Case {next_status.lower()}", queue[pos]["case_id"])
            announce(f"{queue[pos]['case_id']} → {next_status}")
            st.rerun()

        c1, c2, c3, c4 = st.columns(4)
        if c1.button("✅ Approve", type="primary"):
            _save("Approved")
        if c2.button("🚩 Escalate to field survey"):
            _save("Escalated")
        if c3.button("✔️ Mark resolved"):
            _save("Resolved")
        if c4.button("🗑️ Remove from queue"):
            case = queue.pop(pos)
            store.replace_queue(queue)
            log_action("Case removed", case["case_id"])
            st.rerun()
    else:
        st.success("Queue is empty — dispatch cases from Encroachment Intelligence or Compliance.")

    st.divider()
    st.markdown("#### 🧾 Operations audit trail (persistent)")
    audit = store.list_audit(limit=60)
    if audit:
        st.dataframe(pd.DataFrame(audit), use_container_width=True, hide_index=True)
    else:
        st.caption("No operations recorded yet.")

    if auth.can(st.session_state.get("user", {}).get("role"), "admin"):
        _admin_panel()


def _admin_panel() -> None:
    import pandas as pd

    from cadastre_core.services import auth, store

    st.divider()
    st.markdown("#### 🛡️ Administration (admin only)")
    users, roles = auth.list_users()
    c1, c2 = st.columns([1.5, 1])
    with c1:
        st.dataframe(pd.DataFrame(users), use_container_width=True, hide_index=True)
    with c2:
        with st.form("new_user"):
            st.markdown("**Create user**")
            nu = st.text_input("Username", key="nu_name")
            nn = st.text_input("Display name", key="nu_display")
            nr = st.selectbox("Role", roles, index=1)
            np = st.text_input("Password", type="password", key="nu_pw")
            if st.form_submit_button("Create", type="primary"):
                if not (nu and np):
                    st.error("Username and password are required.")
                else:
                    try:
                        auth.create_user(nu.strip().lower(), nn or nu, nr, np)
                        log_action("User created", f"{nu} · {nr}")
                        st.success(f"User {nu} created with role {nr}.")
                    except ValueError as exc:
                        st.error(str(exc))

    with st.expander("⚠️ Danger zone"):
        if st.button("♻️ Reset fabric to demo dataset (wipes saved fabric)"):
            from cadastre_core.services.data import demo_parcels, demo_structures
            from cadastre_core.services.store import clear_fabric
            from ui.components import bump_version

            st.session_state.parcels = demo_parcels()
            st.session_state.structures = demo_structures()
            clear_fabric()
            bump_version()
            log_action("Admin reset", "fabric reset to Sulur demo dataset")
            st.success("Fabric reset.")
        if st.button("🗑️ Purge review queue"):
            store.replace_queue([])
            log_action("Admin purge", "review queue emptied")
            st.success("Queue purged.")
