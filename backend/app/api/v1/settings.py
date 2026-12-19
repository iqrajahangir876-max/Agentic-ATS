from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...agents import llm
from ...audit.audit import log_event
from ...audit.erasure import get_retention_days
from ...auth.deps import get_current_user
from ...config import load_default_weights
from ...db import get_db
from ...models import AppSetting, User
from ...ranking.scoring import SUBSCORES, normalize_weights
from ...schemas import SettingsIn

router = APIRouter(prefix="/settings", tags=["settings"])


def get_weights(db: Session) -> dict:
    row = db.get(AppSetting, "weights")
    return normalize_weights(row.value) if row and row.value else normalize_weights(load_default_weights())


def _set(db: Session, key: str, value) -> None:
    row = db.get(AppSetting, key)
    if row:
        row.value = value
    else:
        db.add(AppSetting(key=key, value=value))


def current(db: Session) -> dict:
    rs = llm.runtime_settings()
    return {
        "weights": get_weights(db),
        "default_weights": normalize_weights(load_default_weights()),
        "subscores": SUBSCORES,
        "llm_enabled": rs["user_toggle"],
        "llm_key_present": rs["key_present"],
        "llm_active": rs["enabled"],
        "openrouter_model": rs["model"],
        "active_judge": llm.active_judge_id(),
        "retention_days": get_retention_days(db),
        "llm_status": llm.status(),
    }


@router.get("")
def read_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return current(db)


@router.put("")
def update_settings(body: SettingsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    changes = []
    if body.weights is not None:
        _set(db, "weights", normalize_weights(body.weights))
        changes.append("weights")
    if body.llm_enabled is not None:
        _set(db, "llm_enabled", body.llm_enabled)
        changes.append(f"llm_enabled={body.llm_enabled}")
    if body.openrouter_model:
        _set(db, "openrouter_model", body.openrouter_model.strip())
        llm.reset_breaker()
        changes.append(f"openrouter_model={body.openrouter_model.strip()}")
    if body.retention_days is not None:
        _set(db, "retention_days", body.retention_days)
        changes.append(f"retention_days={body.retention_days}")
    db.commit()
    log_event(db, user, "settings_update", "settings", None, ", ".join(changes))
    return current(db)


@router.post("/llm/test")
def test_llm(user: User = Depends(get_current_user)):
    """Send one tiny request to OpenRouter to check the key / credits / model (key never returned)."""
    llm.reset_breaker()
    rs = llm.runtime_settings()
    if not rs["enabled"]:
        return {"ok": False, "judge": llm.RULE_JUDGE_ID,
                "message": "LLM is off (no OPENROUTER_API_KEY in .env or disabled in settings). Rule-based judge in use."}
    try:
        r = llm.chat("Reply with JSON only.", 'Return {"ok": true}', max_tokens=20, retries=1)
        return {"ok": True, "judge": r.model_id, "latency_ms": round(r.latency_ms), "message": "OpenRouter reachable"}
    except Exception as exc:
        return {"ok": False, "judge": llm.RULE_JUDGE_ID, "message": f"LLM unavailable, using rule-based fallback: {exc}"}
