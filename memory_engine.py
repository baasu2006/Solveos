"""ScholarOS Memory Engine & LLM Orchestration.

Integrates the official Hindsight Python SDK (`hindsight-client`) with a
resilient local JSON fallback (`student_data.json`) and optional Gemini /
OpenAI LLM support for sleep-aware study planning.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

DEFAULT_HINDSIGHT_URL = "https://api.hindsight.vectorize.io"
DEFAULT_BANK_ID = "student_portfolio_bank"
DATA_FILE = Path(__file__).parent / "student_data.json"
LAST_LLM_ERROR: str | None = None

PLACEHOLDER_VALUES = {
    "",
    "your_hindsight_api_key_here",
    "your_gemini_api_key_here",
    "your_openai_api_key_here",
}


def _get_config(key: str, default: str = "") -> str:
    """Read configuration from environment variables or Streamlit secrets."""
    val = os.getenv(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


def _is_configured(val: str | None) -> bool:
    return bool(val and val.strip() and val.strip() not in PLACEHOLDER_VALUES)


def get_last_llm_error() -> str | None:
    return LAST_LLM_ERROR


def call_llm(prompt: str, system_prompt: str = "") -> tuple[str | None, str]:
    """Call Gemini or OpenAI-compatible API if configured.

    Returns (response_text, provider_name). On missing keys or API failure,
    returns (None, "fallback") and records the reason in LAST_LLM_ERROR.
    """
    global LAST_LLM_ERROR
    LAST_LLM_ERROR = None
    errors: list[str] = []

    gemini_key = _get_config("GEMINI_API_KEY")
    gemini_model = _get_config("GEMINI_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash"

    if _is_configured(gemini_key):
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=gemini_key)
            config = (
                types.GenerateContentConfig(system_instruction=system_prompt)
                if system_prompt
                else None
            )
            response = client.models.generate_content(
                model=gemini_model,
                contents=prompt,
                config=config,
            )
            text = getattr(response, "text", None)
            if text and text.strip():
                return text.strip(), f"Gemini ({gemini_model})"
        except Exception as exc:
            errors.append(f"Gemini error: {exc}")

    openai_key = _get_config("OPENAI_API_KEY")
    openai_base = _get_config("OPENAI_BASE_URL", "https://api.openai.com/v1")
    openai_model = _get_config("OPENAI_MODEL", "gpt-4o-mini") or "gpt-4o-mini"

    if _is_configured(openai_key):
        try:
            from openai import OpenAI

            client = OpenAI(api_key=openai_key, base_url=openai_base or None)
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            resp = client.chat.completions.create(
                model=openai_model,
                messages=messages,
                temperature=0.4,
            )
            text = resp.choices[0].message.content
            if text and text.strip():
                return text.strip(), f"OpenAI ({openai_model})"
        except Exception as exc:
            errors.append(f"OpenAI error: {exc}")

    if errors:
        LAST_LLM_ERROR = " | ".join(errors)
    return None, "fallback"


def build_sample_data() -> dict[str, Any]:
    """Generate realistic initial student portfolio data anchored to current time."""
    now = datetime.now().replace(minute=0, second=0, microsecond=0)

    urgent_deadline = (now + timedelta(hours=32)).strftime("%Y-%m-%d %H:%M")
    exam1_date = (now + timedelta(days=4)).strftime("%Y-%m-%d")
    exam2_date = (now + timedelta(days=9)).strftime("%Y-%m-%d")
    exam3_date = (now + timedelta(days=15)).strftime("%Y-%m-%d")
    hack2_deadline = (now + timedelta(days=6, hours=12)).strftime("%Y-%m-%d %H:%M")
    hack3_deadline = (now - timedelta(days=12)).strftime("%Y-%m-%d %H:%M")

    profile = {
        "name": "Aarav Sharma",
        "degree": "B.Tech in Computer Science & Engineering (AI & ML)",
        "college": "National Institute of Technology, Bengaluru",
        "graduation_year": "2027",
        "gpa": "8.92 / 10.0",
        "email": "aarav.sharma@nitb.edu.in",
        "github": "https://github.com/aaravsharma-dev",
        "linkedin": "https://linkedin.com/in/aaravsharma-cse",
        "skills": [
            "Python",
            "PyTorch",
            "FastAPI",
            "React",
            "SQL",
            "Docker",
            "LangChain",
            "Data Structures & Algorithms",
        ],
        "target_roles": [
            "Software Engineer Intern",
            "AI/ML Engineer Intern",
            "Backend Developer",
        ],
        "projects_summary": (
            "1. CampusPulse AI: Built a RAG-based campus Q&A assistant using FastAPI, FAISS, and Gemini serving 400+ students.\n"
            "2. FinTrack ML: Designed a real-time UPI fraud anomaly detection pipeline with Scikit-learn and Streamlit achieving 94.2% F1.\n"
            "3. OpenNotes Hub: Developed a collaborative Markdown & LaTeX study portal with React and PostgreSQL."
        ),
    }

    exams = [
        {
            "id": "exam_1",
            "subject": "CS301: Machine Learning Mid-Sem Exam",
            "due_date": exam1_date,
            "priority": "High",
            "notes": "Focus on SVM, Bias-Variance tradeoff, and Neural Backpropagation.",
            "completed": False,
        },
        {
            "id": "exam_2",
            "subject": "CS304: Operating Systems Lab Viva",
            "due_date": exam2_date,
            "priority": "Medium",
            "notes": "Revise CPU scheduling, semaphores, and virtual memory paging.",
            "completed": False,
        },
        {
            "id": "exam_3",
            "subject": "CS308: Database Systems Project Submission",
            "due_date": exam3_date,
            "priority": "Medium",
            "notes": "Complete B+ Tree indexing benchmark and ER normalization report.",
            "completed": False,
        },
    ]

    hackathons = [
        {
            "id": "hack_1",
            "name": "Hack With Hyderabad 4.0",
            "theme": "AI Agents & Student Productivity (Microsoft Hyderabad)",
            "deadline": urgent_deadline,
            "status": "Interested",
            "notes": "Building ScholarOS with persistent memory, sleep-aware planner & JD-matched ATS resume builder.",
        },
        {
            "id": "hack_2",
            "name": "Smart India Hackathon (SIH) Internal Round",
            "theme": "EdTech & Smart Campus Automation",
            "deadline": hack2_deadline,
            "status": "Registered",
            "notes": "Team of 4; preparing architecture deck and FastAPI prototype.",
        },
        {
            "id": "hack_3",
            "name": "FinTech Open Innovation Sprint",
            "theme": "Fraud Detection & Explainable AI",
            "deadline": hack3_deadline,
            "status": "Submitted",
            "notes": "Top 10 Finalist out of 180 teams; shipped FinTrack ML fraud detector.",
        },
    ]

    courses = [
        {
            "id": "course_1",
            "platform": "Coursera",
            "name": "Supervised Machine Learning: Regression and Classification",
            "total_modules": 6,
            "completed_modules": 6,
            "completed": True,
            "verification_link": "https://coursera.org/verify/ML-9942A",
            "skills_learned": ["Linear Regression", "Logistic Regression", "Scikit-learn", "Gradient Descent"],
        },
        {
            "id": "course_2",
            "platform": "AWS Skill Builder",
            "name": "AWS Cloud Practitioner Essentials",
            "total_modules": 8,
            "completed_modules": 8,
            "completed": True,
            "verification_link": "https://aws.amazon.com/verification/AWS-CP-4812",
            "skills_learned": ["AWS EC2", "Amazon S3", "IAM Security", "Cloud Architecture"],
        },
        {
            "id": "course_3",
            "platform": "NPTEL",
            "name": "Deep Learning for Computer Vision",
            "total_modules": 12,
            "completed_modules": 9,
            "completed": False,
            "verification_link": "https://nptel.ac.in/noc/E-Cert/DL2026",
            "skills_learned": ["CNNs", "PyTorch", "Object Detection", "Vision Transformers"],
        },
        {
            "id": "course_4",
            "platform": "Infosys Springboard",
            "name": "System Design & Microservices with FastAPI",
            "total_modules": 10,
            "completed_modules": 4,
            "completed": False,
            "verification_link": "https://infyspringboard.onwingspan.com/cert/SD-2026",
            "skills_learned": ["System Design", "FastAPI", "Redis Caching", "Microservices"],
        },
    ]

    sleep_preferences = {
        "target_sleep_hours": 7.5,
        "preferred_bedtime": "23:00",
        "college_window": "09:00 - 16:00",
        "daily_focus_goal": "Complete NPTEL Deep Learning Module 10 & finalize Hack With Hyderabad 4.0 demo",
    }

    initial_facts = [
        (
            "profile",
            f"Student Profile: {profile['name']}, pursuing {profile['degree']} at {profile['college']} "
            f"(Class of {profile['graduation_year']}, GPA {profile['gpa']}). Core skills: {', '.join(profile['skills'])}. "
            f"Target roles: {', '.join(profile['target_roles'])}.",
        ),
        (
            "projects",
            f"Key Academic & Personal Projects by {profile['name']}:\n{profile['projects_summary']}",
        ),
        (
            "course_completed",
            "Verified Certification: Completed 'Supervised Machine Learning: Regression and Classification' on Coursera "
            "(https://coursera.org/verify/ML-9942A). Verified skills: Linear Regression, Logistic Regression, Scikit-learn, Gradient Descent.",
        ),
        (
            "course_completed",
            "Verified Certification: Completed 'AWS Cloud Practitioner Essentials' on AWS Skill Builder "
            "(https://aws.amazon.com/verification/AWS-CP-4812). Verified skills: AWS EC2, Amazon S3, IAM Security, Cloud Architecture.",
        ),
        (
            "hackathon",
            "Hackathon Achievement: Submitted to 'FinTech Open Innovation Sprint' (Theme: Fraud Detection & Explainable AI). "
            "Outcome: Top 10 Finalist out of 180 teams; shipped FinTrack ML fraud detector.",
        ),
        (
            "study_habit",
            "Study & Sleep Habit: Student performs best during 50-minute deep work blocks in the evening (18:30-21:30) "
            "and requires at least 7.5 hours of protected sleep starting at 23:00 before morning exams.",
        ),
    ]

    memory_log = [
        {
            "timestamp": (now - timedelta(minutes=15 - idx)).strftime("%Y-%m-%d %H:%M:%S"),
            "category": cat,
            "content": text,
            "synced_to_cloud": False,
        }
        for idx, (cat, text) in enumerate(initial_facts)
    ]

    return {
        "profile": profile,
        "exams": exams,
        "hackathons": hackathons,
        "courses": courses,
        "sleep_preferences": sleep_preferences,
        "memory_log": memory_log,
        "cloud_seeded": False,
        "last_schedule": None,
    }


class ScholarMemoryEngine:
    """Manages Hindsight Cloud memory operations with local JSON persistence."""

    def __init__(
        self,
        data_path: Path | str = DATA_FILE,
        bank_id: str | None = None,
    ) -> None:
        self.data_path = Path(data_path)
        self.bank_id = (
            bank_id
            or _get_config("HINDSIGHT_BANK_ID", DEFAULT_BANK_ID)
            or DEFAULT_BANK_ID
        )
        self.base_url = (
            _get_config("HINDSIGHT_BASE_URL", DEFAULT_HINDSIGHT_URL)
            or DEFAULT_HINDSIGHT_URL
        )
        self.api_key = _get_config("HINDSIGHT_API_KEY")

        self.client: Any = None
        self.cloud_available = False
        self.status_message = "Local JSON Fallback Mode"
        self.last_sync_time: str | None = None

        self._init_hindsight_client()
        self.data = self._load_or_init_data()

        if self.cloud_available and not self.data.get("cloud_seeded", False):
            self.sync_initial_to_cloud()

    def _init_hindsight_client(self) -> None:
        if not _is_configured(self.api_key):
            self.cloud_available = False
            self.status_message = (
                "Local JSON Fallback (HINDSIGHT_API_KEY not configured in .env)"
            )
            return

        try:
            from hindsight_client import Hindsight

            self.client = Hindsight(
                base_url=self.base_url,
                api_key=self.api_key,
            )
            self.cloud_available = True
            self.status_message = f"Connected to Hindsight Cloud ({self.base_url})"
        except ImportError:
            self.cloud_available = False
            self.status_message = (
                "Local JSON Fallback (hindsight-client package not installed)"
            )
        except Exception as exc:
            self.cloud_available = False
            self.status_message = f"Local JSON Fallback ({exc})"

    def _load_or_init_data(self) -> dict[str, Any]:
        if self.data_path.exists():
            try:
                raw = self.data_path.read_text(encoding="utf-8")
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and "profile" in parsed:
                    return parsed
            except Exception:
                pass

        sample = build_sample_data()
        self._save_data(sample)
        return sample

    def _save_data(self, data: dict[str, Any] | None = None) -> None:
        target = data if data is not None else self.data
        self.data_path.write_text(
            json.dumps(target, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def save_state(self) -> None:
        self._save_data(self.data)

    def reset_to_sample_data(self) -> None:
        self.data = build_sample_data()
        self._save_data(self.data)
        if self.cloud_available:
            self.sync_initial_to_cloud()

    def sync_initial_to_cloud(self) -> int:
        """Push un-synced local memories to Hindsight Cloud."""
        if not self.cloud_available or not self.client:
            return 0

        synced_count = 0
        for entry in self.data.get("memory_log", []):
            if entry.get("synced_to_cloud"):
                continue
            try:
                self.client.retain(bank_id=self.bank_id, content=entry["content"])
                entry["synced_to_cloud"] = True
                synced_count += 1
            except Exception as exc:
                self.status_message = f"Cloud sync degraded to Local Fallback ({exc})"
                break

        if synced_count > 0:
            self.data["cloud_seeded"] = True
            self.last_sync_time = datetime.now().strftime("%H:%M:%S")
            self._save_data()
        return synced_count

    def retain(self, content: str, category: str = "general") -> dict[str, Any]:
        """Store a structured fact in Hindsight Cloud and local memory log."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cloud_synced = False
        error_msg = None

        if self.cloud_available and self.client:
            try:
                self.client.retain(bank_id=self.bank_id, content=content)
                cloud_synced = True
                self.last_sync_time = datetime.now().strftime("%H:%M:%S")
                self.status_message = f"Connected to Hindsight Cloud ({self.base_url})"
            except Exception as exc:
                error_msg = str(exc)
                self.status_message = f"Local Fallback Active (Cloud error: {exc})"

        self.data.setdefault("memory_log", []).append(
            {
                "timestamp": now_str,
                "category": category,
                "content": content,
                "synced_to_cloud": cloud_synced,
            }
        )
        # Keep recent 100 entries in local log to keep JSON tidy
        self.data["memory_log"] = self.data["memory_log"][-100:]
        self._save_data()

        return {
            "ok": True,
            "cloud_synced": cloud_synced,
            "error": error_msg,
            "content": content,
            "timestamp": now_str,
        }

    def _local_structured_facts(self) -> list[dict[str, str]]:
        """Build structured facts from live student_data.json plus memory_log."""
        facts: list[dict[str, str]] = []
        for item in reversed(self.data.get("memory_log", [])):
            facts.append(
                {
                    "type": item.get("category", "memory"),
                    "text": item.get("content", ""),
                    "timestamp": item.get("timestamp", ""),
                    "origin": "cloud_log" if item.get("synced_to_cloud") else "local_log",
                }
            )

        profile = self.data.get("profile", {})
        facts.append(
            {
                "type": "profile",
                "text": (
                    f"{profile.get('name', 'Student')} | {profile.get('degree', '')} at "
                    f"{profile.get('college', '')} | Skills: {', '.join(profile.get('skills', []))} | "
                    f"Target Roles: {', '.join(profile.get('target_roles', []))}"
                ),
                "timestamp": "live",
                "origin": "structured_state",
            }
        )

        for exam in self.data.get("exams", []):
            if not exam.get("completed"):
                facts.append(
                    {
                        "type": "exam",
                        "text": f"Upcoming Exam/Deadline: {exam['subject']} due {exam['due_date']} (Priority: {exam.get('priority', 'Medium')}). {exam.get('notes', '')}",
                        "timestamp": exam["due_date"],
                        "origin": "structured_state",
                    }
                )

        for hack in self.data.get("hackathons", []):
            facts.append(
                {
                    "type": "hackathon",
                    "text": f"Hackathon: {hack['name']} | Theme: {hack['theme']} | Deadline: {hack['deadline']} | Status: {hack['status']}. {hack.get('notes', '')}",
                    "timestamp": hack["deadline"],
                    "origin": "structured_state",
                }
            )

        for course in self.data.get("courses", []):
            status = "Completed" if course.get("completed") else f"In Progress ({course.get('completed_modules', 0)}/{course.get('total_modules', 1)} modules)"
            facts.append(
                {
                    "type": "course",
                    "text": f"External Course ({course['platform']}): {course['name']} - {status}. Skills: {', '.join(course.get('skills_learned', []))}. Link: {course.get('verification_link', '')}",
                    "timestamp": "live",
                    "origin": "structured_state",
                }
            )
        return facts

    def recall(self, query: str, limit: int = 12) -> dict[str, Any]:
        """Recall relevant memories from Hindsight Cloud with local fallback."""
        cloud_facts: list[dict[str, str]] = []
        error_msg: str | None = None
        source = "local_fallback"

        if self.cloud_available and self.client:
            try:
                resp = self.client.recall(bank_id=self.bank_id, query=query)
                results = getattr(resp, "results", None)
                if results is None and isinstance(resp, dict):
                    results = resp.get("results", [])

                for mem in results or []:
                    if isinstance(mem, dict):
                        text = mem.get("text") or mem.get("content") or str(mem)
                        mtype = mem.get("type") or mem.get("fact_type") or "fact"
                        ts = str(mem.get("created_at") or mem.get("occurred_start") or "")
                    else:
                        text = getattr(mem, "text", None) or getattr(mem, "content", None) or str(mem)
                        mtype = getattr(mem, "type", None) or getattr(mem, "fact_type", None) or "fact"
                        ts = str(getattr(mem, "created_at", "") or "")
                    if text:
                        cloud_facts.append(
                            {
                                "type": str(mtype),
                                "text": str(text),
                                "timestamp": ts,
                                "origin": "hindsight_cloud",
                            }
                        )
                if cloud_facts:
                    source = "hindsight_cloud"
                    self.last_sync_time = datetime.now().strftime("%H:%M:%S")
            except Exception as exc:
                error_msg = str(exc)

        if cloud_facts:
            return {
                "source": source,
                "facts": cloud_facts[:limit],
                "error": error_msg,
            }

        # Local keyword + recency scoring fallback
        local_facts = self._local_structured_facts()
        tokens = {
            tok
            for tok in re.findall(r"[a-z0-9]+", query.lower())
            if len(tok) > 2
        }

        def _score(fact: dict[str, str]) -> tuple[int, int]:
            haystack = f"{fact['type']} {fact['text']}".lower()
            hits = sum(1 for tok in tokens if tok in haystack)
            recency_bonus = 1 if fact["origin"] != "structured_state" else 0
            return (hits, recency_bonus)

        ranked = sorted(local_facts, key=_score, reverse=True)
        # Deduplicate exact texts while preserving order
        seen: set[str] = set()
        deduped: list[dict[str, str]] = []
        for item in ranked:
            key = item["text"].strip()
            if key and key not in seen:
                seen.add(key)
                deduped.append(item)

        return {
            "source": "local_fallback" if not self.cloud_available else "local_fallback (cloud empty)",
            "facts": deduped[:limit],
            "error": error_msg,
        }

    def reflect(self, query: str) -> dict[str, Any]:
        """Synthesize insights across stored memories via Hindsight reflect()."""
        error_msg: str | None = None

        if self.cloud_available and self.client:
            try:
                resp = self.client.reflect(bank_id=self.bank_id, query=query)
                text = getattr(resp, "text", None)
                based_on = getattr(resp, "based_on", None)
                if text is None and isinstance(resp, dict):
                    text = resp.get("text")
                    based_on = resp.get("based_on")
                if text and str(text).strip():
                    self.last_sync_time = datetime.now().strftime("%H:%M:%S")
                    return {
                        "source": "hindsight_cloud",
                        "text": str(text).strip(),
                        "based_on": based_on or [],
                        "error": None,
                    }
            except Exception as exc:
                error_msg = str(exc)

        # Intelligent local reflection fallback
        synthesis = self._synthesize_local_reflection(query)
        return {
            "source": "local_fallback",
            "text": synthesis,
            "based_on": [f["text"][:100] for f in self._local_structured_facts()[:4]],
            "error": error_msg,
        }

    def _synthesize_local_reflection(self, query: str) -> str:
        profile = self.data.get("profile", {})
        exams = [e for e in self.data.get("exams", []) if not e.get("completed")]
        hacks = self.data.get("hackathons", [])
        courses = self.data.get("courses", [])
        sleep_prefs = self.data.get("sleep_preferences", {})

        completed_courses = [c for c in courses if c.get("completed")]
        in_progress_courses = [c for c in courses if not c.get("completed")]
        urgent_hacks = []
        now = datetime.now()
        for h in hacks:
            try:
                dl = datetime.strptime(h["deadline"], "%Y-%m-%d %H:%M")
                hours_left = (dl - now).total_seconds() / 3600.0
                if 0 <= hours_left <= 48 and h.get("status") != "Submitted":
                    urgent_hacks.append((h["name"], round(hours_left, 1), h.get("status")))
            except Exception:
                pass

        lines = [
            f"**Student Snapshot ({profile.get('name', 'Student')}):** Pursuing {profile.get('degree', 'CS')} "
            f"targeting {', '.join(profile.get('target_roles', ['SWE']))}.",
            f"**Verified Strength:** {len(completed_courses)} external certifications completed "
            f"({', '.join(c['name'] for c in completed_courses) or 'None yet'}), with {len(in_progress_courses)} active courses in progress.",
        ]
        if urgent_hacks:
            h_desc = "; ".join(f"{name} ({hrs}h left, status: {st})" for name, hrs, st in urgent_hacks)
            lines.append(f"**Immediate Action Required (<48h):** {h_desc}.")
        if exams:
            next_exam = sorted(exams, key=lambda x: x.get("due_date", "9999"))[0]
            lines.append(
                f"**Next Academic Milestone:** {next_exam['subject']} on {next_exam['due_date']} ({next_exam.get('priority', 'Medium')} priority)."
            )
        lines.append(
            f"**Wellbeing Guardrail:** Protecting {sleep_prefs.get('target_sleep_hours', 7.5)} hrs of sleep starting at "
            f"{sleep_prefs.get('preferred_bedtime', '23:00')}."
        )

        q_lower = query.lower()
        focused: list[str] = []
        if any(k in q_lower for k in ("sleep", "habit", "study", "schedule", "focus")):
            focused.append(lines[0])
            if len(lines) > 2:
                focused.extend(lines[2:])
            focused.append(
                f"**Habit Insight:** Current focus goal is '{sleep_prefs.get('daily_focus_goal', 'Balanced prep')}' "
                f"outside college hours ({sleep_prefs.get('college_window', '09:00 - 16:00')})."
            )
            return "\n\n".join(focused)
        if any(k in q_lower for k in ("resume", "career", "skill", "company", "role", "cert")):
            return "\n\n".join(lines[:2] + [f"**Core Stack:** {', '.join(profile.get('skills', []))}."])
        return "\n\n".join(lines)

    # ------------------------------------------------------------------
    # Domain Convenience Methods (Auto-Retaining to Hindsight)
    # ------------------------------------------------------------------

    def update_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        self.data["profile"] = profile
        self._save_data()
        fact = (
            f"Updated Student Profile: {profile['name']} | Degree: {profile['degree']} | "
            f"College: {profile['college']} | Class of {profile.get('graduation_year', '')} | "
            f"GPA: {profile.get('gpa', '')} | Skills: {', '.join(profile.get('skills', []))} | "
            f"GitHub: {profile.get('github', '')} | LinkedIn: {profile.get('linkedin', '')} | "
            f"Target Roles: {', '.join(profile.get('target_roles', []))} | "
            f"Projects: {profile.get('projects_summary', '')}"
        )
        return self.retain(fact, category="profile")

    def add_exam(self, subject: str, due_date: str, priority: str, notes: str) -> dict[str, Any]:
        exam = {
            "id": f"exam_{int(datetime.now().timestamp() * 1000)}",
            "subject": subject,
            "due_date": due_date,
            "priority": priority,
            "notes": notes,
            "completed": False,
        }
        self.data.setdefault("exams", []).append(exam)
        self._save_data()
        fact = f"Academic Exam/Deadline Scheduled: {subject} due on {due_date} (Priority: {priority}). Notes: {notes}"
        return self.retain(fact, category="exam")

    def toggle_exam_complete(self, exam_id: str) -> dict[str, Any] | None:
        for exam in self.data.get("exams", []):
            if exam["id"] == exam_id:
                exam["completed"] = not exam.get("completed", False)
                self._save_data()
                state = "Completed" if exam["completed"] else "Re-opened"
                return self.retain(
                    f"Academic Milestone {state}: {exam['subject']} (Due {exam['due_date']}).",
                    category="exam",
                )
        return None

    def delete_exam(self, exam_id: str) -> None:
        self.data["exams"] = [e for e in self.data.get("exams", []) if e["id"] != exam_id]
        self._save_data()

    def delete_hackathon(self, hack_id: str) -> None:
        self.data["hackathons"] = [h for h in self.data.get("hackathons", []) if h["id"] != hack_id]
        self._save_data()

    def delete_course(self, course_id: str) -> None:
        self.data["courses"] = [c for c in self.data.get("courses", []) if c["id"] != course_id]
        self._save_data()

    def fetch_github_portfolio(self, github_input: str) -> dict[str, Any]:
        """Fetch top public repositories & languages from GitHub REST API."""
        raw = github_input.strip().rstrip("/")
        if not raw:
            return {"ok": False, "error": "Enter a GitHub username or profile URL."}
        username = raw.split("/")[-1].lstrip("@")
        if not re.match(r"^[A-Za-z0-9-]+$", username):
            return {"ok": False, "error": f"Invalid GitHub username: '{username}'."}

        api_url = f"https://api.github.com/users/{username}/repos?sort=updated&per_page=10"
        req = urllib.request.Request(
            api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "ScholarOS-HackWithHyderabad",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                repos = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return {"ok": False, "error": f"GitHub API HTTP {exc.code} for '{username}'."}
        except Exception as exc:
            return {"ok": False, "error": f"Could not reach GitHub API ({exc})."}

        if not isinstance(repos, list):
            return {"ok": False, "error": "Unexpected GitHub API response."}

        own_repos = [r for r in repos if not r.get("fork")]
        chosen = (own_repos or repos)[:5]
        langs: list[str] = []
        project_lines: list[str] = []
        for idx, r in enumerate(chosen, start=1):
            name = r.get("name", "repo")
            desc = (r.get("description") or "Built and maintained on GitHub").strip()
            lang = r.get("language")
            stars = int(r.get("stargazers_count", 0))
            if lang and lang not in langs:
                langs.append(lang)
            star_tag = f" ({stars}★)" if stars > 0 else ""
            lang_tag = f" [{lang}]" if lang else ""
            project_lines.append(f"{idx}. {name}{lang_tag}{star_tag}: {desc}")

        return {
            "ok": True,
            "username": username,
            "languages": langs,
            "projects": project_lines,
            "repo_count": len(chosen),
        }

    def compute_readiness_metrics(self) -> dict[str, Any]:
        """Compute deadline pressure, sleep health, and course progress metrics."""
        now = datetime.now()
        today = now.date()
        exams = [e for e in self.data.get("exams", []) if not e.get("completed")]
        hacks = [h for h in self.data.get("hackathons", []) if h.get("status") != "Submitted"]
        courses = self.data.get("courses", [])
        sleep_hours = float(self.data.get("sleep_preferences", {}).get("target_sleep_hours", 7.5))

        pressure = 0
        for e in exams:
            try:
                days = (datetime.strptime(e["due_date"], "%Y-%m-%d").date() - today).days
                if days <= 2:
                    pressure += 30
                elif days <= 7:
                    pressure += 18
                else:
                    pressure += 8
            except ValueError:
                pressure += 10

        for h in hacks:
            try:
                hrs = (datetime.strptime(h["deadline"], "%Y-%m-%d %H:%M") - now).total_seconds() / 3600.0
                if 0 <= hrs <= 48:
                    pressure += 32
                elif 0 <= hrs <= 168:
                    pressure += 16
            except ValueError:
                pass

        pressure_score = min(100, pressure)
        if sleep_hours >= 7.0:
            sleep_status = "Healthy"
        elif sleep_hours >= 6.0:
            sleep_status = "Moderate"
        else:
            sleep_status = "Burnout Risk"

        total_mods = sum(max(1, int(c.get("total_modules", 1))) for c in courses)
        done_mods = sum(min(int(c.get("total_modules", 1)), int(c.get("completed_modules", 0))) for c in courses)
        course_pct = round((done_mods / total_mods) * 100) if total_mods else 0

        return {
            "pressure_score": pressure_score,
            "sleep_status": sleep_status,
            "sleep_hours": sleep_hours,
            "course_completion_pct": course_pct,
            "upcoming_exams": len(exams),
            "active_hackathons": len(hacks),
        }

    def add_hackathon(
        self, name: str, theme: str, deadline: str, status: str, notes: str
    ) -> dict[str, Any]:
        hack = {
            "id": f"hack_{int(datetime.now().timestamp() * 1000)}",
            "name": name,
            "theme": theme,
            "deadline": deadline,
            "status": status,
            "notes": notes,
        }
        self.data.setdefault("hackathons", []).append(hack)
        self._save_data()
        fact = (
            f"Hackathon Tracked: '{name}' (Theme: {theme}) | Registration/Submission Deadline: {deadline} | "
            f"Status: {status}. Notes: {notes}"
        )
        return self.retain(fact, category="hackathon")

    def update_hackathon_status(self, hack_id: str, new_status: str) -> dict[str, Any] | None:
        for hack in self.data.get("hackathons", []):
            if hack["id"] == hack_id:
                hack["status"] = new_status
                self._save_data()
                fact = (
                    f"Hackathon Status Update: Student is now '{new_status}' for '{hack['name']}' "
                    f"(Theme: {hack['theme']}, Deadline: {hack['deadline']}). Notes: {hack.get('notes', '')}"
                )
                return self.retain(fact, category="hackathon")
        return None

    def add_course(
        self,
        platform: str,
        name: str,
        total_modules: int,
        completed_modules: int,
        verification_link: str,
        skills_learned: list[str],
    ) -> dict[str, Any]:
        is_done = completed_modules >= total_modules and total_modules > 0
        course = {
            "id": f"course_{int(datetime.now().timestamp() * 1000)}",
            "platform": platform,
            "name": name,
            "total_modules": total_modules,
            "completed_modules": min(completed_modules, total_modules),
            "completed": is_done,
            "verification_link": verification_link,
            "skills_learned": skills_learned,
        }
        self.data.setdefault("courses", []).append(course)
        self._save_data()
        if is_done:
            fact = (
                f"Verified Course Completed: '{name}' on {platform} ({total_modules}/{total_modules} modules). "
                f"Verified Skills: {', '.join(skills_learned)}. Verification: {verification_link}"
            )
            return self.retain(fact, category="course_completed")
        fact = (
            f"Enrolled in External Course: '{name}' on {platform} "
            f"({completed_modules}/{total_modules} modules done). Target Skills: {', '.join(skills_learned)}."
        )
        return self.retain(fact, category="course_progress")

    def increment_course_module(self, course_id: str) -> dict[str, Any] | None:
        for course in self.data.get("courses", []):
            if course["id"] == course_id:
                total = max(1, int(course.get("total_modules", 1)))
                current = int(course.get("completed_modules", 0))
                if current < total:
                    course["completed_modules"] = current + 1
                if course["completed_modules"] >= total:
                    return self.mark_course_completed(course_id)
                self._save_data()
                fact = (
                    f"Course Progress: Completed module {course['completed_modules']}/{total} "
                    f"of '{course['name']}' ({course['platform']})."
                )
                return self.retain(fact, category="course_progress")
        return None

    def mark_course_completed(self, course_id: str) -> dict[str, Any] | None:
        for course in self.data.get("courses", []):
            if course["id"] == course_id:
                course["completed_modules"] = course["total_modules"]
                course["completed"] = True
                # Merge newly verified skills into student profile skills automatically
                profile_skills = self.data.setdefault("profile", {}).setdefault("skills", [])
                for sk in course.get("skills_learned", []):
                    if sk and sk not in profile_skills:
                        profile_skills.append(sk)
                self._save_data()
                fact = (
                    f"Verified Certification & Skill Retained: Completed '{course['name']}' on {course['platform']}. "
                    f"Verified Skills Added to Portfolio: {', '.join(course.get('skills_learned', []))}. "
                    f"Proof/Link: {course.get('verification_link', 'Verified in ScholarOS')}."
                )
                return self.retain(fact, category="course_completed")
        return None

    def generate_study_schedule(
        self,
        sleep_hours: float,
        bedtime_str: str,
        daily_focus_goal: str,
        college_window: str = "09:00 - 16:00",
    ) -> dict[str, Any]:
        """Query Hindsight recall() + reflect() and build a sleep-aware schedule."""
        self.data["sleep_preferences"] = {
            "target_sleep_hours": sleep_hours,
            "preferred_bedtime": bedtime_str,
            "college_window": college_window,
            "daily_focus_goal": daily_focus_goal,
        }
        self._save_data()

        recalled = self.recall(
            "upcoming exams incomplete course modules hackathon deadlines study habits sleep",
            limit=12,
        )
        reflected = self.reflect(
            f"What are the student's highest-priority study tasks, urgent deadlines, and best study habits "
            f"given a sleep target of {sleep_hours} hours starting at {bedtime_str} and focus goal '{daily_focus_goal}'?"
        )

        facts_text = "\n".join(f"- [{f['type']}] {f['text']}" for f in recalled.get("facts", []))

        # Compute wake-up time from bedtime and sleep_hours
        try:
            bed_dt = datetime.strptime(bedtime_str, "%H:%M")
        except ValueError:
            bed_dt = datetime.strptime("23:00", "%H:%M")
            bedtime_str = "23:00"
        wake_dt = bed_dt + timedelta(hours=sleep_hours)
        wake_str = wake_dt.strftime("%H:%M")

        prompt = (
            f"Create a realistic, time-blocked daily study & wellness schedule in clean Markdown for today.\n\n"
            f"Constraints & Goals:\n"
            f"- Protected Sleep Window: {bedtime_str} to {wake_str} ({sleep_hours} hours — NON-NEGOTIABLE)\n"
            f"- College / Classes Window: {college_window}\n"
            f"- Student's Daily Focus Goal: {daily_focus_goal}\n\n"
            f"Hindsight Recalled Facts:\n{facts_text}\n\n"
            f"Hindsight Reflection Insights:\n{reflected.get('text', '')}\n\n"
            f"Output Format:\n"
            f"1. A concise **Priority Rationale** (2-3 bullets explaining why tasks were ordered this way based on urgent deadlines/exams).\n"
            f"2. A **Markdown Table** with columns `Time Block | Activity | Category | Energy / Focus Tip` covering wake-up ({wake_str}) through wind-down & sleep ({bedtime_str}).\n"
            f"3. Include short breaks, hydration/dinner, external course module work, exam revision, and hackathon prep."
        )

        llm_text, provider = call_llm(
            prompt,
            system_prompt=(
                "You are ScholarOS, an empathetic academic coach and productivity planner. "
                "Always protect the student's sleep schedule and prioritize urgent deadlines."
            ),
        )

        if not llm_text:
            llm_text = self._deterministic_schedule(
                wake_str=wake_str,
                bedtime_str=bedtime_str,
                sleep_hours=sleep_hours,
                college_window=college_window,
                daily_focus_goal=daily_focus_goal,
            )

        self.data["last_schedule"] = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "provider": provider,
            "markdown": llm_text,
            "recalled_count": len(recalled.get("facts", [])),
            "recall_source": recalled.get("source"),
            "reflect_source": reflected.get("source"),
        }
        self._save_data()

        self.retain(
            f"Generated Sleep-Aware Study Plan ({sleep_hours}h sleep @ {bedtime_str}, wake {wake_str}): "
            f"Focus goal was '{daily_focus_goal}'.",
            category="study_habit",
        )

        return {
            "markdown": llm_text,
            "provider": provider,
            "wake_time": wake_str,
            "recalled": recalled,
            "reflected": reflected,
        }

    def _parse_college_window(self, college_window: str) -> tuple[datetime, datetime]:
        """Parse 'HH:MM - HH:MM' safely on a reference day, defaulting to 09:00-16:00."""
        base = datetime(2026, 1, 1)
        match = re.findall(r"\b(\d{1,2}:\d{2})\b", college_window or "")
        if len(match) >= 2:
            try:
                s = datetime.strptime(match[0], "%H:%M").replace(year=2026, month=1, day=1)
                e = datetime.strptime(match[1], "%H:%M").replace(year=2026, month=1, day=1)
                if e <= s:
                    e += timedelta(days=1)
                return s, e
            except ValueError:
                pass
        return base.replace(hour=9, minute=0), base.replace(hour=16, minute=0)

    def _deterministic_schedule(
        self,
        wake_str: str,
        bedtime_str: str,
        sleep_hours: float,
        college_window: str,
        daily_focus_goal: str,
    ) -> str:
        exams = sorted(
            [e for e in self.data.get("exams", []) if not e.get("completed")],
            key=lambda x: x.get("due_date", "9999"),
        )
        next_exam = exams[0]["subject"] if exams else "Core Course Revision"

        in_progress_courses = [c for c in self.data.get("courses", []) if not c.get("completed")]
        next_course = (
            f"{in_progress_courses[0]['name']} (Module {in_progress_courses[0]['completed_modules'] + 1}/{in_progress_courses[0]['total_modules']})"
            if in_progress_courses
            else "Portfolio Project Polish"
        )

        active_hacks = [h for h in self.data.get("hackathons", []) if h.get("status") != "Submitted"]
        next_hack = active_hacks[0]["name"] if active_hacks else "Open-Source / GitHub Portfolio"

        # Compute non-overlapping chronological blocks anchored on wake_dt -> college -> bedtime
        base = datetime(2026, 1, 1)
        w_t = datetime.strptime(wake_str, "%H:%M").time()
        b_t = datetime.strptime(bedtime_str, "%H:%M").time()
        wake_dt = base.replace(hour=w_t.hour, minute=w_t.minute)
        bed_dt = base.replace(hour=b_t.hour, minute=b_t.minute)
        if bed_dt <= wake_dt:
            bed_dt += timedelta(days=1)

        col_start, col_end = self._parse_college_window(college_window)
        if col_start < wake_dt:
            col_start += timedelta(days=1)
            col_end += timedelta(days=1)

        wind_down_dt = bed_dt - timedelta(minutes=30)
        morning_start = wake_dt + timedelta(minutes=45)
        morning_end = min(col_start - timedelta(minutes=15), morning_start + timedelta(minutes=60))

        # Distribute evening blocks dynamically between college end and wind-down
        avail_mins = max(60, int((wind_down_dt - col_end).total_seconds() // 60))
        t0 = col_end
        t1 = t0 + timedelta(minutes=min(40, max(15, int(avail_mins * 0.14))))
        t2 = t1 + timedelta(minutes=min(75, max(25, int(avail_mins * 0.25))))
        t3 = t2 + timedelta(minutes=min(90, max(30, int(avail_mins * 0.30))))
        t4 = t3 + timedelta(minutes=min(55, max(20, int(avail_mins * 0.18))))
        t4 = min(t4, wind_down_dt)

        def _fmt(dt1: datetime, dt2: datetime) -> str:
            return f"{dt1.strftime('%H:%M')} - {dt2.strftime('%H:%M')}"

        rows = [
            f"| `{_fmt(wake_dt, morning_start)}` | Morning hydration, sunlight, light breakfast & daily review | Wellness | Avoid social media for the first 30 mins |",
        ]
        if morning_end > morning_start:
            rows.append(
                f"| `{_fmt(morning_start, morning_end)}` | Active recall & practice problems for **{next_exam}** | Academic Exam Prep | High morning focus = best for tough concepts |"
            )
        rows.append(
            f"| `{college_window}` | College lectures, labs & peer sync (quick flashcards during breaks) | College | Capture 3 bullet takeaways per lecture |"
        )
        if t1 > t0:
            rows.append(
                f"| `{_fmt(t0, t1)}` | Decompress, snack, 20-min walk or stretch | Recovery | Reset cognitive load before evening sprint |"
            )
        if t2 > t1:
            rows.append(
                f"| `{_fmt(t1, t2)}` | Complete 1 module of **{next_course}** | External Course | Log +1 module in ScholarOS right after finishing |"
            )
        if t3 > t2:
            rows.append(
                f"| `{_fmt(t2, t3)}` | Deep Work Sprint (Pomodoro): **{next_hack}** | Hackathon Prep | Use the live Study Timer below with audio chime |"
            )
        if t4 > t3:
            rows.append(
                f"| `{_fmt(t3, t4)}` | Dinner & family/friends downtime | Wellness | Step away from screens |"
            )
        if wind_down_dt > t4:
            rows.append(
                f"| `{_fmt(t4, wind_down_dt)}` | Light revision of today's notes & prep tomorrow's checklist | Planning | Low-stress consolidation |"
            )
        rows.append(
            f"| `{_fmt(wind_down_dt, bed_dt)}` | Screen-off wind-down, dim lights, pack bag for tomorrow | Sleep Hygiene | Blue-light off to protect REM sleep |"
        )
        rows.append(
            f"| `{bedtime_str} - {wake_str}` | **Protected Sleep Block ({sleep_hours} hrs)** | Sleep | Non-negotiable memory consolidation |"
        )

        return (
            f"### Priority Rationale (Grounded in Hindsight Memory)\n"
            f"- **Primary Focus:** {daily_focus_goal}\n"
            f"- **Academic Priority:** `{next_exam}` is your nearest upcoming academic milestone.\n"
            f"- **Skill & Hackathon Balance:** Allocates evening blocks for `{next_course}` and `{next_hack}` while strictly protecting **{sleep_hours} hrs** of sleep.\n\n"
            f"| Time Block | Activity | Category | Energy / Focus Tip |\n"
            f"| :--- | :--- | :--- | :--- |\n"
            + "\n".join(rows)
        )

    def schedule_to_ics(self, schedule_md: str) -> str:
        """Convert Markdown schedule table + upcoming deadlines into an RFC 5545 .ics calendar."""
        today = datetime.now().date()
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//ScholarOS//HackWithHyderabad4.0//EN",
            "CALSCALE:GREGORIAN",
        ]

        def _add_event(uid: str, start_dt: datetime, end_dt: datetime, summary: str, desc: str) -> None:
            clean_sum = summary.replace("**", "").replace("`", "").replace(",", "\\,")
            clean_desc = desc.replace("**", "").replace("`", "").replace("\n", "\\n")
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{uid}@scholaros.local",
                f"DTSTAMP:{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
                f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{clean_sum}",
                f"DESCRIPTION:{clean_desc}",
                "END:VEVENT",
            ])

        idx = 0
        for raw_line in schedule_md.splitlines():
            if not raw_line.strip().startswith("|"):
                continue
            parts = [p.strip() for p in raw_line.strip().strip("|").split("|")]
            if len(parts) < 3:
                continue
            time_match = re.findall(r"(\d{1,2}:\d{2})", parts[0])
            if len(time_match) < 2:
                continue
            try:
                t_start = datetime.strptime(time_match[0], "%H:%M").time()
                t_end = datetime.strptime(time_match[1], "%H:%M").time()
                dt_start = datetime.combine(today, t_start)
                dt_end = datetime.combine(today, t_end)
                if dt_end <= dt_start:
                    dt_end += timedelta(days=1)
                idx += 1
                _add_event(
                    f"sched-{today.strftime('%Y%m%d')}-{idx}",
                    dt_start,
                    dt_end,
                    f"[{parts[2]}] {parts[1]}",
                    parts[3] if len(parts) > 3 else "ScholarOS Sleep-Aware Study Block",
                )
            except ValueError:
                continue

        # Also include upcoming exams & active hackathon deadlines as reminders
        for e in self.data.get("exams", []):
            if e.get("completed"):
                continue
            try:
                d = datetime.strptime(e["due_date"], "%Y-%m-%d").date()
                dt_s = datetime.combine(d, datetime.strptime("09:00", "%H:%M").time())
                _add_event(
                    f"exam-{e['id']}",
                    dt_s,
                    dt_s + timedelta(hours=1),
                    f"Exam/Deadline: {e['subject']}",
                    e.get("notes", ""),
                )
            except ValueError:
                pass

        for h in self.data.get("hackathons", []):
            if h.get("status") == "Submitted":
                continue
            try:
                dt_dl = datetime.strptime(h["deadline"], "%Y-%m-%d %H:%M")
                _add_event(
                    f"hack-{h['id']}",
                    dt_dl - timedelta(hours=1),
                    dt_dl,
                    f"Hackathon Deadline: {h['name']}",
                    f"Theme: {h.get('theme', '')} | {h.get('notes', '')}",
                )
            except ValueError:
                pass

        lines.append("END:VCALENDAR")
        return "\r\n".join(lines) + "\r\n"
