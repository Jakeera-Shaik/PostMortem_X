import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from hindsight_client import Hindsight
from groq import Groq

load_dotenv()
app = FastAPI(title="PostMortem-X API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

hs = Hindsight(
    base_url=os.getenv("HINDSIGHT_API_URL"),
    api_key=os.getenv("HINDSIGHT_API_KEY")
)
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "postmortem-x")
MODEL = "openai/gpt-oss-120b"


class IncidentQuery(BaseModel):
    alert_text: str


class FeedbackPayload(BaseModel):
    incident_summary: str
    outcome: str  # "WORKED" or "FAILED"
    notes: str


def smart_trim(text: str, max_chars: int = 3500) -> str:
    """Keep the head and tail of very long logs so error summaries & final stack traces aren't lost."""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    head_len = int(max_chars * 0.5)
    tail_len = max_chars - head_len
    return (
        f"{text[:head_len]}\n\n"
        f"... [{len(text) - max_chars} characters omitted from middle of log] ...\n\n"
        f"{text[-tail_len:]}"
    )


def pack_memories(recalled, max_chars: int = 4500) -> str:
    """Extract clean text, deduplicate, and pack as many unique memories as safely fit."""
    raw_items = []
    if hasattr(recalled, "results") and recalled.results:
        raw_items = [getattr(m, "text", str(m)).strip() for m in recalled.results[:10]]
    elif isinstance(recalled, list) and recalled:
        raw_items = [getattr(m, "text", str(m)).strip() for m in recalled[:10]]

    seen = set()
    packed = []
    total_len = 0

    for item in raw_items:
        norm = " ".join(item.lower().split())
        if not norm or norm in seen:
            continue
        seen.add(norm)
        if total_len + len(item) > max_chars:
            remaining = max_chars - total_len
            if remaining > 120:
                packed.append(item[:remaining] + "...")
            break
        packed.append(item)
        total_len += len(item) + 2

    return "\n\n".join(packed) if packed else "No relevant past incidents found."


@app.post("/diagnose")
def diagnose(req: IncidentQuery):
    try:
        # Handle very long alerts/logs cleanly without losing head/tail context
        processed_alert = smart_trim(req.alert_text, max_chars=3500)

        # Use a shorter focused query for Hindsight recall if the log is huge
        recall_query = req.alert_text[:1000]

        # 1. Baseline (Stateless LLM - Memory OFF)
        # 1. Baseline (Stateless LLM - Memory OFF)
        baseline = groq_client.chat.completions.create(
            model=MODEL,
            max_tokens=3000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a cloud SRE assistant. Provide clear, concise troubleshooting steps "
                        "using short bullet points (under 250 words). Do not use large Markdown tables."
                    )
                },
                {
                    "role": "user",
                    "content": processed_alert
                }
            ]
        ).choices[0].message.content

        # 2. Hindsight Recall (deduplicated + smart-packed)
        recalled = hs.recall(bank_id=BANK_ID, query=recall_query)
        memory_text = pack_memories(recalled, max_chars=4500)

        # 3. PostMortem-X (Memory ON)
        # 3. PostMortem-X (Memory ON)
        grounded = groq_client.chat.completions.create(
            model=MODEL,
            max_tokens=3000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are PostMortem-X, an Azure Incident Response Copilot. "
                        "Use the recalled past incidents below. Clearly highlight:\n"
                        "1) Relevant past incident ID & date\n"
                        "2) What FAILED previously (warn engineer NOT to repeat it)\n"
                        "3) The exact winning fix command/steps.\n"
                        "Use short, scannable bullet points (under 250 words). Avoid large Markdown tables."
                    )
                },
                {
                    "role": "user",
                    "content": f"ALERT:\n{processed_alert}\n\nRECALLED HINDSIGHT MEMORIES:\n{memory_text}"
                }
            ]
        ).choices[0].message.content

        return {
            "stateless_response": baseline,
            "hindsight_response": grounded,
            "recalled_memories": memory_text
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")


@app.post("/feedback")
def save_feedback(req: FeedbackPayload):
    try:
        summary = smart_trim(req.incident_summary, max_chars=800)
        notes = smart_trim(req.notes, max_chars=1200)
        entry = f"LIVE FEEDBACK ({req.outcome}) | Incident: {summary} | Engineer Note: {notes}"
        hs.retain(bank_id=BANK_ID, content=entry)
        return {"status": "saved_to_hindsight", "entry": entry}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")