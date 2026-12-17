"""ScholarOS Auto-Resume & Master CV Generator.

Pulls student portfolio data, verified courses, hackathons, and academic
milestones from Hindsight Memory (`recall` + `reflect`), generates either a
comprehensive Master CV or a Company-Tailored Resume, and exports Markdown
and print-ready HTML/PDF documents.
"""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any

from memory_engine import ScholarMemoryEngine, call_llm


def _collect_memory_context(engine: ScholarMemoryEngine, query: str) -> dict[str, Any]:
    recalled = engine.recall(query, limit=20)
    reflected = engine.reflect(
        f"Summarize the student's strongest verified skills, completed certifications, "
        f"hackathon outcomes, and academic standing relevant to: {query}"
    )
    return {
        "recalled": recalled,
        "reflected": reflected,
        "profile": engine.data.get("profile", {}),
        "courses": engine.data.get("courses", []),
        "hackathons": engine.data.get("hackathons", []),
        "exams": engine.data.get("exams", []),
    }


def _format_raw_facts_for_prompt(ctx: dict[str, Any]) -> str:
    p = ctx["profile"]
    lines = [
        "=== STUDENT PROFILE ===",
        f"Name: {p.get('name', '')}",
        f"Degree: {p.get('degree', '')}",
        f"College: {p.get('college', '')} (Graduation: {p.get('graduation_year', '')}, GPA: {p.get('gpa', '')})",
        f"Email: {p.get('email', '')} | GitHub: {p.get('github', '')} | LinkedIn: {p.get('linkedin', '')}",
        f"Skills: {', '.join(p.get('skills', []))}",
        f"Target Roles: {', '.join(p.get('target_roles', []))}",
        f"Projects:\n{p.get('projects_summary', '')}",
        "",
        "=== EXTERNAL COURSES & CERTIFICATIONS ===",
    ]
    for c in ctx["courses"]:
        status = "COMPLETED (Verified)" if c.get("completed") else f"In Progress ({c.get('completed_modules')}/{c.get('total_modules')} modules)"
        lines.append(
            f"- {c['name']} | Platform: {c['platform']} | Status: {status} | "
            f"Skills: {', '.join(c.get('skills_learned', []))} | Link: {c.get('verification_link', '')}"
        )

    lines.append("\n=== HACKATHONS ===")
    for h in ctx["hackathons"]:
        lines.append(
            f"- {h['name']} | Theme: {h['theme']} | Status: {h['status']} | "
            f"Deadline: {h['deadline']} | Notes: {h.get('notes', '')}"
        )

    lines.append("\n=== ACADEMIC MILESTONES ===")
    for e in ctx["exams"]:
        state = "Completed" if e.get("completed") else f"Upcoming ({e.get('due_date')})"
        lines.append(f"- {e['subject']} [{state}] - {e.get('notes', '')}")

    lines.append("\n=== HINDSIGHT RECALLED MEMORIES ===")
    for f in ctx["recalled"].get("facts", []):
        lines.append(f"- [{f.get('type', 'fact')}] {f.get('text', '')}")

    lines.append("\n=== HINDSIGHT REFLECT SYNTHESIS ===")
    lines.append(ctx["reflected"].get("text", ""))
    return "\n".join(lines)


def generate_master_cv(engine: ScholarMemoryEngine) -> dict[str, Any]:
    """Generate a comprehensive Master CV containing every stored achievement."""
    ctx = _collect_memory_context(
        engine,
        "all completed courses certifications hackathons projects skills academic milestones",
    )
    raw_context = _format_raw_facts_for_prompt(ctx)

    prompt = (
        "Generate a comprehensive **Master CV** in clean, ATS-friendly Markdown using ALL details below. "
        "Do NOT omit any completed course, in-progress course, hackathon, project, or skill.\n\n"
        "Include these sections:\n"
        "1. Header (Name, Degree, Contact, GitHub, LinkedIn)\n"
        "2. Executive Summary\n"
        "3. Education & Academic Milestones\n"
        "4. Technical Skills (categorized cleanly)\n"
        "5. Projects (with impactful bullet points)\n"
        "6. Hackathons & Competitions (include all entries with status/outcomes)\n"
        "7. Verified Certifications & External Courses (include verification links & skills)\n\n"
        f"Student Data & Hindsight Memories:\n{raw_context}"
    )

    llm_md, provider = call_llm(
        prompt,
        system_prompt=(
            "You are an expert technical career coach. Only state facts present in the "
            "provided student record and Hindsight memories; do not invent metrics or employers."
        ),
    )

    if not llm_md:
        llm_md = _deterministic_master_cv(ctx)

    return {
        "mode": "Master CV Dump",
        "markdown": llm_md,
        "provider": provider,
        "recalled": ctx["recalled"],
        "reflected": ctx["reflected"],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


TECH_LEXICON = [
    "python", "java", "c++", "typescript", "javascript", "go", "rust", "sql",
    "pytorch", "tensorflow", "scikit-learn", "langchain", "rag", "llm", "genai",
    "fastapi", "django", "flask", "react", "next.js", "node.js", "docker",
    "kubernetes", "aws", "azure", "gcp", "redis", "postgresql", "mongodb",
    "microservices", "system design", "distributed systems", "rest api", "graphql",
    "ci/cd", "git", "linux", "machine learning", "deep learning", "nlp",
    "computer vision", "data structures", "algorithms", "oop", "testing",
]


def analyze_jd_fit(
    engine: ScholarMemoryEngine,
    job_description: str,
    target_company: str = "",
    target_role: str = "",
) -> dict[str, Any]:
    """Compute ATS keyword match % and skill-gap recommendations against a JD."""
    jd = (job_description or "").strip()
    p = engine.data.get("profile", {})
    courses = engine.data.get("courses", [])
    hackathons = engine.data.get("hackathons", [])

    student_corpus = " ".join([
        " ".join(p.get("skills", [])),
        p.get("projects_summary", ""),
        " ".join(
            f"{c.get('name', '')} {' '.join(c.get('skills_learned', []))}"
            for c in courses
        ),
        " ".join(
            f"{h.get('name', '')} {h.get('theme', '')} {h.get('notes', '')}"
            for h in hackathons
        ),
    ]).lower()

    if not jd:
        role_tokens = [
            tok for tok in re.findall(r"[a-z0-9+#./-]+", f"{target_company} {target_role}".lower())
            if len(tok) > 2
        ]
        matched = [sk for sk in p.get("skills", []) if sk.lower() in student_corpus]
        return {
            "has_jd": False,
            "match_score": min(95, 65 + len(role_tokens) * 5) if matched else 50,
            "matched_keywords": matched[:10],
            "missing_keywords": [],
            "recommendations": [
                "Paste a full Job Description to unlock exact ATS keyword gap analysis."
            ],
        }

    jd_lower = jd.lower()
    extracted: list[str] = []
    for term in TECH_LEXICON:
        if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", jd_lower):
            extracted.append(term)

    # Also catch capitalized multi-char tech tokens from JD (e.g., FAISS, Kafka, Spark)
    for cap_tok in re.findall(r"\b[A-Z][A-Za-z0-9+#.]{1,18}\b", jd):
        low = cap_tok.lower()
        if low not in extracted and low not in {
            "the", "and", "for", "with", "you", "will", "our", "are", "this", "that",
            "about", "role", "team", "work", "experience", "required", "preferred",
            "skills", "responsibilities", "qualifications", "company", "intern",
        }:
            if any(ch.isupper() for ch in cap_tok[1:]) or cap_tok.isupper() or "+" in cap_tok:
                extracted.append(low)

    if not extracted:
        extracted = [
            w for w in dict.fromkeys(re.findall(r"[a-z][a-z0-9+#.-]{2,}", jd_lower))
            if w not in {"and", "the", "with", "for", "you", "are", "will", "have", "that", "this"}
        ][:12]

    matched_kw = [kw for kw in extracted if kw in student_corpus]
    missing_kw = [kw for kw in extracted if kw not in student_corpus]
    score = round((len(matched_kw) / max(1, len(extracted))) * 100)

    recommendations: list[str] = []
    for c in courses:
        if not c.get("completed"):
            c_skills = " ".join(c.get("skills_learned", [])).lower()
            overlap = [kw for kw in missing_kw if kw in c_skills] or [
                kw for kw in extracted if kw in c_skills
            ]
            if overlap:
                rem = max(0, int(c.get("total_modules", 1)) - int(c.get("completed_modules", 0)))
                recommendations.append(
                    f"Finish **{c['name']}** ({c['platform']}, {rem} modules left) to verify: {', '.join(overlap)}"
                )
    if missing_kw and not recommendations:
        recommendations.append(
            f"Build or highlight a mini-project / hackathon sprint demonstrating: {', '.join(missing_kw[:5])}."
        )
    if not missing_kw:
        recommendations.append("Strong keyword coverage! Prioritize quantifying impact metrics on top 2 projects.")

    return {
        "has_jd": True,
        "match_score": score,
        "matched_keywords": matched_kw,
        "missing_keywords": missing_kw,
        "recommendations": recommendations,
    }


def generate_tailored_resume(
    engine: ScholarMemoryEngine,
    target_company: str,
    target_role: str,
    job_description: str = "",
) -> dict[str, Any]:
    """Generate a focused 1-page Company-Tailored Resume from Hindsight memories."""
    company = target_company.strip() or "Target Tech Company"
    role = target_role.strip() or "Software Engineer Intern"
    jd = (job_description or "").strip()

    ats_fit = analyze_jd_fit(engine, jd, company, role)
    query_terms = f"{company} {role} {' '.join(ats_fit['matched_keywords'][:8])} projects completed courses certifications hackathons"

    ctx = _collect_memory_context(engine, query_terms)
    raw_context = _format_raw_facts_for_prompt(ctx)

    jd_block = f"\n=== TARGET JOB DESCRIPTION ===\n{jd[:2500]}\n" if jd else ""
    prompt = (
        f"Create a sharp, 1-page **Company-Tailored Resume** in Markdown specifically for:\n"
        f"- **Target Company:** {company}\n"
        f"- **Target Role:** {role}\n\n"
        "Instructions:\n"
        "- Filter and prioritize ONLY the most relevant skills, completed certifications, projects, and hackathons for this role.\n"
        "- Naturally align wording with matched ATS keywords from the Job Description without fabricating experience.\n"
        "- Rewrite project and hackathon bullet points using strong action verbs tailored to the target role.\n"
        "- Keep it concise, high-impact, and strictly grounded in the provided Hindsight memories.\n"
        "- Include a 2-sentence Role Alignment Summary at the top.\n"
        f"{jd_block}\n"
        f"Student Data & Hindsight Memories:\n{raw_context}"
    )

    llm_md, provider = call_llm(
        prompt,
        system_prompt=(
            "You are a senior FAANG technical recruiter and resume writer. "
            "Tailor the resume strictly using verified facts from Hindsight memory."
        ),
    )

    if not llm_md:
        llm_md = _deterministic_tailored_resume(ctx, company, role, jd)

    engine.retain(
        f"Generated tailored resume for '{role}' at '{company}' (ATS match {ats_fit['match_score']}%) using Hindsight memories.",
        category="resume",
    )

    return {
        "mode": f"Tailored Resume ({company} - {role})",
        "markdown": llm_md,
        "provider": provider,
        "recalled": ctx["recalled"],
        "reflected": ctx["reflected"],
        "ats_fit": ats_fit,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def _deterministic_master_cv(ctx: dict[str, Any]) -> str:
    p = ctx["profile"]
    completed_courses = [c for c in ctx["courses"] if c.get("completed")]
    ongoing_courses = [c for c in ctx["courses"] if not c.get("completed")]

    md = [
        f"# {p.get('name', 'Student Name')}",
        f"**{p.get('degree', '')}** | {p.get('college', '')}  ",
        f"Email: {p.get('email', '')} | GitHub: {p.get('github', '')} | LinkedIn: {p.get('linkedin', '')}",
        "",
        "## Executive Summary",
        (
            f"Computer Science undergraduate (Class of {p.get('graduation_year', '')}, GPA {p.get('gpa', '')}) "
            f"targeting {', '.join(p.get('target_roles', ['Software Engineering']))}. "
            f"Verified track record across {len(completed_courses)} completed external certifications and "
            f"{len(ctx['hackathons'])} hackathon initiatives tracked in ScholarOS Hindsight Memory."
        ),
        "",
        "## Education & Academic Milestones",
        f"- **{p.get('college', '')}** — {p.get('degree', '')} (Expected {p.get('graduation_year', '')}) | GPA: **{p.get('gpa', '')}**",
    ]
    for e in ctx["exams"]:
        status = "Completed" if e.get("completed") else f"Scheduled: {e.get('due_date', '')}"
        md.append(f"- Academic Coursework Milestone: **{e['subject']}** ({status}) — {e.get('notes', '')}")

    md.extend(
        [
            "",
            "## Technical Skills",
            f"- **Core Stack & Tools:** {', '.join(p.get('skills', []))}",
            "",
            "## Projects",
        ]
    )
    for line in (p.get("projects_summary") or "").splitlines():
        if line.strip():
            md.append(f"- {line.strip().lstrip('0123456789. ')}")

    md.extend(["", "## Hackathons & Competitions"])
    for h in ctx["hackathons"]:
        md.append(
            f"- **{h['name']}** (*{h['theme']}*) — Status: **{h['status']}** | {h.get('notes', '')}"
        )

    md.extend(["", "## Verified Certifications & External Courses"])
    for c in completed_courses:
        md.append(
            f"- **[Verified] {c['name']}** ({c['platform']}) — Skills: {', '.join(c.get('skills_learned', []))} | "
            f"[Verify]({c.get('verification_link', '#')})"
        )
    if ongoing_courses:
        md.append("")
        md.append("### In-Progress Coursework")
        for c in ongoing_courses:
            md.append(
                f"- **{c['name']}** ({c['platform']}) — {c['completed_modules']}/{c['total_modules']} modules completed | "
                f"Focus: {', '.join(c.get('skills_learned', []))}"
            )

    return "\n".join(md)


def _deterministic_tailored_resume(
    ctx: dict[str, Any], company: str, role: str, job_description: str = ""
) -> str:
    p = ctx["profile"]
    keywords = set(re.findall(r"[a-z0-9]+", f"{company} {role} {job_description}".lower()))

    def _relevance(text: str) -> int:
        words = set(re.findall(r"[a-z0-9]+", text.lower()))
        return len(keywords & words)

    skills = sorted(
        p.get("skills", []),
        key=lambda s: _relevance(s),
        reverse=True,
    )
    completed_courses = sorted(
        [c for c in ctx["courses"] if c.get("completed")],
        key=lambda c: _relevance(f"{c['name']} {' '.join(c.get('skills_learned', []))}"),
        reverse=True,
    )
    hackathons = sorted(
        ctx["hackathons"],
        key=lambda h: (
            1 if h.get("status") == "Submitted" else 0,
            _relevance(f"{h['name']} {h['theme']} {h.get('notes', '')}"),
        ),
        reverse=True,
    )
    project_lines = [
        line.strip().lstrip("0123456789. ")
        for line in (p.get("projects_summary") or "").splitlines()
        if line.strip()
    ]
    project_lines.sort(key=_relevance, reverse=True)

    md = [
        f"# {p.get('name', 'Student Name')}",
        f"**Target Role:** {role} at **{company}**  ",
        f"{p.get('email', '')} | {p.get('github', '')} | {p.get('linkedin', '')}",
        "",
        "## Role Alignment Summary",
        (
            f"{p.get('degree', '')} candidate at {p.get('college', '')} (GPA {p.get('gpa', '')}) "
            f"applying for **{role}** at **{company}**. Brings hands-on execution in "
            f"{', '.join(skills[:5])}, backed by {len(completed_courses)} verified certifications and "
            f"competitive hackathon shipping experience."
        ),
        "",
        "## Relevant Technical Skills",
        f"- {', '.join(skills)}",
        "",
        "## Selected Projects",
    ]
    for proj in project_lines[:3]:
        md.append(f"- {proj}")

    md.extend(["", "## Hackathon Execution"])
    for h in hackathons[:2]:
        md.append(
            f"- **{h['name']}** (*{h['theme']}*, {h['status']}): {h.get('notes', '')}"
        )

    md.extend(["", "## Verified Certifications"])
    for c in completed_courses:
        md.append(
            f"- **{c['name']}** ({c['platform']}) — {', '.join(c.get('skills_learned', []))} "
            f"([Credential]({c.get('verification_link', '#')}))"
        )

    md.extend(
        [
            "",
            "## Education",
            f"- **{p.get('college', '')}** — {p.get('degree', '')} | Class of {p.get('graduation_year', '')} | GPA: {p.get('gpa', '')}",
        ]
    )
    return "\n".join(md)


def _fallback_markdown_to_html(md_text: str) -> str:
    """Simple dependency-free Markdown-to-HTML converter fallback."""
    out: list[str] = []
    in_list = False

    def _inline(text: str) -> str:
        escaped = html.escape(text)
        escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2" target="_blank">\1</a>', escaped)
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
        escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
        return escaped

    for raw_line in md_text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if line.strip() in {"---", "***", "___"}:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append("<hr/>")
        elif line.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{_inline(line[4:])}</h3>")
        elif line.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.lstrip().startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline(line.lstrip()[2:])}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{_inline(line)}</p>")

    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def markdown_to_printable_html(md_text: str, title: str = "ScholarOS Resume") -> str:
    """Convert Markdown resume into clean print-ready HTML (for Print-to-PDF)."""
    try:
        import markdown as md_lib

        body_html = md_lib.markdown(
            md_text,
            extensions=["extra", "sane_lists"],
        )
    except Exception:
        body_html = _fallback_markdown_to_html(md_text)

    safe_title = html.escape(title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
  <style>
    @page {{
      size: A4;
      margin: 14mm 16mm;
    }}
    body {{
      font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif;
      color: #1e293b;
      line-height: 1.5;
      max-width: 820px;
      margin: 28px auto;
      padding: 0 24px 40px;
      background: #ffffff;
    }}
    .print-bar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 10px 16px;
      margin-bottom: 22px;
    }}
    .print-btn {{
      background: #4f46e5;
      color: #ffffff;
      border: none;
      border-radius: 6px;
      padding: 8px 14px;
      font-weight: 600;
      cursor: pointer;
    }}
    .print-btn:hover {{
      background: #4338ca;
    }}
    h1 {{
      font-size: 26px;
      margin: 0 0 4px;
      color: #0f172a;
      border-bottom: 2px solid #4f46e5;
      padding-bottom: 6px;
    }}
    h2 {{
      font-size: 15px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #4f46e5;
      margin: 18px 0 8px;
      border-bottom: 1px solid #e2e8f0;
      padding-bottom: 3px;
    }}
    h3 {{
      font-size: 13.5px;
      color: #334155;
      margin: 12px 0 4px;
    }}
    p {{
      margin: 6px 0;
      font-size: 13.5px;
    }}
    ul {{
      margin: 6px 0 10px;
      padding-left: 20px;
    }}
    li {{
      margin: 4px 0;
      font-size: 13.5px;
    }}
    a {{
      color: #2563eb;
      text-decoration: none;
    }}
    @media print {{
      .no-print {{
        display: none !important;
      }}
      body {{
        margin: 0;
        padding: 0;
        max-width: 100%;
      }}
    }}
  </style>
</head>
<body>
  <div class="print-bar no-print">
    <span style="font-size: 13px; color: #475569;"><strong>ScholarOS Export</strong> — Click Print and choose <em>Save as PDF</em></span>
    <button class="print-btn" onclick="window.print()">Print / Save as PDF</button>
  </div>
  {body_html}
</body>
</html>
"""


def _sanitize_pdf_text(text: str) -> str:
    """Normalize Unicode punctuation to Latin-1 safe text for standard PDF Type1 fonts."""
    replacements = {
        "—": "-",
        "–": "-",
        "•": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "★": "*",
        "…": "...",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    return text.encode("latin-1", "replace").decode("latin-1")


def _wrap_text(text: str, max_chars: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for w in words[1:]:
        if len(current) + 1 + len(w) <= max_chars:
            current += " " + w
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def markdown_to_pdf_bytes(md_text: str, title: str = "ScholarOS Resume") -> bytes:
    """Render Markdown resume into a clean A4 ATS-friendly PDF binary.

    Uses fpdf2 when installed and falls back to a zero-dependency pure-Python PDF 1.4 writer.
    """
    try:
        from fpdf import FPDF

        pdf = FPDF(format="A4")
        pdf.set_auto_page_break(auto=True, margin=14)
        pdf.set_margins(15, 14, 15)
        pdf.add_page()
        pdf.set_title(_sanitize_pdf_text(title))

        for raw_line in md_text.splitlines():
            line = raw_line.strip()
            if not line:
                pdf.ln(2.5)
                continue
            clean = _sanitize_pdf_text(line)
            if clean.startswith("# "):
                pdf.set_font("Helvetica", "B", 17)
                pdf.multi_cell(0, 8, clean[2:])
                pdf.set_draw_color(79, 70, 229)
                pdf.line(15, pdf.get_y() + 1, 195, pdf.get_y() + 1)
                pdf.ln(3)
            elif clean.startswith("## "):
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 11.5)
                pdf.set_text_color(67, 56, 202)
                pdf.multi_cell(0, 6.5, clean[3:].upper())
                pdf.set_text_color(30, 41, 59)
                pdf.set_draw_color(203, 213, 225)
                pdf.line(15, pdf.get_y(), 195, pdf.get_y())
                pdf.ln(2)
            elif clean.startswith("### "):
                pdf.set_font("Helvetica", "B", 10.5)
                pdf.multi_cell(0, 5.5, clean[4:])
            elif clean.startswith("- "):
                pdf.set_font("Helvetica", "", 10)
                pdf.multi_cell(0, 5.2, f"  - {clean[2:]}")
            else:
                pdf.set_font("Helvetica", "", 10)
                pdf.multi_cell(0, 5.2, clean)
        out = pdf.output()
        return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")
    except Exception:
        pass

    # Pure-Python PDF 1.4 fallback (A4: 595 x 842 pt)
    def _pdf_escape(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    pages_ops: list[list[str]] = [[]]
    y = 795.0
    left = 46.0

    def _ensure_space(needed: float) -> None:
        nonlocal y
        if y - needed < 46.0:
            pages_ops.append([])
            y = 795.0

    for raw_line in md_text.splitlines():
        line = raw_line.strip()
        if not line:
            y -= 7.0
            continue
        clean = _sanitize_pdf_text(line)
        if clean.startswith("# "):
            font, size, step, max_ch = "F2", 16, 20.0, 62
            text_body = clean[2:]
        elif clean.startswith("## "):
            y -= 6.0
            font, size, step, max_ch = "F2", 11, 15.0, 82
            text_body = clean[3:].upper()
        elif clean.startswith("### "):
            font, size, step, max_ch = "F2", 10, 14.0, 88
            text_body = clean[4:]
        elif clean.startswith("- "):
            font, size, step, max_ch = "F1", 10, 13.5, 86
            text_body = f"- {clean[2:]}"
        else:
            font, size, step, max_ch = "F1", 10, 13.5, 90
            text_body = clean

        for wrapped in _wrap_text(text_body, max_ch):
            _ensure_space(step)
            pages_ops[-1].append(
                f"BT /{font} {size} Tf {left:.1f} {y:.1f} Td ({_pdf_escape(wrapped)}) Tj ET"
            )
            y -= step

    # Assemble PDF objects
    objects: list[bytes] = []
    page_obj_nums: list[int] = []
    content_obj_nums: list[int] = []
    next_id = 5
    for _ in pages_ops:
        page_obj_nums.append(next_id)
        content_obj_nums.append(next_id + 1)
        next_id += 2

    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    kids = " ".join(f"{p} 0 R" for p in page_obj_nums)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_nums)} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")

    for p_num, c_num, ops in zip(page_obj_nums, content_obj_nums, pages_ops):
        stream_data = "\n".join(ops).encode("latin-1")
        objects.append(
            f"{p_num} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {c_num} 0 R >>\nendobj\n".encode("latin-1")
        )
        objects.append(
            f"{c_num} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        )

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(buf)
