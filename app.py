"""ScholarOS — AI-Powered Student Career, Hackathon & Study Planner.

Backed by Hindsight Memory (`hindsight-client`) with automatic local JSON
fallback (`student_data.json`), sleep-aware study planning, live Web Audio
study timer, and auto-generated Master CV / Company-Tailored Resumes.
"""

from __future__ import annotations

import html as html_lib
from datetime import datetime, time
import streamlit as st
import streamlit.components.v1 as components

from band_client import BandAIClient
from memory_engine import ScholarMemoryEngine, get_last_llm_error
from resume_generator import (
    analyze_jd_fit,
    generate_master_cv,
    generate_tailored_resume,
    markdown_to_pdf_bytes,
    markdown_to_printable_html,
)

st.set_page_config(
    page_title="ScholarOS — AI Student Career & Study Planner",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom Styling
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.5rem;
    }
    .scholar-banner {
        background: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #4338ca 100%);
        color: #ffffff;
        padding: 1.25rem 1.6rem;
        border-radius: 14px;
        margin-bottom: 1.1rem;
        box-shadow: 0 8px 24px rgba(49, 46, 129, 0.18);
    }
    .scholar-banner h1 {
        margin: 0;
        font-size: 1.85rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .scholar-banner p {
        margin: 0.35rem 0 0;
        color: #e0e7ff;
        font-size: 0.96rem;
    }
    .badge {
        display: inline-block;
        padding: 0.22rem 0.62rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-right: 0.35rem;
    }
    .badge-red {
        background: #fee2e2;
        color: #b91c1c;
        border: 1px solid #fca5a5;
    }
    .badge-amber {
        background: #fef3c7;
        color: #92400e;
        border: 1px solid #fcd34d;
    }
    .badge-green {
        background: #dcfce7;
        color: #166534;
        border: 1px solid #86efac;
    }
    .badge-blue {
        background: #dbeafe;
        color: #1e40af;
        border: 1px solid #93c5fd;
    }
    .badge-slate {
        background: #f1f5f9;
        color: #334155;
        border: 1px solid #cbd5e1;
    }
    .card-box {
        border: 1px solid rgba(148, 163, 184, 0.28);
        border-radius: 12px;
        padding: 0.95rem 1.1rem;
        margin-bottom: 0.75rem;
        background: rgba(248, 250, 252, 0.04);
    }
    .sidebar-card {
        border: 1px solid rgba(148, 163, 184, 0.3);
        border-radius: 10px;
        padding: 0.75rem 0.85rem;
        margin-bottom: 0.7rem;
        font-size: 0.88rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Engine Initialization (Persisted across reruns via session_state)
# ---------------------------------------------------------------------------
if "engine" not in st.session_state:
    st.session_state.engine = ScholarMemoryEngine()

engine: ScholarMemoryEngine = st.session_state.engine

if "sidebar_reflect" not in st.session_state:
    st.session_state.sidebar_reflect = engine.reflect(
        "Summarize the student's study habits, verified skills, urgent deadlines, and career focus."
    )

if "sidebar_recall" not in st.session_state:
    st.session_state.sidebar_recall = engine.recall(
        "student skills courses hackathons exams study habits",
        limit=8,
    )

if "generated_resume" not in st.session_state:
    st.session_state.generated_resume = None

if "band_api_key_override" not in st.session_state:
    st.session_state.band_api_key_override = ""

if "band_chats" not in st.session_state:
    st.session_state.band_chats = []

if "band_messages" not in st.session_state:
    st.session_state.band_messages = []

band_client = BandAIClient(
    api_key=st.session_state.band_api_key_override or None,
)


def _refresh_sidebar_memory(recall_query: str = "student skills courses hackathons exams study habits") -> None:
    st.session_state.sidebar_reflect = engine.reflect(
        "Summarize the student's study habits, verified skills, urgent deadlines, and career focus."
    )
    st.session_state.sidebar_recall = engine.recall(recall_query, limit=10)


def _format_hackathon_countdown(deadline_str: str, status: str) -> tuple[str, str, bool]:
    """Return (badge_text, badge_css_class, is_urgent_48h)."""
    if status == "Submitted":
        return "Submitted", "badge-green", False
    try:
        dl = datetime.strptime(deadline_str.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        try:
            dl = datetime.strptime(deadline_str.strip(), "%Y-%m-%d")
        except ValueError:
            return deadline_str, "badge-slate", False

    hours_left = (dl - datetime.now()).total_seconds() / 3600.0
    if hours_left < 0:
        return "Deadline Passed", "badge-slate", False
    if hours_left <= 48:
        hrs_int = max(1, int(round(hours_left)))
        return f"URGENT: {hrs_int}h left (<48h)", "badge-red", True
    days_left = int(hours_left // 24)
    rem_hrs = int(hours_left % 24)
    return f"{days_left}d {rem_hrs}h left", "badge-amber" if days_left <= 5 else "badge-blue", False


def _format_exam_countdown(due_date_str: str, completed: bool) -> tuple[str, str]:
    if completed:
        return "Completed", "badge-green"
    try:
        due = datetime.strptime(due_date_str.strip(), "%Y-%m-%d").date()
        days = (due - datetime.now().date()).days
        if days < 0:
            return f"Overdue by {abs(days)}d", "badge-red"
        if days == 0:
            return "Due Today!", "badge-red"
        if days <= 2:
            return f"Due in {days}d (Urgent)", "badge-red"
        if days <= 7:
            return f"Due in {days}d", "badge-amber"
        return f"Due in {days}d", "badge-blue"
    except ValueError:
        return due_date_str, "badge-slate"


# ---------------------------------------------------------------------------
# Sidebar — Live Hindsight Memory Inspector (Always Visible)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🧠 Hindsight Memory Live")
    if engine.cloud_available:
        st.success(f"**Cloud Connected**  \nBank: `{engine.bank_id}`")
    else:
        st.warning(f"**Local JSON Fallback**  \nBank: `{engine.bank_id}`")
    st.caption(engine.status_message)
    if engine.last_sync_time:
        st.caption(f"Last Hindsight Sync: `{engine.last_sync_time}`")

    if engine.cloud_available:
        unsynced = sum(1 for m in engine.data.get("memory_log", []) if not m.get("synced_to_cloud"))
        if unsynced > 0:
            if st.button(f"☁️ Sync {unsynced} Pending Facts to Cloud", use_container_width=True):
                count = engine.sync_initial_to_cloud()
                st.toast(f"Synced {count} facts to Hindsight Cloud!", icon="☁️")
                _refresh_sidebar_memory()
                st.rerun()

    st.divider()
    st.markdown("### 💡 Memory Insights (`reflect`)")
    if st.button("🔄 Refresh `reflect()` Insights", use_container_width=True):
        st.session_state.sidebar_reflect = engine.reflect(
            "What has ScholarOS learned about this student's skills, habits, urgent deadlines, and career trajectory?"
        )

    reflect_data = st.session_state.sidebar_reflect
    st.caption(f"Source: `{reflect_data.get('source', 'local_fallback')}`")
    st.info(reflect_data.get("text", "No insights generated yet."))

    st.divider()
    st.markdown("### 🔍 Inspect Recent `recall` Facts")
    inspect_query = st.text_input(
        "Recall query",
        value="skills courses hackathons exams",
        key="sidebar_recall_query",
        label_visibility="collapsed",
        placeholder="Query Hindsight memory...",
    )
    if st.button("🧪 Run `recall()` Inspection", use_container_width=True):
        st.session_state.sidebar_recall = engine.recall(inspect_query or "student portfolio", limit=10)

    recall_data = st.session_state.sidebar_recall
    st.caption(
        f"Source: `{recall_data.get('source', 'local_fallback')}` | "
        f"Facts returned: `{len(recall_data.get('facts', []))}`"
    )
    for idx, fact in enumerate(recall_data.get("facts", [])[:6], start=1):
        ftype = html_lib.escape(str(fact.get("type", "fact")).upper())
        ftext = html_lib.escape(str(fact.get("text", "")))
        st.markdown(
            f"<div class='sidebar-card'><strong>{idx}. [{ftype}]</strong><br/>{ftext}</div>",
            unsafe_allow_html=True,
        )

    with st.expander("📜 Recent `retain()` Write Log"):
        logs = list(reversed(engine.data.get("memory_log", [])))[:8]
        if not logs:
            st.caption("No retain events logged yet.")
        for entry in logs:
            sync_icon = "☁️" if entry.get("synced_to_cloud") else "💾"
            st.caption(f"{sync_icon} `{entry.get('timestamp', '')}` [{entry.get('category', '')}]")
            st.write(entry.get("content", ""))

    st.divider()
    st.markdown("### 🤝 Band.ai Bridge")
    if band_client.is_configured:
        st.success("`BAND_API_KEY` configured (`app.band.ai`)")
    else:
        st.info("Optional: add `BAND_API_KEY` in `.env` or Tab 5 to connect `app.band.ai` rooms.")


# ---------------------------------------------------------------------------
# Header Banner & Top Status Metrics
# ---------------------------------------------------------------------------
profile = engine.data.get("profile", {})
exams = engine.data.get("exams", [])
hackathons = engine.data.get("hackathons", [])
courses = engine.data.get("courses", [])
sleep_prefs = engine.data.get("sleep_preferences", {})

upcoming_exams = [e for e in exams if not e.get("completed")]
urgent_hackathons = [
    h for h in hackathons if _format_hackathon_countdown(h["deadline"], h["status"])[2]
]
active_hackathons = [h for h in hackathons if h.get("status") != "Submitted"]
completed_courses = [c for c in courses if c.get("completed")]

st.markdown(
    f"""
    <div class="scholar-banner">
      <h1>🎓 ScholarOS — AI Student Career, Hackathon & Study Planner</h1>
      <p>Persistent Hindsight Memory (<code>{html_lib.escape(engine.bank_id)}</code>) • Welcome back, <strong>{html_lib.escape(profile.get('name', 'Student'))}</strong></p>
    </div>
    """,
    unsafe_allow_html=True,
)

m1, m2, m3, m4 = st.columns(4)
next_exam_label = (
    sorted(upcoming_exams, key=lambda x: x.get("due_date", "9999"))[0]["due_date"]
    if upcoming_exams
    else "All clear"
)
m1.metric("📚 Upcoming Exams", len(upcoming_exams), f"Next: {next_exam_label}")
m2.metric(
    "🚀 Hackathons Due Soon",
    len(urgent_hackathons),
    f"{len(active_hackathons)} active total",
    delta_color="inverse" if urgent_hackathons else "normal",
)
m3.metric(
    "🏅 Courses Completed",
    f"{len(completed_courses)} / {len(courses)}",
    f"{len(courses) - len(completed_courses)} in progress",
)
m4.metric(
    "😴 Sleep Target",
    f"{sleep_prefs.get('target_sleep_hours', 7.5)} hrs",
    f"Bedtime {sleep_prefs.get('preferred_bedtime', '23:00')}",
)

st.write("")

# ---------------------------------------------------------------------------
# Main 5 Tabs
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "👤 My Portfolio & Academics",
        "🚀 Hackathons & Courses",
        "🧠 Smart Study & Sleep Planner",
        "📄 Auto-Resume & CV Builder",
        "🤝 Band.ai Agent Hub",
    ]
)

# ===========================================================================
# TAB 1: My Portfolio & Academics
# ===========================================================================
with tab1:
    col_profile, col_exams = st.columns([1.15, 1.0], gap="large")

    with col_profile:
        st.subheader("Student Career Profile")
        st.caption("Saving automatically pushes structured portfolio facts to Hindsight via `retain()`.")
        with st.expander("🐙 Auto-Import Projects & Skills from GitHub"):
            gh_col1, gh_col2 = st.columns([2.2, 1])
            gh_input = gh_col1.text_input(
                "GitHub Username or URL",
                value=profile.get("github", ""),
                key="gh_import_input",
                label_visibility="collapsed",
                placeholder="https://github.com/username or username",
            )
            if gh_col2.button("⚡ Fetch Repos", use_container_width=True):
                with st.spinner("Fetching public GitHub repositories..."):
                    gh_res = engine.fetch_github_portfolio(gh_input)
                if gh_res.get("ok"):
                    new_skills = list(profile.get("skills", []))
                    for lang in gh_res.get("languages", []):
                        if lang not in new_skills:
                            new_skills.append(lang)
                    merged_profile = dict(profile)
                    merged_profile["github"] = f"https://github.com/{gh_res['username']}"
                    merged_profile["skills"] = new_skills
                    if gh_res.get("projects"):
                        merged_profile["projects_summary"] = "\n".join(gh_res["projects"])
                    engine.update_profile(merged_profile)
                    _refresh_sidebar_memory()
                    st.toast(
                        f"Imported {gh_res['repo_count']} GitHub repos & {len(gh_res['languages'])} languages!",
                        icon="🐙",
                    )
                    st.rerun()
                else:
                    st.warning(gh_res.get("error", "GitHub import failed."))

        with st.form("profile_form"):
            p_name = st.text_input("Full Name", value=profile.get("name", ""))
            c_deg, c_yr = st.columns([2, 1])
            p_degree = c_deg.text_input("Degree & Major", value=profile.get("degree", ""))
            p_grad = c_yr.text_input("Grad Year", value=profile.get("graduation_year", ""))

            c_col, c_gpa = st.columns([2, 1])
            p_college = c_col.text_input("College / University", value=profile.get("college", ""))
            p_gpa = c_gpa.text_input("GPA / CGPA", value=profile.get("gpa", ""))

            p_email = st.text_input("Email", value=profile.get("email", ""))
            c_gh, c_li = st.columns(2)
            p_github = c_gh.text_input("GitHub URL", value=profile.get("github", ""))
            p_linkedin = c_li.text_input("LinkedIn URL", value=profile.get("linkedin", ""))

            p_skills = st.text_input(
                "Skills (comma-separated)",
                value=", ".join(profile.get("skills", [])),
            )
            p_roles = st.text_input(
                "Target Roles (comma-separated)",
                value=", ".join(profile.get("target_roles", [])),
            )
            p_projects = st.text_area(
                "Key Projects Summary (one per line)",
                value=profile.get("projects_summary", ""),
                height=115,
            )

            if st.form_submit_button("💾 Save Profile & Retain in Hindsight", use_container_width=True, type="primary"):
                updated_profile = {
                    "name": p_name.strip(),
                    "degree": p_degree.strip(),
                    "college": p_college.strip(),
                    "graduation_year": p_grad.strip(),
                    "gpa": p_gpa.strip(),
                    "email": p_email.strip(),
                    "github": p_github.strip(),
                    "linkedin": p_linkedin.strip(),
                    "skills": [s.strip() for s in p_skills.split(",") if s.strip()],
                    "target_roles": [r.strip() for r in p_roles.split(",") if r.strip()],
                    "projects_summary": p_projects.strip(),
                }
                res = engine.update_profile(updated_profile)
                _refresh_sidebar_memory()
                cloud_note = "Hindsight Cloud" if res["cloud_synced"] else "Local JSON Fallback"
                st.toast(f"Profile retained in {cloud_note}!", icon="🧠")
                st.rerun()

    with col_exams:
        st.subheader("Upcoming Academic Exams & Deadlines")
        with st.form("add_exam_form", clear_on_submit=True):
            ex_subj = st.text_input("Course / Exam Name", placeholder="e.g. CS401: Distributed Systems Final")
            ec1, ec2 = st.columns(2)
            ex_date = ec1.date_input("Exam / Deadline Date")
            ex_prio = ec2.selectbox("Priority", ["High", "Medium", "Low"])
            ex_notes = st.text_input("Syllabus / Focus Notes", placeholder="Key chapters, lab deliverables...")
            if st.form_submit_button("➕ Add Exam & Retain in Hindsight", use_container_width=True):
                if ex_subj.strip():
                    res = engine.add_exam(
                        subject=ex_subj.strip(),
                        due_date=ex_date.strftime("%Y-%m-%d"),
                        priority=ex_prio,
                        notes=ex_notes.strip(),
                    )
                    _refresh_sidebar_memory()
                    st.toast("Academic milestone retained in memory!", icon="📚")
                    st.rerun()
                else:
                    st.error("Please enter a Course / Exam Name.")

        st.markdown("#### Scheduled Milestones")
        sorted_exams = sorted(exams, key=lambda x: (x.get("completed", False), x.get("due_date", "9999")))
        if not sorted_exams:
            st.info("No academic exams or deadlines added yet.")
        for exam in sorted_exams:
            badge_text, badge_cls = _format_exam_countdown(exam["due_date"], exam.get("completed", False))
            prio_cls = "badge-red" if exam.get("priority") == "High" else "badge-slate"
            st.markdown(
                f"""
                <div class="card-box">
                  <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                    <strong>{html_lib.escape(exam['subject'])}</strong>
                    <div>
                      <span class="badge {prio_cls}">{html_lib.escape(exam.get('priority', 'Medium'))}</span>
                      <span class="badge {badge_cls}">{html_lib.escape(badge_text)}</span>
                    </div>
                  </div>
                  <div style="font-size:0.86rem; opacity:0.85; margin-top:4px;">
                    📅 Date: <code>{html_lib.escape(exam['due_date'])}</code> — {html_lib.escape(exam.get('notes', ''))}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            b1, b2 = st.columns(2)
            toggle_label = "↩️ Re-open" if exam.get("completed") else "✅ Mark Done"
            if b1.button(toggle_label, key=f"toggle_exam_{exam['id']}", use_container_width=True):
                engine.toggle_exam_complete(exam["id"])
                _refresh_sidebar_memory()
                st.rerun()
            if b2.button("🗑️ Remove", key=f"del_exam_{exam['id']}", use_container_width=True):
                engine.delete_exam(exam["id"])
                st.rerun()

        with st.expander("⚙️ Demo Utilities"):
            if st.button("🔄 Reset to Sample Student Data", use_container_width=True):
                engine.reset_to_sample_data()
                _refresh_sidebar_memory()
                st.toast("Reset to fresh sample student data!", icon="🔄")
                st.rerun()


# ===========================================================================
# TAB 2: Hackathons & Courses
# ===========================================================================
with tab2:
    col_hack, col_course = st.columns(2, gap="large")

    # --- Hackathon Tracker ---
    with col_hack:
        st.subheader("🚀 Hackathon Tracker")
        st.caption("Deadlines within **48 hours** are highlighted in red. 1-click actions retain updates in Hindsight.")

        with st.expander("➕ Add New Hackathon"):
            with st.form("add_hackathon_form", clear_on_submit=True):
                h_name = st.text_input("Hackathon Name", placeholder="e.g. HackMIT 2026")
                h_theme = st.text_input("Theme / Track", placeholder="e.g. AI Agents & Developer Tools")
                hc1, hc2 = st.columns(2)
                h_date = hc1.date_input("Deadline Date")
                h_time = hc2.time_input("Deadline Time", value=time(23, 59))
                h_status = st.selectbox("Status", ["Interested", "Registered", "Submitted"])
                h_notes = st.text_input("Project Idea / Notes")
                if st.form_submit_button("Save Hackathon", use_container_width=True, type="primary"):
                    if h_name.strip():
                        dl_str = f"{h_date.strftime('%Y-%m-%d')} {h_time.strftime('%H:%M')}"
                        engine.add_hackathon(
                            name=h_name.strip(),
                            theme=h_theme.strip() or "General Innovation",
                            deadline=dl_str,
                            status=h_status,
                            notes=h_notes.strip(),
                        )
                        _refresh_sidebar_memory()
                        st.toast(f"Hackathon '{h_name}' retained in memory!", icon="🚀")
                        st.rerun()
                    else:
                        st.error("Please enter a hackathon name.")

        for hack in hackathons:
            cd_text, cd_cls, is_urgent = _format_hackathon_countdown(hack["deadline"], hack["status"])
            status_cls = {
                "Interested": "badge-amber",
                "Registered": "badge-blue",
                "Submitted": "badge-green",
            }.get(hack["status"], "badge-slate")

            border_style = "border: 1.5px solid #ef4444;" if is_urgent else ""
            st.markdown(
                f"""
                <div class="card-box" style="{border_style}">
                  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:6px;">
                    <div>
                      <strong style="font-size:1.02rem;">{html_lib.escape(hack['name'])}</strong><br/>
                      <span style="font-size:0.85rem; opacity:0.82;">Theme: {html_lib.escape(hack['theme'])}</span>
                    </div>
                    <div>
                      <span class="badge {cd_cls}">{html_lib.escape(cd_text)}</span>
                      <span class="badge {status_cls}">{html_lib.escape(hack['status'])}</span>
                    </div>
                  </div>
                  <div style="font-size:0.85rem; margin-top:6px;">
                    ⏰ Deadline: <code>{html_lib.escape(hack['deadline'])}</code><br/>
                    📝 {html_lib.escape(hack.get('notes', '') or 'No notes yet.')}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            hb1, hb2, hb3 = st.columns([1.2, 1.2, 0.7])
            if hack["status"] == "Interested":
                if hb1.button(
                    "✅ Mark Registered",
                    key=f"reg_{hack['id']}",
                    use_container_width=True,
                    type="primary",
                ):
                    engine.update_hackathon_status(hack["id"], "Registered")
                    _refresh_sidebar_memory()
                    st.toast(f"Marked Registered for {hack['name']} & retained!", icon="✅")
                    st.rerun()
            else:
                hb1.button(
                    f"Status: {hack['status']}",
                    key=f"reg_disabled_{hack['id']}",
                    use_container_width=True,
                    disabled=True,
                )

            if hack["status"] != "Submitted":
                if hb2.button(
                    "🏁 Mark Submitted",
                    key=f"sub_{hack['id']}",
                    use_container_width=True,
                ):
                    engine.update_hackathon_status(hack["id"], "Submitted")
                    _refresh_sidebar_memory()
                    st.toast(f"Hackathon submission retained in Hindsight!", icon="🏁")
                    st.rerun()
            if hb3.button("🗑️", key=f"del_hack_{hack['id']}", use_container_width=True, help="Remove hackathon"):
                engine.delete_hackathon(hack["id"])
                _refresh_sidebar_memory()
                st.rerun()

    # --- External Course Portal ---
    with col_course:
        st.subheader("🎓 External Course Portal")
        st.caption("Completed courses automatically retain verified skills & certifications into Hindsight for your Resume.")

        with st.expander("➕ Enroll / Add External Course"):
            with st.form("add_course_form", clear_on_submit=True):
                cc1, cc2 = st.columns([1, 2])
                c_plat = cc1.selectbox(
                    "Platform",
                    ["Coursera", "NPTEL", "AWS Skill Builder", "Infosys Springboard", "edX", "Udemy", "Other"],
                )
                c_name = cc2.text_input("Course Name", placeholder="e.g. Generative AI with LLMs")
                cm1, cm2 = st.columns(2)
                c_total = cm1.number_input("Total Modules", min_value=1, max_value=100, value=8)
                c_done = cm2.number_input("Completed Modules", min_value=0, max_value=100, value=0)
                c_link = st.text_input("Verification / Notes Link", placeholder="https://...")
                c_skills = st.text_input("Verified Skills (comma-separated)", placeholder="LLMs, LoRA, RLHF")
                if st.form_submit_button("Add Course", use_container_width=True, type="primary"):
                    if c_name.strip():
                        engine.add_course(
                            platform=c_plat,
                            name=c_name.strip(),
                            total_modules=int(c_total),
                            completed_modules=int(c_done),
                            verification_link=c_link.strip() or "Verified in ScholarOS",
                            skills_learned=[s.strip() for s in c_skills.split(",") if s.strip()],
                        )
                        _refresh_sidebar_memory()
                        st.toast(f"Course '{c_name}' added & retained!", icon="🎓")
                        st.rerun()
                    else:
                        st.error("Please enter a course name.")

        for course in courses:
            total = max(1, int(course.get("total_modules", 1)))
            done = min(total, int(course.get("completed_modules", 0)))
            pct = done / total
            is_complete = bool(course.get("completed"))
            c_badge = "badge-green" if is_complete else "badge-blue"
            c_status = "Verified Complete" if is_complete else f"{done}/{total} Modules"

            skills_str = ", ".join(course.get("skills_learned", []))
            link_str = course.get("verification_link", "")

            st.markdown(
                f"""
                <div class="card-box">
                  <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:6px;">
                    <div>
                      <span class="badge badge-slate">{html_lib.escape(course['platform'])}</span>
                      <strong>{html_lib.escape(course['name'])}</strong>
                    </div>
                    <span class="badge {c_badge}">{html_lib.escape(c_status)}</span>
                  </div>
                  <div style="font-size:0.84rem; margin-top:6px;">
                    🛠️ Skills: {html_lib.escape(skills_str or 'General')} <br/>
                    🔗 Verification/Notes: <a href="{html_lib.escape(link_str or '#')}" target="_blank">{html_lib.escape(link_str or 'N/A')}</a>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.progress(pct)

            if not is_complete:
                cb1, cb2, cb3 = st.columns([1.2, 1.3, 0.6])
                if cb1.button("➕ +1 Module Completed", key=f"inc_{course['id']}", use_container_width=True):
                    engine.increment_course_module(course["id"])
                    _refresh_sidebar_memory()
                    st.toast("Module progress retained in Hindsight!", icon="📈")
                    st.rerun()
                if cb2.button(
                    "🏅 Mark Course Completed",
                    key=f"done_{course['id']}",
                    use_container_width=True,
                    type="primary",
                ):
                    engine.mark_course_completed(course["id"])
                    _refresh_sidebar_memory()
                    st.toast(
                        f"Certification '{course['name']}' & skills retained in Hindsight for Resume Builder!",
                        icon="🏅",
                    )
                    st.rerun()
                if cb3.button("🗑️", key=f"del_course_{course['id']}", use_container_width=True, help="Remove course"):
                    engine.delete_course(course["id"])
                    _refresh_sidebar_memory()
                    st.rerun()
            else:
                if st.button("🗑️ Remove Course", key=f"del_course_done_{course['id']}", use_container_width=True):
                    engine.delete_course(course["id"])
                    _refresh_sidebar_memory()
                    st.rerun()


# ===========================================================================
# TAB 3: Smart Study & Sleep Planner
# ===========================================================================
with tab3:
    st.subheader("🧠 Sleep-Aware Study Planner")
    st.caption(
        "Queries Hindsight `recall()` and `reflect()` for exams, incomplete course modules, "
        "hackathon deadlines, and study habits — while strictly protecting your sleep window."
    )

    readiness = engine.compute_readiness_metrics()
    r1, r2, r3 = st.columns(3)
    r1.metric("🔥 Deadline Pressure", f"{readiness['pressure_score']}/100", f"{readiness['upcoming_exams']} exams · {readiness['active_hackathons']} active hacks")
    r2.metric("🛡️ Sleep Health", readiness["sleep_status"], f"{readiness['sleep_hours']} hrs protected")
    r3.metric("📈 Course Mastery", f"{readiness['course_completion_pct']}%", "Modules completed")

    sp1, sp2 = st.columns([1.0, 1.4], gap="large")

    with sp1:
        st.markdown("#### Sleep & Focus Settings")
        target_sleep = st.slider(
            "Target Daily Sleep (hours)",
            min_value=5.0,
            max_value=10.0,
            value=float(sleep_prefs.get("target_sleep_hours", 7.5)),
            step=0.5,
        )
        try:
            default_bed = datetime.strptime(
                sleep_prefs.get("preferred_bedtime", "23:00"), "%H:%M"
            ).time()
        except ValueError:
            default_bed = time(23, 0)

        bedtime_val = st.time_input("Preferred Bedtime", value=default_bed)
        college_win = st.text_input(
            "College / Class Hours",
            value=sleep_prefs.get("college_window", "09:00 - 16:00"),
        )
        focus_goal = st.text_area(
            "Today's Primary Focus Goal",
            value=sleep_prefs.get(
                "daily_focus_goal",
                "Complete NPTEL Deep Learning Module 10 & prep Hindsight Hackathon",
            ),
            height=80,
        )

        if st.button(
            "✨ Generate Sleep-Aware Study Schedule",
            use_container_width=True,
            type="primary",
        ):
            with st.spinner("Recalling & reflecting on Hindsight memories..."):
                result = engine.generate_study_schedule(
                    sleep_hours=target_sleep,
                    bedtime_str=bedtime_val.strftime("%H:%M"),
                    daily_focus_goal=focus_goal.strip() or "Balanced exam & project prep",
                    college_window=college_win.strip() or "09:00 - 16:00",
                )
                st.session_state.last_study_result = result
                _refresh_sidebar_memory()
                st.toast("Sleep-aware schedule generated!", icon="📅")

    with sp2:
        st.markdown("#### Your Personalized Daily Schedule")
        schedule_result = st.session_state.get("last_study_result")
        saved_sched = engine.data.get("last_schedule")

        if schedule_result:
            st.caption(
                f"Engine: `{schedule_result['provider']}` | Wake-up target: `{schedule_result['wake_time']}` | "
                f"Recall: `{schedule_result['recalled']['source']}`"
            )
            llm_err = get_last_llm_error()
            if schedule_result["provider"] == "fallback" and llm_err:
                st.caption(f"⚠️ LLM fallback reason: `{llm_err}`")
            st.markdown(schedule_result["markdown"])
            ics_data = engine.schedule_to_ics(schedule_result["markdown"])
            st.download_button(
                "📅 Export Study Blocks & Deadlines (.ics Calendar)",
                data=ics_data,
                file_name="scholaros_study_schedule.ics",
                mime="text/calendar",
                use_container_width=True,
            )
            with st.expander("🔍 Hindsight Context Used (`recall` + `reflect`)"):
                st.markdown("**Reflect Synthesis:**")
                st.write(schedule_result["reflected"].get("text", ""))
                st.markdown("**Recalled Memory Facts:**")
                for f in schedule_result["recalled"].get("facts", []):
                    st.write(f"- **[{f['type']}]** {f['text']}")
        elif saved_sched:
            st.caption(
                f"Last generated `{saved_sched.get('generated_at')}` via `{saved_sched.get('provider')}`"
            )
            st.markdown(saved_sched.get("markdown", ""))
            ics_data = engine.schedule_to_ics(saved_sched.get("markdown", ""))
            st.download_button(
                "📅 Export Study Blocks & Deadlines (.ics Calendar)",
                data=ics_data,
                file_name="scholaros_study_schedule.ics",
                mime="text/calendar",
                use_container_width=True,
            )
        else:
            st.info(
                "Adjust your sleep hours, bedtime, and focus goal on the left, then click "
                "**Generate Sleep-Aware Study Schedule**."
            )

    st.divider()
    st.subheader("⏱️ Live Study Session Countdown Timer & Audio Alarm")
    st.caption(
        "Runs directly in your browser using the HTML5 Web Audio API — plays a gentle multi-note chime "
        "when your study block finishes without requiring OS permissions. Try `10s Demo` to test immediately!"
    )

    TIMER_HTML = """
    <!DOCTYPE html>
    <html>
    <head>
      <style>
        * { box-sizing: border-box; font-family: 'Segoe UI', -apple-system, sans-serif; }
        body { margin: 0; padding: 4px; background: transparent; }
        .timer-shell {
          background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 100%);
          color: #f8fafc;
          border-radius: 14px;
          padding: 20px 24px;
          border: 1px solid #334155;
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 18px;
          transition: box-shadow 0.3s ease;
        }
        .timer-shell.ringing {
          border-color: #22c55e;
          box-shadow: 0 0 28px rgba(34, 197, 94, 0.55);
          animation: pulse 1s infinite alternate;
        }
        @keyframes pulse {
          from { transform: scale(1); }
          to { transform: scale(1.01); }
        }
        .clock-block { min-width: 210px; }
        .clock-label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #94a3b8; }
        .clock-time { font-size: 48px; font-weight: 800; letter-spacing: 0.04em; margin: 2px 0; font-variant-numeric: tabular-nums; }
        .status-text { font-size: 13px; color: #a5b4fc; min-height: 18px; }
        .controls { display: flex; flex-direction: column; gap: 10px; flex: 1; min-width: 280px; }
        .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
        button {
          border: none;
          border-radius: 8px;
          padding: 8px 14px;
          font-size: 13px;
          font-weight: 600;
          cursor: pointer;
          transition: opacity 0.15s ease, transform 0.1s ease;
        }
        button:active { transform: scale(0.97); }
        .btn-preset { background: #334155; color: #e2e8f0; }
        .btn-preset:hover { background: #475569; }
        .btn-start { background: #4f46e5; color: #ffffff; }
        .btn-pause { background: #f59e0b; color: #0f172a; }
        .btn-reset { background: #475569; color: #ffffff; }
        .btn-chime { background: #10b981; color: #062e22; }
        input[type="number"] {
          width: 64px;
          padding: 6px 8px;
          border-radius: 6px;
          border: 1px solid #475569;
          background: #1e293b;
          color: #f8fafc;
          font-size: 13px;
        }
        label { font-size: 12px; color: #cbd5e1; }
      </style>
    </head>
    <body>
      <div class="timer-shell" id="shell">
        <div class="clock-block">
          <div class="clock-label">Focus Block Countdown</div>
          <div class="clock-time" id="display">25:00</div>
          <div class="status-text" id="status">Ready — select a preset or custom time</div>
        </div>
        <div class="controls">
          <div class="row">
            <button class="btn-preset" onclick="setTimer(25, 0, '25m Pomodoro')">25m Pomodoro</button>
            <button class="btn-preset" onclick="setTimer(50, 0, '50m Deep Work')">50m Deep Work</button>
            <button class="btn-preset" onclick="setTimer(15, 0, '15m Break')">15m Break</button>
            <button class="btn-preset" onclick="setTimer(0, 10, '10s Demo Test')">10s Demo Test</button>
          </div>
          <div class="row">
            <label>Min <input type="number" id="customMin" value="25" min="0" max="180" /></label>
            <label>Sec <input type="number" id="customSec" value="0" min="0" max="59" /></label>
            <button class="btn-preset" onclick="applyCustom()">Set Custom</button>
          </div>
          <div class="row">
            <button class="btn-start" onclick="startTimer()">▶ Start</button>
            <button class="btn-pause" onclick="pauseTimer()">⏸ Pause</button>
            <button class="btn-reset" onclick="resetTimer()">↺ Reset</button>
            <button class="btn-chime" onclick="playChime()">🔔 Test Audio Chime</button>
          </div>
        </div>
      </div>

      <script>
        let initialSeconds = 25 * 60;
        let remainingSeconds = initialSeconds;
        let intervalId = null;
        let audioCtx = null;

        function ensureAudio() {
          const AudioContextClass = window.AudioContext || window.webkitAudioContext;
          if (!audioCtx && AudioContextClass) {
            audioCtx = new AudioContextClass();
          }
          if (audioCtx && audioCtx.state === 'suspended') {
            audioCtx.resume();
          }
        }

        function playTone(freq, startOffset, duration) {
          if (!audioCtx) return;
          const osc = audioCtx.createOscillator();
          const gain = audioCtx.createGain();
          osc.type = 'sine';
          osc.frequency.setValueAtTime(freq, audioCtx.currentTime + startOffset);
          gain.gain.setValueAtTime(0.001, audioCtx.currentTime + startOffset);
          gain.gain.exponentialRampToValueAtTime(0.28, audioCtx.currentTime + startOffset + 0.03);
          gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + startOffset + duration);
          osc.connect(gain);
          gain.connect(audioCtx.destination);
          osc.start(audioCtx.currentTime + startOffset);
          osc.stop(audioCtx.currentTime + startOffset + duration);
        }

        function playChime() {
          ensureAudio();
          // Pleasant C5-E5-G5-C6 ascending chime repeated twice
          const notes = [523.25, 659.25, 783.99, 1046.5];
          for (let repeat = 0; repeat < 2; repeat++) {
            const base = repeat * 1.1;
            notes.forEach((freq, idx) => {
              playTone(freq, base + idx * 0.18, 0.55);
            });
          }
        }

        function render() {
          const mins = Math.floor(remainingSeconds / 60);
          const secs = remainingSeconds % 60;
          document.getElementById('display').textContent =
            String(mins).padStart(2, '0') + ':' + String(secs).padStart(2, '0');
        }

        function setTimer(mins, secs, label) {
          pauseTimer();
          document.getElementById('shell').classList.remove('ringing');
          initialSeconds = Math.max(1, mins * 60 + secs);
          remainingSeconds = initialSeconds;
          document.getElementById('customMin').value = mins;
          document.getElementById('customSec').value = secs;
          document.getElementById('status').textContent = 'Loaded: ' + label;
          render();
        }

        function applyCustom() {
          const m = Math.max(0, parseInt(document.getElementById('customMin').value || '0', 10));
          const s = Math.max(0, Math.min(59, parseInt(document.getElementById('customSec').value || '0', 10)));
          setTimer(m, s, 'Custom (' + m + 'm ' + s + 's)');
        }

        function startTimer() {
          ensureAudio();
          if (intervalId !== null) return;
          if (remainingSeconds <= 0) remainingSeconds = initialSeconds;
          document.getElementById('shell').classList.remove('ringing');
          document.getElementById('status').textContent = 'Focus session active... stay locked in!';
          intervalId = setInterval(() => {
            remainingSeconds -= 1;
            render();
            if (remainingSeconds <= 0) {
              clearInterval(intervalId);
              intervalId = null;
              document.getElementById('shell').classList.add('ringing');
              document.getElementById('status').textContent = '🔔 Study Block Complete! Time for a break or sleep check.';
              playChime();
            }
          }, 1000);
        }

        function pauseTimer() {
          if (intervalId !== null) {
            clearInterval(intervalId);
            intervalId = null;
            document.getElementById('status').textContent = 'Paused';
          }
        }

        function resetTimer() {
          pauseTimer();
          document.getElementById('shell').classList.remove('ringing');
          remainingSeconds = initialSeconds;
          document.getElementById('status').textContent = 'Reset — ready when you are';
          render();
        }

        render();
      </script>
    </body>
    </html>
    """
    components.html(TIMER_HTML, height=205)


# ===========================================================================
# TAB 4: Auto-Resume & CV Builder
# ===========================================================================
with tab4:
    st.subheader("📄 Auto-Resume & Master CV Builder")
    st.caption(
        "Pulls all verified courses, hackathons, skills, and academic milestones directly from "
        "Hindsight Memory (`recall()` + `reflect()`)."
    )

    # Live Memory Inventory Pill Summary
    st.markdown(
        f"""
        <div style="margin-bottom: 12px;">
          <span class="badge badge-green">🏅 {len(completed_courses)} Verified Courses</span>
          <span class="badge badge-blue">🚀 {len(hackathons)} Hackathons</span>
          <span class="badge badge-slate">🛠️ {len(profile.get('skills', []))} Skills</span>
          <span class="badge badge-amber">📚 {len(exams)} Academic Milestones</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    mode = st.radio(
        "Export Mode",
        ["Master CV Dump", "Company-Tailored Resume"],
        horizontal=True,
    )

    target_company = ""
    target_role = ""
    target_jd = ""
    if mode == "Company-Tailored Resume":
        rc1, rc2 = st.columns(2)
        target_company = rc1.text_input("Target Company Name", value="Microsoft")
        target_role = rc2.text_input("Target Job Role", value="Software Engineer Intern")
        target_jd = st.text_area(
            "Paste Job Description (Optional — unlocks live ATS Match % & Skill Gap Closure)",
            placeholder="Paste requirements e.g. Python, FastAPI, PyTorch, Docker, System Design, AWS...",
            height=95,
        )

    if st.button(f"⚡ Generate {mode} from Hindsight Memory", type="primary", use_container_width=True):
        with st.spinner("Recalling achievements from Hindsight Memory & tailoring document..."):
            if mode == "Master CV Dump":
                st.session_state.generated_resume = generate_master_cv(engine)
            else:
                st.session_state.generated_resume = generate_tailored_resume(
                    engine,
                    target_company=target_company,
                    target_role=target_role,
                    job_description=target_jd,
                )
                _refresh_sidebar_memory()
            st.toast(f"{mode} ready!", icon="📄")

    gen_doc = st.session_state.generated_resume
    if gen_doc:
        st.divider()
        ats_fit = gen_doc.get("ats_fit")
        if ats_fit:
            ac1, ac2 = st.columns([1, 2.2])
            ac1.metric("🎯 ATS Keyword Match", f"{ats_fit['match_score']}%")
            ac1.progress(min(1.0, max(0.0, ats_fit["match_score"] / 100.0)))
            with ac2:
                matched_str = ", ".join(ats_fit.get("matched_keywords", [])) or "General stack"
                missing_str = ", ".join(ats_fit.get("missing_keywords", [])) or "None"
                st.markdown(f"**Matched Keywords:** `{matched_str}`")
                st.markdown(f"**Skill Gaps:** `{missing_str}`")
                for rec in ats_fit.get("recommendations", []):
                    st.caption(f"💡 {rec}")

        doc_md = gen_doc["markdown"]
        doc_title = f"{profile.get('name', 'Student')} - {gen_doc['mode']}"
        doc_html = markdown_to_printable_html(doc_md, title=doc_title)
        doc_pdf = markdown_to_pdf_bytes(doc_md, title=doc_title)

        dl1, dl2, dl3, dl4 = st.columns([1, 1, 1, 1.3])
        safe_slug = (
            f"{profile.get('name', 'student').lower().replace(' ', '_')}_"
            f"{'master_cv' if 'Master' in gen_doc['mode'] else 'tailored_resume'}"
        )
        dl1.download_button(
            label="📑 Download PDF (.pdf)",
            data=doc_pdf,
            file_name=f"{safe_slug}.pdf",
            mime="application/pdf",
            use_container_width=True,
            type="primary",
        )
        dl2.download_button(
            label="⬇️ Markdown (.md)",
            data=doc_md,
            file_name=f"{safe_slug}.md",
            mime="text/markdown",
            use_container_width=True,
        )
        dl3.download_button(
            label="🖨️ HTML Print View",
            data=doc_html,
            file_name=f"{safe_slug}.html",
            mime="text/html",
            use_container_width=True,
        )
        dl4.caption(
            f"Mode: **{gen_doc['mode']}** | Provider: `{gen_doc['provider']}` | "
            f"Generated: `{gen_doc['generated_at']}`"
        )

        prev_tab_md, prev_tab_print = st.tabs(["📝 Live Markdown Preview", "🖨️ Print-Ready HTML Preview"])
        with prev_tab_md:
            st.markdown(doc_md)
        with prev_tab_print:
            components.html(doc_html, height=680, scrolling=True)

        with st.expander("🧠 Inspect Hindsight Memories Used for This Resume"):
            st.markdown("**`reflect()` Synthesis:**")
            st.write(gen_doc["reflected"].get("text", ""))
            st.markdown("**`recall()` Retrieved Facts:**")
            for f in gen_doc["recalled"].get("facts", []):
                st.write(f"- **[{f['type']}]** {f['text']}")
    else:
        st.info("Choose **Master CV Dump** or **Company-Tailored Resume** above and click Generate.")


# ===========================================================================
# TAB 5: Band.ai Agent Hub (https://app.band.ai)
# ===========================================================================
with tab5:
    st.subheader("🤝 Band.ai Multi-Agent Collaboration Hub")
    st.caption(
        "Connect ScholarOS to **Band.ai** (`https://app.band.ai`) rooms using your Agent or User API key (`BAND_API_KEY`). "
        "Sync room context into Hindsight Memory or broadcast study schedules and hackathon alerts to collaborators."
    )

    with st.expander("🔑 Band.ai Connection Settings", expanded=not band_client.is_configured):
        bc1, bc2 = st.columns([2.2, 1])
        key_input = bc1.text_input(
            "Band.ai API Key (leave blank to use BAND_API_KEY from .env)",
            value=st.session_state.band_api_key_override,
            type="password",
            placeholder="Paste key from https://app.band.ai/settings/api-keys or /agents",
        )
        if bc2.button("🔌 Connect & Test Band.ai", use_container_width=True, type="primary"):
            st.session_state.band_api_key_override = key_input.strip()
            test_client = BandAIClient(api_key=st.session_state.band_api_key_override or None)
            res = test_client.check_connection()
            st.session_state.band_conn_status = res
            if res.get("ok"):
                chats_res = test_client.list_chats()
                if chats_res.get("ok"):
                    st.session_state.band_chats = chats_res.get("chats", [])
                st.toast(f"Connected to Band.ai ({res.get('scope')} API)!", icon="🤝")
                st.rerun()
            else:
                st.error(res.get("error", "Could not connect to Band.ai."))

        conn_status = st.session_state.get("band_conn_status")
        if conn_status and conn_status.get("ok"):
            st.success(
                f"Connected to `{band_client.base_url}` using **{conn_status.get('scope', '').upper()}** API key."
            )
        elif band_client.is_configured:
            st.info(f"`BAND_API_KEY` detected for `{band_client.base_url}`. Click **Connect & Test Band.ai** to verify.")
        else:
            st.caption(
                "Add `BAND_API_KEY=...` in `.env` (or paste above) from `https://app.band.ai/settings/api-keys` or `https://app.band.ai/agents`."
            )
        st.caption(
            "🤖 **Remote Agent Listener:** Run `python band_agent_worker.py` in a second terminal so `@SolveOS` automatically replies inside Band.ai rooms."
        )

    b_left, b_right = st.columns([1.15, 1.0], gap="large")

    with b_left:
        st.markdown("#### 💬 Band.ai Chat Rooms & Memory Sync")
        rc_btn1, rc_btn2 = st.columns(2)
        if rc_btn1.button("🔄 Refresh Rooms", use_container_width=True):
            chats_res = band_client.list_chats()
            if chats_res.get("ok"):
                st.session_state.band_chats = chats_res.get("chats", [])
                st.toast(f"Loaded {len(st.session_state.band_chats)} Band.ai rooms.", icon="💬")
            else:
                st.warning(chats_res.get("error", "Could not load rooms."))

        chats_list = st.session_state.get("band_chats", [])
        room_options = {
            f"{c.get('name') or c.get('title') or 'Room'} ({c.get('id')})": str(c.get("id"))
            for c in chats_list
            if c.get("id")
        }
        selected_room_id = ""
        if room_options:
            chosen_label = st.selectbox("Select Band.ai Room", list(room_options.keys()))
            selected_room_id = room_options[chosen_label]

        manual_room_id = st.text_input(
            "Or enter Chat Room ID directly",
            value=selected_room_id or band_client.default_chat_id,
            placeholder="chat_... / UUID",
        )
        active_chat_id = manual_room_id.strip()

        if rc_btn2.button("📥 Fetch Messages", use_container_width=True):
            msg_res = band_client.get_messages(active_chat_id, limit=15)
            if msg_res.get("ok"):
                st.session_state.band_messages = msg_res.get("messages", [])
                st.toast(f"Fetched {len(st.session_state.band_messages)} messages!", icon="📥")
            else:
                st.warning(msg_res.get("error", "Could not fetch messages."))

        msgs = st.session_state.get("band_messages", [])
        if msgs:
            for m in msgs[-10:]:
                sender = m.get("sender_name") or m.get("author") or m.get("sender_id") or "Participant"
                body = m.get("text") or m.get("content") or str(m)
                st.markdown(
                    f"<div class='card-box'><strong>{html_lib.escape(str(sender))}</strong><br/>"
                    f"{html_lib.escape(str(body))}</div>",
                    unsafe_allow_html=True,
                )
            if st.button("🧠 Retain Room Messages into Hindsight Memory", use_container_width=True):
                summary_lines = [
                    f"{m.get('sender_name') or m.get('author') or 'Member'}: {m.get('text') or m.get('content') or ''}"
                    for m in msgs[-6:]
                ]
                engine.retain(
                    f"Band.ai Room ({active_chat_id}) Collaboration Context:\n" + "\n".join(summary_lines),
                    category="band_ai",
                )
                _refresh_sidebar_memory()
                st.toast("Band.ai room context retained in Hindsight!", icon="🧠")
                st.rerun()
        else:
            st.info("Connect your Band.ai key and click **Refresh Rooms** or enter a Chat Room ID to inspect messages.")

    with b_right:
        st.markdown("#### 📤 Broadcast ScholarOS Updates to Band.ai")
        st.caption("Share your live study schedule, urgent deadlines, or portfolio snapshot with teammates & agents.")

        p1, p2 = st.columns(2)
        if p1.button("📅 Share Study Schedule", use_container_width=True):
            sched = st.session_state.get("last_study_result") or engine.data.get("last_schedule")
            if sched and sched.get("markdown"):
                payload = f"📅 **ScholarOS Sleep-Aware Study Plan ({profile.get('name', 'Student')}):**\n{sched['markdown'][:1500]}"
                send_res = band_client.send_message(active_chat_id, payload)
                if send_res.get("ok"):
                    st.toast("Study schedule shared to Band.ai room!", icon="📅")
                else:
                    st.error(send_res.get("error", "Send failed."))
            else:
                st.warning("Generate a study schedule in Tab 3 first.")

        if p2.button("🚨 Share Urgent Deadlines", use_container_width=True):
            readiness_info = engine.compute_readiness_metrics()
            urgent_names = [h["name"] for h in urgent_hackathons] or [h["name"] for h in active_hackathons[:2]]
            exam_names = [f"{e['subject']} ({e['due_date']})" for e in upcoming_exams[:2]]
            alert_msg = (
                f"🚀 **ScholarOS Readiness Update ({profile.get('name', 'Student')}):**\n"
                f"- Deadline Pressure: {readiness_info['pressure_score']}/100 | Sleep Target: {readiness_info['sleep_hours']}h\n"
                f"- Active Hackathons: {', '.join(urgent_names) or 'None'}\n"
                f"- Next Exams: {', '.join(exam_names) or 'None'}"
            )
            send_res = band_client.send_message(active_chat_id, alert_msg)
            if send_res.get("ok"):
                st.toast("Deadline alert posted to Band.ai room!", icon="🚨")
            else:
                st.error(send_res.get("error", "Send failed."))

        custom_band_msg = st.text_area(
            "Message to Band.ai Room",
            placeholder="Ask collaborator agents in the room to review your Hack With Hyderabad 4.0 pitch or study plan...",
            height=130,
        )
        if st.button("📨 Send Message to Band.ai Room", use_container_width=True, type="primary"):
            send_res = band_client.send_message(active_chat_id, custom_band_msg)
            if send_res.get("ok"):
                engine.retain(
                    f"Sent update to Band.ai room {active_chat_id}: {custom_band_msg[:200]}",
                    category="band_ai",
                )
                _refresh_sidebar_memory()
                st.toast("Message sent to Band.ai room!", icon="✅")
            else:
                st.error(send_res.get("error", "Failed to send message."))
