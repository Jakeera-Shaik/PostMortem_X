# PostMortem-X

An autonomous Azure Incident & Outage Copilot powered by **Hindsight persistent memory**, **FastAPI**, and **Groq** (`openai/gpt-oss-120b`).

## Problem
During production outages, stateless AI assistants waste critical minutes generating generic textbook checklists. Worse, they have no memory of **which fixes already failed**, causing on-call engineers to repeat dead-end troubleshooting steps (like restarting AKS pods during a Redis thundering herd).

## Solution
PostMortem-X runs a side-by-side comparison on every incoming Azure Monitor alert:
- **Standard AI (Memory: OFF):** Stateless baseline LLM response.
- **PostMortem-X (Memory: ON):** Grounded by Hindsight `recall()` to surface the past incident ID, date, failed fix warning, and winning remediation commands.
- **Hindsight Memory Bank:** Shows the structured recalled memory card, **why** it was recalled, and a live feedback form that retains new outcomes back into Hindsight.

## Key Innovation
Most RAG runbooks store only the final fix. PostMortem-X explicitly stores **`FAILED FIX` + `WINNING FIX`** pairs and closes the loop live:
`Incident → Memory → Action → Outcome → New Memory → Future Recall`

## How Hindsight Memory Works
1. **`client.retain()` (Ingest & Live Learning):** Seeds 6 Azure outage postmortems (`seed_incidents.py`) and writes live engineer feedback (`WORKED` / `FAILED` + meaningful resolution notes) straight into the `postmortem-x` bank.
2. **`client.recall()` (Context-Aware Retrieval):** Queries the bank on every alert, deduplicates and packs results safely within Groq's 8,000 TPM limit, and highlights when live feedback is influencing the diagnosis.

## Architecture
```text
Azure Monitor Alert (index.html)
        │
        ▼
FastAPI Backend (main.py)
   ├── Smart Log Trimming (head + tail preservation)
   ├── Baseline Path ──► Groq LLM (Stateless / Memory OFF)
   └── Memory Path   ──► Hindsight Cloud (recall) ──► Deduplicate & Pack
                                                        │
                                                        ▼
                                       Groq LLM (PostMortem-X / Memory ON)
        │
        ▼
3-Column Dashboard
   ├── Standard AI (Memory: OFF)
   ├── PostMortem-X (Memory: ON) + Live Feedback Badge
   └── Recalled Memory Card + Why Recalled + Retain Feedback Form
```

## Features
- Split-screen **Memory OFF vs. Memory ON** comparison
- Structured **Recalled Memory Card** (Incident ID, Date, Service, Failed Fix, Winning Fix)
- **Why this incident was recalled** breakdown (Service, Error, Dependency, Failure Pattern)
- Live **Fix Worked / Fix Failed** feedback loop with required meaningful notes
- Smart head+tail log trimming for long Azure alerts and stack traces

## Tech Stack
- **Memory:** Hindsight Cloud (`hindsight-client`)
- **LLM:** Groq (`openai/gpt-oss-120b`)
- **Backend:** Python 3.13, FastAPI, Uvicorn
- **Frontend:** HTML5, CSS3, Vanilla JS, `marked.js`

## Demo
- Run **`payments-api 503`** → see `INC-2026-114` recalled with warning not to restart AKS pods.
- Enter a resolution note and click **`✓ Fix Worked`** → saved live via `hs.retain()`.
- Click **`payments-api follow-up`** → **`Diagnose Incident`** → see the green **`Grounded with Live Feedback Memory`** badge appear.
- *(Add your Demo GIF / YouTube link here)*

## Installation
```bash
git clone <your-repo-url>
cd postmortem-x
python -m venv venv
venv\Scripts\activate
pip install fastapi uvicorn hindsight-client groq python-dotenv
```

## Environment Variables
Create a `.env` file in `postmortem-x/`:
```env
HINDSIGHT_API_URL=[https://api.hindsight.ai](https://api.hindsight.ai)
HINDSIGHT_API_KEY=your_hindsight_api_key
HINDSIGHT_BANK_ID=postmortem-x
GROQ_API_KEY=your_groq_api_key
```

## How to Run
```bash
python seed_incidents.py
uvicorn main:app --reload --port 8000
```
Open `index.html` in your browser (or via VS Code Live Server).

## Example Incident
- **Alert:** `payments-api (AKS) throwing 503 Gateway Timeout and Redis connection pool exhausted`
- **Recalled Memory:** `INC-2026-114` (Nov 12, 2026) — `payments-api`
- **Previous Failed Fix:** Restarting AKS pods (thundering herd)
- **Winning Fix:** Clear stale Redis session keys and increase `max_connections` to 500

## Memory Learning Flow
1. **Incident** arrives in the dashboard.
2. **Memory Recall** pulls matching postmortems from Hindsight.
3. **Action** recommends the winning fix and warns against the failed fix.
4. **Outcome** is logged by the engineer with a meaningful note.
5. **New Memory** is stored via `client.retain()`.
6. **Future Recall** immediately surfaces the new outcome on the next related alert.

## Screenshots
*(Add screenshots of your 3-column dashboard, the Recalled Memory card, and the Live Feedback badge.)*

## Team
- **[Your Name]** — Full-stack architecture, Hindsight memory integration, and UI