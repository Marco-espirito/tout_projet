import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.contracts import ScriptOutput
from app.ai.provider import AIProvider, load_prompt
from app.core.errors import EditorialError
from app.models import NewsEvent, Script
from app.services.analysis import event_dossier


async def generate_script(
    db: Session,
    event: NewsEvent,
    duration: int,
    language: str,
    provider: AIProvider,
    overrides: dict | None = None,
) -> Script:
    if not event.analysis or event.status in ("detected", "merged", "rejected"):
        raise EditorialError("Analyze the event before generating a script")
    output = await provider.structured(
        load_prompt("generate_tiktok_script", overrides)
        + "\n"
        + load_prompt("generate_visual_plan", overrides),
        {
            "analysis": event.analysis,
            "duration_target": duration,
            "language": language,
        },
        ScriptOutput,
    )
    full = "\n\n".join(
        [output.hook_a, output.introduction, output.body, output.conclusion]
    )
    target_words = {30: 70, 60: 130, 90: 190}[duration]
    if not target_words * 0.65 <= len(full.split()) <= target_words * 1.4:
        raise EditorialError("Script word count is outside the requested format")
    if abs(sum(scene.duration for scene in output.scenes) - duration) > 1:
        raise EditorialError("Visual plan duration does not match requested duration")
    dossier = event_dossier(db, event)
    facts_text = " ".join(a["text"] + " " + a["title"] for a in dossier["articles"])
    if set(re.findall(r"\d+(?:[.,]\d+)?", full)) - set(
        re.findall(r"\d+(?:[.,]\d+)?", facts_text)
    ):
        raise EditorialError("Script contains numbers absent from the evidence")
    version = (
        db.scalar(select(func.max(Script.version)).where(Script.event_id == event.id))
        or 0
    ) + 1
    script = Script(
        event_id=event.id,
        hook=output.hook_a,
        hooks=[output.hook_a, output.hook_b, output.hook_c],
        introduction=output.introduction,
        body=output.body,
        conclusion=output.conclusion,
        full_script=full,
        title=output.title,
        caption=output.caption
        + "\nSources : "
        + ", ".join(sorted({a["publisher"] for a in dossier["articles"]})),
        hashtags=output.hashtags,
        scenes=[scene.model_dump() for scene in output.scenes],
        duration_target=duration,
        language=language,
        version=version,
    )
    db.add(script)
    db.flush()
    return script
