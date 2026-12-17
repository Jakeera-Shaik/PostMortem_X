# PostMortem-X: Autonomous Incident & Azure Outage Copilot

**PostMortem-X** is an AI-powered incident response copilot designed to help engineers diagnose recurring cloud infrastructure issues using **AI and persistent memory**.

Built with **Hindsight, FastAPI, and Groq (openai/gpt-oss-120b)**, PostMortem-X goes beyond traditional AI troubleshooting by remembering previous incidents, identifying failed debugging attempts, and recommending solutions that worked in similar situations.

Instead of repeatedly providing generic troubleshooting checklists, it uses historical incident knowledge to help engineers make faster, more informed decisions and avoid repeating unsuccessful fixes.

---

## The Problem

When production services experience failures such as `503 Gateway Timeout`, `HTTP 429`, or connection pool exhaustion, engineers often spend valuable time investigating issues that may have occurred previously.

Traditional stateless AI assistants provide general troubleshooting suggestions but cannot automatically recall previous incident resolutions from persistent memory.

As a result:
- Engineers repeatedly investigate similar incidents.
- Previously failed fixes may be attempted again.
- Important troubleshooting knowledge gets scattered across logs and post-mortem reports.
- Incident resolution takes additional time.

## Our Solution: PostMortem-X

PostMortem-X combines AI-powered diagnosis with Hindsight's persistent memory to provide context-aware incident analysis.

It maintains two diagnosis paths:

**1. Standard AI – Memory OFF**

- Uses Groq to analyze the incoming incident.
- Generates a general troubleshooting response.
- Does not use historical incident memory.

**2. PostMortem-X – Memory ON**

- Retrieves relevant historical incidents from Hindsight.
- Identifies previously failed approaches and successful resolutions.
- Provides recommendations based on past incident knowledge.
- Displays the recalled memories alongside the diagnosis.

### Persistent Memory and Feedback

Hindsight is the central memory layer of PostMortem-X.

1. **`hs.retain()` – Store Incident Knowledge**

   Stores structured incident information, including incident ID, date, affected service, error details, failed debugging attempts, and successful fixes.

2. **`hs.recall()` – Retrieve Relevant Memories**

   Searches the Hindsight memory bank for incidents related to the incoming alert. Relevant memories are processed and provided as context to Groq for a more informed diagnosis.

3. **Live Feedback – Continuous Memory Updates**

   Engineers can use the dashboard's feedback buttons:
   - ✓ Fix Worked
   - ✗ Fix Failed

   The selected outcome and additional notes are stored in Hindsight using `hs.retain()`. This allows the system to recall previous feedback during future diagnoses.

---

## Architecture

```text
         Incoming Incident Alert
          (Dashboard / index.html)
                    |
                    v
             FastAPI Backend
                (main.py)
                    |
          +---------+---------+
          |                   |
          v                   v
     Standard AI          Memory-Based AI
      Memory OFF             Memory ON
          |                   |
          v                   v
       Groq LLM          Hindsight Cloud
                              |
                              v
                         Recall Relevant
                       Historical Incidents
                              |
                              v
                           Groq LLM
                              |
          +-------------------+
          |
          v
     Split-Screen Dashboard
          |
          +--------------------------+
          |                          |
          v                          v
    Standard AI Response       PostMortem-X Response
                               + Live Recall Panel
          |
          v
      Engineer Feedback
       /           \
   Fix Worked    Fix Failed
       \           /
          v
     Hindsight Cloud
      (hs.retain)
          |
          v
   Persistent Memory
```

---

## Key Features

- **AI-Powered Diagnosis:** Analyzes incident descriptions and generates troubleshooting recommendations.
- **Persistent Incident Memory:** Stores and retrieves historical incident information using Hindsight.
- **Failed Fix Detection:** Highlights previously unsuccessful troubleshooting approaches.
- **Successful Fix Recall:** Recommends solutions that worked in similar past incidents.
- **Live Feedback Integration:** Allows engineers to record whether a suggested fix worked or failed.
- **Side-by-Side Comparison:** Compares standard stateless AI responses with memory-grounded AI responses.
- **Live Memory Visibility:** Displays relevant recalled incidents in the dashboard.

---

## Tech Stack

| Component | Technology |
|---|---|
| AI Model Inference | Groq – `openai/gpt-oss-120b` |
| Persistent Memory | Hindsight Cloud |
| Memory Integration | `hindsight-client` |
| Backend | Python, FastAPI |
| Server | Uvicorn |
| Frontend | HTML, CSS, JavaScript |
| Markdown Rendering | marked.js |

---

## Project Structure

```text
PostMortem_X/
│
├── main.py              # FastAPI backend and AI diagnosis
├── seed_incidents.py    # Seeds six sample Azure incidents
├── index.html           # Interactive incident dashboard
├── .env.example         # Example environment configuration
├── .gitignore           # Excludes sensitive files
└── README.md            # Project documentation
```

**Note:** The actual `.env` file contains private API credentials and must never be uploaded to GitHub.

---

## Getting Started

### Prerequisites

- Python 3.10 or later
- A Hindsight API key
- A Groq API key
- Internet connection

### 1. Clone the Repository

```bash
git clone https://github.com/Jakeera-Shaik/PostMortem_X.git
cd PostMortem_X
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

On macOS/Linux:

```bash
source venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install fastapi uvicorn hindsight-client groq python-dotenv
```

### 4. Configure Environment Variables

Create a `.env` file in the project root directory:

```env
HINDSIGHT_API_URL=https://api.hindsight.ai
HINDSIGHT_API_KEY=your_hindsight_api_key
HINDSIGHT_BANK_ID=postmortem-x
GROQ_API_KEY=your_groq_api_key
```

Replace the placeholder values with your actual API credentials.

### 5. Seed Historical Incidents

Run the following command to populate the Hindsight memory bank with six sample Azure incident records:

```bash
python seed_incidents.py
```

### 6. Start the Backend Server

```bash
uvicorn main:app --reload --port 8000
```

The backend will be available at:

`http://127.0.0.1:8000`

You can also access the API documentation at:

`http://127.0.0.1:8000/docs`

### 7. Launch the Dashboard

Open `index.html` in your browser or use VS Code Live Server.

Select a sample incident or enter an incident description, then click **Diagnose Incident**.

Compare the Standard AI and PostMortem-X responses and explore the recalled historical memories.

Use the feedback buttons to store the outcome in Hindsight.

---

## Sample Incident Scenarios

The project includes six sample Azure incident records covering:

| Incident | Issue |
|---|---|
| INC-2026-114 | Payments API – 503 Gateway Timeout and Redis connection pool exhaustion |
| INC-2026-109 | Auth Gateway – HTTP 429 and JWT signature timeouts |
| INC-2026-098 | Order Processor – Service Bus dead-letter queue issues |
| INC-2026-085 | Checkout Web – Out-of-memory errors and HTTP 502 |
| INC-2026-072 | Notification Worker – SMTP connection failures |
| INC-2026-061 | Inventory Sync – Cosmos DB HTTP 429 throttling |

These sample incidents demonstrate how historical troubleshooting knowledge can help guide future incident diagnosis.

---

## Why PostMortem-X?

Traditional AI assistants primarily respond using their general model knowledge and the information provided in the current request.

PostMortem-X adds a persistent memory layer that helps it:

- Remember previous incidents.
- Recall failed debugging attempts.
- Identify successful remediation approaches.
- Incorporate engineer feedback into future memory retrieval.
- Provide more context-aware troubleshooting recommendations.

**The key idea: Don't just diagnose the incident. Remember what happened last time.**

---

## Future Enhancements

- Integration with live Azure Monitor alerts.
- Automated incident log analysis.
- More cloud infrastructure integrations.
- Improved incident prioritization and severity detection.
- Human-approved remediation workflows.
- Enhanced memory retrieval and incident similarity matching.

---

**PostMortem-X – Turning Past Incidents into Future Intelligence.**