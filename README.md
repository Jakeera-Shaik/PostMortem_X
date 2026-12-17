# PostMortem-X: Autonomous Incident & Azure Outage Copilot

**PostMortem-X** is an AI-powered incident response copilot built with **Hindsight persistent memory**, **FastAPI**, and **Groq** (`openai/gpt-oss-120b`). Instead of giving generic textbook troubleshooting checklists during a production outage, it remembers past incidents—specifically **what failed**—so on-call engineers stop repeating dead-end debugging steps.

---

## The Problem
When a production service goes down (e.g., `503 Gateway Timeout` or Cosmos DB `HTTP 429`), stateless AI chatbots waste critical minutes asking clarifying questions or listing generic checklists. Engineers have to dig through old chat threads and post-mortems to figure out if the issue happened before.

## How Hindsight Memory Solves It
PostMortem-X makes persistent memory central and visible:
1. **`client.retain()` (Ingest & Live Learning):** Stores structured post-mortem records containing the Incident ID, date, service, error, **failed debugging attempts**, and the **winning fix**. When an engineer clicks **✓ Fix Worked** or **✗ Fix Failed** in the dashboard, the new outcome is written directly back into Hindsight.
2. **`client.recall()` (Context-Aware Diagnosis):** When a new Azure Monitor alert arrives, PostMortem-X queries the `postmortem-x` memory bank, deduplicates and packs the most relevant past incidents, and grounds the LLM response to warn against repeating past failures.

---

## Architecture
```text
Azure Monitor Alert (UI / index.html)
        │
        ▼
FastAPI Backend (main.py)
   ├── Baseline Path ──► Groq LLM (Stateless / Memory OFF)
   └── Memory Path   ──► Hindsight Cloud (recall) ──► Groq LLM (PostMortem-X / Memory ON)
        │
        ▼
Split-Screen Dashboard + Live Recall Sidebar
   └── Feedback Buttons (✓ Fix Worked / ✗ Fix Failed) ──► Hindsight Cloud (retain)
```

---

## Tech Stack
* **Memory Layer:** Hindsight Cloud (`hindsight-client`)
* **LLM Inference:** Groq (`openai/gpt-oss-120b`)
* **Backend:** Python, FastAPI, Uvicorn
* **Frontend:** HTML, CSS, JavaScript (`marked.js` for Markdown rendering)

---

## Quick Start

### 1. Clone & Set Up Environment
```bash
git clone <your-repo-url>
cd postmortem-x
python -m venv venv
venv\Scripts\activate   # On macOS/Linux: source venv/bin/activate
pip install fastapi uvicorn hindsight-client groq python-dotenv
```

### 2. Configure `.env`
```env
HINDSIGHT_API_URL=[https://api.hindsight.ai](https://api.hindsight.ai)
HINDSIGHT_API_KEY=your_hindsight_api_key
HINDSIGHT_BANK_ID=postmortem-x
GROQ_API_KEY=your_groq_api_key
```

### 3. Seed Past Azure Incidents
```bash
python seed_incidents.py
```

### 4. Run the Server & Dashboard
```bash
uvicorn main:app --reload --port 8000
```
Open `index.html` in your browser, select any preset alert (or paste a long Azure log), and click **Diagnose Incident**.

---

## Project Structure
```text
postmortem-x/
├── .env                # API keys & Hindsight bank config (do NOT commit)
├── seed_incidents.py   # Seeds 6 realistic Azure outage records into Hindsight
├── main.py             # FastAPI backend (/diagnose & /feedback)
├── index.html          # Dark-mode split-screen dashboard
└── README.md           # Project documentation
```