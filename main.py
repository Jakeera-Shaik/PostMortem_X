import os
import re
import json
import uuid
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query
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
DEFAULT_BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "postmortem-x")
BANK_ID = DEFAULT_BANK_ID
MODEL = "openai/gpt-oss-120b"

STATS_FILE = Path(__file__).parent / "stats.json"
SEEDED_INCIDENT_COUNTS = {
    "postmortem-x": 6,
    DEFAULT_BANK_ID: 6,
}
SUPPORTED_BANKS = [
    "postmortem-x",
    "payments-team",
    "platform-aks",
    "data-cosmos",
]

_state_lock = threading.Lock()


class IncidentQuery(BaseModel):
    alert_text: str
    bank_id: Optional[str] = None


class FeedbackPayload(BaseModel):
    incident_summary: str
    outcome: str  # "WORKED" or "FAILED"
    notes: str
    bank_id: Optional[str] = None


class ExportPostMortemPayload(BaseModel):
    alert_text: str
    recalled_memory: str = ""
    diagnosis_markdown: str = ""
    outcome: str = "PENDING"
    notes: str = ""
    bank_id: Optional[str] = None


def resolve_bank_id(bank_id: Optional[str]) -> str:
    cleaned = (bank_id or "").strip()
    if not cleaned:
        return DEFAULT_BANK_ID
    return re.sub(r"[^a-zA-Z0-9._-]", "-", cleaned)[:64] or DEFAULT_BANK_ID


def _default_bank_stats(bank_id: str) -> dict[str, int]:
    return {
        "seeded_incidents": SEEDED_INCIDENT_COUNTS.get(bank_id, 0),
        "repeated_mistakes_prevented": 0,
        "live_feedback_count": 0,
    }


def _default_state() -> dict[str, Any]:
    return {
        "banks": {
            DEFAULT_BANK_ID: _default_bank_stats(DEFAULT_BANK_ID),
        },
        "history": [],
        "latest_webhook": None,
    }


def _load_state() -> dict[str, Any]:
    if not STATS_FILE.exists():
        return _default_state()
    try:
        with STATS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _default_state()
        data.setdefault("banks", {})
        data.setdefault("history", [])
        data.setdefault("latest_webhook", None)
        if DEFAULT_BANK_ID not in data["banks"]:
            data["banks"][DEFAULT_BANK_ID] = _default_bank_stats(DEFAULT_BANK_ID)
        return data
    except Exception:
        return _default_state()


def _save_state(state: dict[str, Any]) -> None:
    tmp_path = STATS_FILE.with_suffix(".json.tmp")
    payload = json.dumps(state, indent=2, ensure_ascii=False)
    try:
        with tmp_path.open("w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp_path, STATS_FILE)
    except Exception:
        with STATS_FILE.open("w", encoding="utf-8") as f:
            f.write(payload)


def _ensure_bank(state: dict[str, Any], bank_id: str) -> dict[str, int]:
    banks = state.setdefault("banks", {})
    if bank_id not in banks or not isinstance(banks[bank_id], dict):
        banks[bank_id] = _default_bank_stats(bank_id)
    entry = banks[bank_id]
    entry.setdefault("seeded_incidents", SEEDED_INCIDENT_COUNTS.get(bank_id, 0))
    entry.setdefault("repeated_mistakes_prevented", 0)
    entry.setdefault("live_feedback_count", 0)
    return entry


_state = _load_state()
if not STATS_FILE.exists():
    with _state_lock:
        _save_state(_state)


def _record_prevented_mistake(bank_id: str) -> None:
    with _state_lock:
        entry = _ensure_bank(_state, bank_id)
        entry["repeated_mistakes_prevented"] += 1
        _save_state(_state)


def _record_feedback_event(
    bank_id: str,
    outcome: str,
    incident_summary: str,
    notes: str,
) -> dict[str, Any]:
    timestamp = datetime.now(timezone.utc).isoformat()
    item = {
        "id": uuid.uuid4().hex[:12],
        "timestamp": timestamp,
        "bank_id": bank_id,
        "outcome": outcome,
        "incident_summary": incident_summary,
        "notes": notes,
    }
    with _state_lock:
        entry = _ensure_bank(_state, bank_id)
        entry["live_feedback_count"] += 1
        history = _state.setdefault("history", [])
        history.insert(0, item)
        _state["history"] = history[:200]
        _save_state(_state)
    return item


def _save_latest_webhook(record: dict[str, Any]) -> None:
    with _state_lock:
        _state["latest_webhook"] = record
        _save_state(_state)


def smart_trim(text: str, max_chars: int = 3500) -> str:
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


def normalize_severity(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in {"SEV-1", "SEV1", "SEV0", "SEV-0", "P1", "CRITICAL"}:
        return "SEV-1"
    if raw in {"SEV-2", "SEV2", "P2", "HIGH", "ERROR", "WARNING"}:
        return "SEV-2"
    if raw in {"SEV-3", "SEV3", "SEV4", "SEV-4", "P3", "LOW", "INFO", "INFORMATIONAL"}:
        return "SEV-3"
    if "0" in raw or "1" in raw:
        return "SEV-1"
    if "3" in raw or "4" in raw:
        return "SEV-3"
    return "SEV-2"


def normalize_confidence(
    score_val: Any,
    label_val: Any,
    has_memory: bool,
) -> tuple[int, str]:
    try:
        score = int(round(float(score_val)))
    except Exception:
        score = 80 if has_memory else 15
    score = max(0, min(100, score))

    if not has_memory:
        score = min(score, 25)
        return score, "Low Match"

    raw_label = str(label_val or "").strip()
    if raw_label in {"High Match", "Partial Match", "Low Match"}:
        return score, raw_label
    if score >= 75:
        return score, "High Match"
    if score >= 45:
        return score, "Partial Match"
    return score, "Low Match"


def _has_failed_fix_warning(memory_text: str, memory_card: dict[str, Any]) -> bool:
    mem_upper = memory_text.upper()
    if "NO RELEVANT PAST INCIDENTS FOUND" in mem_upper:
        return False
    if "FAILED FIX" in mem_upper or "LIVE FEEDBACK (FAILED)" in mem_upper:
        return True
    failed_fix = str((memory_card or {}).get("failed_fix") or "").strip().lower()
    return bool(
        failed_fix
        and failed_fix not in {"n/a", "none", "unknown", "no failed fix recorded", "-"}
    )


def _safe_parse_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def _slugify_service(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]+", "-", (raw or "").strip().lower()).strip("-")
    return cleaned[:40] or "azure-service"


def _extract_service_from_alert(alert_text: str) -> str:
    match = re.search(
        r"\b([a-z][a-z0-9]*(?:-[a-z0-9]+)+)\b",
        alert_text.lower(),
    )
    if match:
        return _slugify_service(match.group(1))
    svc_match = re.search(r"service[:\s]+([a-zA-Z0-9._-]+)", alert_text, re.IGNORECASE)
    if svc_match:
        return _slugify_service(svc_match.group(1))
    return "azure-incident"


def parse_azure_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    schema_id = str(payload.get("schemaId") or "unknown")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    essentials = data.get("essentials") if isinstance(data.get("essentials"), dict) else {}
    alert_context = data.get("alertContext") if isinstance(data.get("alertContext"), dict) else {}

    # Extract target service name
    service = ""
    config_items = essentials.get("configurationItems")
    if isinstance(config_items, list) and config_items:
        service = str(config_items[0]).strip()
    if not service:
        target_ids = essentials.get("alertTargetIDs")
        if isinstance(target_ids, list) and target_ids:
            last_seg = str(target_ids[0]).rstrip("/").split("/")[-1]
            service = last_seg.strip()
    if not service:
        props = alert_context.get("properties")
        if isinstance(props, dict) and props.get("service"):
            service = str(props["service"]).strip()
    if not service:
        service = str(essentials.get("alertRule") or "azure-service").strip()

    raw_severity = str(essentials.get("severity") or "Sev2").strip()
    normalized_sev = normalize_severity(raw_severity)
    alert_rule = str(essentials.get("alertRule") or "Azure Monitor Alert").strip()
    monitor_condition = str(essentials.get("monitorCondition") or "Fired").strip()
    fired_at = str(essentials.get("firedDateTime") or datetime.now(timezone.utc).isoformat()).strip()
    description = str(essentials.get("description") or "").strip()

    # Extract condition details from alertContext when present
    condition_parts: list[str] = []
    cond_obj = alert_context.get("condition")
    if isinstance(cond_obj, dict):
        all_of = cond_obj.get("allOf")
        if isinstance(all_of, list):
            for c in all_of[:4]:
                if not isinstance(c, dict):
                    continue
                metric = c.get("metricName") or c.get("searchQuery") or c.get("criterionType") or ""
                op = c.get("operator") or ""
                threshold = c.get("threshold")
                metric_val = c.get("metricValue")
                piece = str(metric).strip()
                if op and threshold is not None:
                    piece += f" {op} {threshold}"
                if metric_val is not None:
                    piece += f" (current={metric_val})"
                if piece.strip():
                    condition_parts.append(piece.strip())

    cond_type = str(alert_context.get("conditionType") or "").strip()
    if not condition_parts and cond_type:
        condition_parts.append(cond_type)

    props_text = ""
    props = alert_context.get("properties")
    if isinstance(props, dict) and props:
        props_pairs = [f"{k}={v}" for k, v in list(props.items())[:6]]
        props_text = ", ".join(props_pairs)

    lines = [
        f"{service} [{normalized_sev} / {raw_severity}] Azure Monitor Alert: {alert_rule}",
        f"Monitor Condition: {monitor_condition}",
    ]
    if condition_parts:
        lines.append(f"Condition: {'; '.join(condition_parts)}")
    if description:
        lines.append(f"Description: {description}")
    if props_text:
        lines.append(f"Context: {props_text}")
    lines.append(f"Fired At: {fired_at}")

    return {
        "schema_id": schema_id,
        "service": service,
        "raw_severity": raw_severity,
        "severity": normalized_sev,
        "alert_rule": alert_rule,
        "monitor_condition": monitor_condition,
        "fired_at": fired_at,
        "condition": "; ".join(condition_parts) or monitor_condition,
        "description": description,
        "alert_text": "\n".join(lines),
    }


def run_diagnosis_pipeline(alert_text: str, bank_id: str) -> dict[str, Any]:
    processed_alert = smart_trim(alert_text, max_chars=3500)
    recall_query = alert_text[:1000]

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
                ),
            },
            {"role": "user", "content": processed_alert},
        ],
    ).choices[0].message.content

    # 2. Hindsight Recall
    recalled = hs.recall(bank_id=bank_id, query=recall_query)
    memory_text = pack_memories(recalled, max_chars=4500)
    has_memory = "NO RELEVANT PAST INCIDENTS FOUND" not in memory_text.upper()
    has_live_feedback = "LIVE FEEDBACK" in memory_text.upper()

    # 3. PostMortem-X (Memory ON) - returns structured JSON for rich UI cards
    grounded_raw = groq_client.chat.completions.create(
        model=MODEL,
        max_tokens=3000,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "You are PostMortem-X, an Azure Incident Response Copilot powered by Hindsight memory. "
                    "Return ONLY valid JSON with these exact keys:\n"
                    "{\n"
                    '  "severity": "SEV-1" | "SEV-2" | "SEV-3",\n'
                    '  "blast_radius": "Short 1-sentence impact summary (e.g., Checkout & payment processing degraded across AKS prod)",\n'
                    '  "confidence_score": 88,\n'
                    '  "confidence_label": "High Match" | "Partial Match" | "Low Match",\n'
                    '  "diagnosis_markdown": "Concise markdown diagnosis (under 220 words) highlighting past incident ID/date, what FAILED previously, any LIVE FEEDBACK from engineers, and exact winning fix commands inside fenced code blocks.",\n'
                    '  "memory_card": {\n'
                    '    "incident_id": "e.g. INC-2026-114 or LIVE FEEDBACK",\n'
                    '    "date": "e.g. Nov 12, 2026",\n'
                    '    "service": "e.g. payments-api",\n'
                    '    "failed_fix": "Short summary of what failed previously",\n'
                    '    "winning_fix": "Short summary of the winning fix"\n'
                    "  },\n"
                    '  "why_recalled": {\n'
                    '    "service": "matched service name",\n'
                    '    "error": "matched error code/symptom",\n'
                    '    "dependency": "matched Azure resource/dependency",\n'
                    '    "pattern": "matched failure pattern"\n'
                    "  }\n"
                    "}\n"
                    "Severity guide: SEV-1 = prod outage / 503 / payment or auth down / major throttling; "
                    "SEV-2 = degraded service / DLQ spikes / partial throttling; SEV-3 = low impact or non-urgent. "
                    "Confidence guide: if no relevant past incidents were found, set confidence_score 0-25 and confidence_label 'Low Match'."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"MEMORY BANK: {bank_id}\n\n"
                    f"ALERT:\n{processed_alert}\n\n"
                    f"RECALLED HINDSIGHT MEMORIES:\n{memory_text}"
                ),
            },
        ],
    ).choices[0].message.content

    parsed = _safe_parse_json(grounded_raw)
    memory_card = parsed.get("memory_card") if isinstance(parsed.get("memory_card"), dict) else {}
    why_recalled = parsed.get("why_recalled") if isinstance(parsed.get("why_recalled"), dict) else {}

    severity = normalize_severity(parsed.get("severity"))
    blast_radius = str(parsed.get("blast_radius") or "").strip() or (
        f"Service degradation impacting {memory_card.get('service') or _extract_service_from_alert(alert_text)}."
    )
    confidence_score, confidence_label = normalize_confidence(
        parsed.get("confidence_score"),
        parsed.get("confidence_label"),
        has_memory=has_memory,
    )

    prevented_mistake = _has_failed_fix_warning(memory_text, memory_card)
    if prevented_mistake:
        _record_prevented_mistake(bank_id)

    return {
        "bank_id": bank_id,
        "severity": severity,
        "blast_radius": blast_radius,
        "confidence_score": confidence_score,
        "confidence_label": confidence_label,
        "prevented_repeated_mistake": prevented_mistake,
        "stateless_response": baseline,
        "hindsight_response": parsed.get("diagnosis_markdown", ""),
        "memory_card": memory_card,
        "why_recalled": why_recalled,
        "has_live_feedback": has_live_feedback,
        "recalled_memories": memory_text,
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "default_bank_id": DEFAULT_BANK_ID,
        "supported_banks": SUPPORTED_BANKS,
        "model": MODEL,
    }


@app.get("/stats")
def get_stats(bank_id: Optional[str] = Query(default=None)):
    resolved = resolve_bank_id(bank_id)
    with _state_lock:
        entry = _ensure_bank(_state, resolved)
        recent_history = [
            h for h in _state.get("history", [])
            if h.get("bank_id") == resolved
        ][:25]
        return {
            "bank_id": resolved,
            "total_incidents_retained": entry["seeded_incidents"] + entry["live_feedback_count"],
            "repeated_mistakes_prevented": entry["repeated_mistakes_prevented"],
            "live_feedback_count": entry["live_feedback_count"],
            "seeded_incidents": entry["seeded_incidents"],
            "recent_history": recent_history,
        }


@app.get("/history")
def get_history(
    bank_id: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
):
    with _state_lock:
        items = _state.get("history", [])
        if bank_id and bank_id.strip():
            resolved = resolve_bank_id(bank_id)
            filtered = [h for h in items if h.get("bank_id") == resolved]
            return {"bank_id": resolved, "history": filtered[:limit]}
        return {"bank_id": "all", "history": items[:limit]}


@app.post("/diagnose")
def diagnose(req: IncidentQuery):
    if not req.alert_text.strip():
        raise HTTPException(status_code=400, detail="Alert text cannot be empty.")
    resolved_bank = resolve_bank_id(req.bank_id)
    try:
        return run_diagnosis_pipeline(req.alert_text, resolved_bank)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")


@app.post("/feedback")
def save_feedback(req: FeedbackPayload):
    notes = req.notes.strip()
    if len(notes) < 10:
        raise HTTPException(
            status_code=400,
            detail="Please enter a meaningful resolution note (at least 10 characters) so Hindsight can learn from it.",
        )
    outcome = req.outcome.strip().upper()
    if outcome not in {"WORKED", "FAILED"}:
        raise HTTPException(status_code=400, detail="Outcome must be 'WORKED' or 'FAILED'.")

    resolved_bank = resolve_bank_id(req.bank_id)
    try:
        summary = smart_trim(req.incident_summary, max_chars=800)
        trimmed_notes = smart_trim(notes, max_chars=1200)
        entry = f"LIVE FEEDBACK ({outcome}) | Incident: {summary} | Engineer Note: {trimmed_notes}"
        hs.retain(bank_id=resolved_bank, content=entry)
        history_item = _record_feedback_event(
            bank_id=resolved_bank,
            outcome=outcome,
            incident_summary=summary,
            notes=trimmed_notes,
        )
        return {
            "status": "saved_to_hindsight",
            "bank_id": resolved_bank,
            "entry": entry,
            "history_item": history_item,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")


@app.post("/export-postmortem")
def export_postmortem(req: ExportPostMortemPayload):
    if not req.alert_text.strip():
        raise HTTPException(status_code=400, detail="Alert text is required to generate a post-mortem report.")

    resolved_bank = resolve_bank_id(req.bank_id)
    trimmed_alert = smart_trim(req.alert_text, max_chars=2500)
    trimmed_memory = smart_trim(req.recalled_memory or "No recalled memory attached.", max_chars=2500)
    trimmed_diag = smart_trim(req.diagnosis_markdown or "No diagnosis generated yet.", max_chars=2500)
    trimmed_notes = smart_trim(req.notes.strip() or "No live engineer feedback recorded yet.", max_chars=1200)
    outcome = (req.outcome or "PENDING").strip().upper()

    service_slug = _extract_service_from_alert(req.alert_text)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    try:
        report_md = groq_client.chat.completions.create(
            model=MODEL,
            max_tokens=3000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are PostMortem-X, a Principal SRE writing an executive-ready Incident Post-Mortem Report "
                        "in clean Markdown. Do NOT wrap the whole document in triple backticks. "
                        "Include ALL 7 exact sections in this order:\n"
                        "## 1. Executive Summary & Severity\n"
                        "## 2. Incident Timeline\n"
                        "## 3. Root Cause Analysis\n"
                        "## 4. What Failed Previously (Dead Ends Avoided)\n"
                        "## 5. Final Winning Fix\n"
                        "## 6. Engineer Live Feedback Notes\n"
                        "## 7. Follow-Up Action Items\n"
                        "Include exact remediation commands inside fenced code blocks in section 5. "
                        "Ground strictly in the provided alert, Hindsight memories, diagnosis, and engineer notes; "
                        "if a detail is missing, explicitly state it as TBD/Pending rather than inventing facts."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Memory Bank: {resolved_bank}\n"
                        f"Generated At: {generated_at}\n"
                        f"Detected Service: {service_slug}\n"
                        f"Logged Outcome: {outcome}\n\n"
                        f"INCOMING ALERT:\n{trimmed_alert}\n\n"
                        f"RECALLED HINDSIGHT MEMORIES:\n{trimmed_memory}\n\n"
                        f"POSTMORTEM-X DIAGNOSIS:\n{trimmed_diag}\n\n"
                        f"ENGINEER LIVE FEEDBACK NOTES:\n{trimmed_notes}"
                    ),
                },
            ],
        ).choices[0].message.content.strip()

        filename = f"postmortem-{service_slug}-{today_str}.md"
        return {
            "markdown": report_md,
            "filename": filename,
            "service": service_slug,
            "date": today_str,
            "bank_id": resolved_bank,
            "outcome": outcome,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")


@app.post("/webhook/azure")
def webhook_azure(
    payload: dict[str, Any],
    bank_id: Optional[str] = Query(default=None),
):
    resolved_bank = resolve_bank_id(bank_id or payload.get("bank_id"))
    parsed_meta = parse_azure_webhook(payload)
    try:
        diagnosis = run_diagnosis_pipeline(parsed_meta["alert_text"], resolved_bank)
        received_at = datetime.now(timezone.utc).isoformat()
        webhook_meta = {
            **parsed_meta,
            "received_at": received_at,
            "bank_id": resolved_bank,
        }
        _save_latest_webhook({
            "available": True,
            "webhook_meta": webhook_meta,
            "alert_text": parsed_meta["alert_text"],
            "bank_id": resolved_bank,
            "diagnosis": diagnosis,
        })
        return {
            **diagnosis,
            "webhook_meta": webhook_meta,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")


@app.get("/webhook/latest")
def get_latest_webhook():
    with _state_lock:
        latest = _state.get("latest_webhook")
        if not latest:
            return {"available": False, "webhook": None}
        return {"available": True, "webhook": latest}
