# ScholarOS (SOLVEOS) — Sleep-First Agentic Student Career & Study OS

> Built for **Hack With Hyderabad 4.0** (AI/ML & EdTech Track)

**ScholarOS** is an agentic student career, hackathon, and sleep-aware study workspace backed by **Hindsight Persistent Memory** (`retain → recall → reflect`). It unifies a student's GitHub portfolio, academic exams, hackathon deadlines, external certifications (Coursera, NPTEL, AWS, Infosys Springboard), sleep-protected scheduling with `.ics` calendar export, and a **JD-matched ATS Resume & Native PDF Generator**.

---

## Problem Statement & Solution

Engineering students juggle college exams, upskilling courses, hackathons, and placement prep across disconnected tools—leading to missed deadlines, burnout/sleep deprivation, and generic resumes.

**ScholarOS solves this closed-loop workflow:**
1. **Persistent Memory (`Hindsight`)**: Every profile edit, completed course module, exam, and hackathon milestone is retained into semantic memory—not lost across stateless prompts.
2. **Sleep-First Scheduling**: Treats target sleep hours as a hard constraint, prioritizes urgent deadlines (`<48h`), computes a live **Deadline Pressure Score**, and exports directly to **Google Calendar (`.ics`)**.
3. **Proof-to-Resume Pipeline**: Auto-imports GitHub repositories, checks **ATS Keyword Match %** against any pasted Job Description, links missing skills to incomplete courses, and exports **1-click ATS `.pdf`**, `.md`, and `.html` resumes.

---

## Architecture

```mermaid
flowchart LR
    UI["Streamlit UI (5 Tabs + Live Memory Sidebar)"] --> Engine["ScholarMemoryEngine"]
    UI --> Resume["Resume & ATS Engine"]
    UI --> Band["BandAIClient (app.band.ai)"]
    Band -->|"REST: /api/v1/agent & /me"| BandCloud["Band.ai Collaboration Rooms"]
    Engine -->|"retain / recall / reflect"| Hindsight["Hindsight Cloud API"]
    Engine -->|"Resilient Fallback"| LocalJSON["student_data.json"]
    Engine -->|"Repo Auto-Import"| GitHub["GitHub REST API"]
    Engine -->|"Schedule + Deadlines"| ICS[".ics Calendar Export"]
    Resume -->|"Gemini / OpenAI + Deterministic Fallback"| LLM["LLM & ATS Gap Scorer"]
    Resume -->|"1-Click Export"| Exports["Native PDF / Markdown / Print HTML"]
```

---

## Key Features

1. **My Portfolio, GitHub Sync & Academics (`Tab 1`)**
   - Manage student profile (Degree, College, GPA, Skills, Target Roles, Projects) and upcoming academic exam dates.
   - **GitHub Auto-Import:** Fetch public repositories & languages via GitHub REST API to populate skills and project summaries in 1 click.
   - Every save calls Hindsight `retain()` to store structured facts in `student_portfolio_bank`.

2. **Hackathons & External Courses (`Tab 2`)**
   - **Hackathon Tracker:** Live countdown badges (highlighting urgent deadlines within **48 hours** in red) + 1-click **Mark Registered** / **Mark Submitted** / **Remove**.
   - **External Course Portal:** Track Coursera, NPTEL, AWS Skill Builder, Infosys Springboard courses with `+1 Module Completed` and `Mark Course Completed`, automatically retaining verified skills for resumes.

3. **Smart Study, Readiness & Sleep Planner (`Tab 3`)**
   - Displays live **Deadline Pressure (0–100)**, **Sleep Health**, and **Course Mastery %** metrics.
   - Queries Hindsight `recall()` and `reflect()` to synthesize a non-overlapping, time-blocked daily schedule that strictly protects sleep hours.
   - **1-Click `.ics` Calendar Export** for Google/Apple/Outlook Calendar + **Live Web Audio Countdown Timer** (`10s Demo Test` included).

4. **Auto-Resume, JD ATS Matcher & PDF Builder (`Tab 4`)**
   - **Master CV Dump** or **Company-Tailored Resume** grounded in verified Hindsight memories.
   - **JD ATS Keyword Match & Skill Gap Closure:** Paste any Job Description to see match %, matched/missing keywords, and recommended incomplete courses to close gaps.
   - **1-Click Native `.pdf` Download**, `.md` download, and Print-ready `.html` preview.

5. **Band.ai Agent Hub (`Tab 5`)**
   - Connects to **[Band.ai](https://app.band.ai/dashboard)** (`BAND_API_KEY`) using either an Agent API key (`/api/v1/agent/*`) or User API key (`/api/v1/me/*`).
   - Browse Band.ai rooms, fetch room discussions into Hindsight Memory (`retain()`), and broadcast ScholarOS sleep-aware schedules or urgent hackathon alerts directly to collaborator rooms.

6. **Live Hindsight Memory Sidebar (Always Visible)**
   - Shows live connection status (Hindsight Cloud vs. Local JSON Fallback, plus Band.ai bridge status), Memory Insights (`reflect()`), interactive `recall()` fact inspection, and a recent `retain()` audit log.

---

## Project Structure

```text
SOLVEOS/
├── app.py                 # Streamlit UI (5 tabs, GitHub import, ATS UI, Band.ai Hub, Web Audio timer)
├── band_agent_worker.py   # Local Band.ai WebSocket worker for autonomous @SolveOS replies
├── band_client.py         # Band.ai (app.band.ai) REST integration client
├── memory_engine.py       # Hindsight SDK wrapper, local fallback, GitHub sync, .ics export
├── resume_generator.py    # Master CV, JD ATS Matcher, Tailored Resume & native PDF export
├── requirements.txt       # Python dependencies
├── .env.example           # Environment variable template
├── .gitignore             # Protects .env and build artifacts
└── README.md              # Architecture, pitch & setup guide
```

---

## Setup Instructions

### 1. Create a Virtual Environment (Recommended)
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your keys:
```bash
cp .env.example .env
```
Edit `.env`:
```env
HINDSIGHT_API_KEY=your_hindsight_api_key_here
HINDSIGHT_BASE_URL=https://api.hindsight.vectorize.io
HINDSIGHT_BANK_ID=student_portfolio_bank

# Configure either Gemini or OpenAI for AI scheduling & resume tailoring
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```

> **Resilient Demo Fallback:** Even if `HINDSIGHT_API_KEY`, `GEMINI_API_KEY`, or `OPENAI_API_KEY` are omitted or unreachable during a live demo, ScholarOS gracefully falls back to `student_data.json` and deterministic local synthesis so the application never crashes.

### 4. Run ScholarOS
```bash
streamlit run app.py
```
Open the local URL displayed in your terminal (typically `http://localhost:8501`).

### 5. Run the Local Band.ai Remote Agent Worker (Optional)
To make `@SolveOS` reply automatically to messages inside your Band.ai rooms over WebSockets:
```bash
python band_agent_worker.py
```
