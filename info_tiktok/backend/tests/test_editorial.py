from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.ai.contracts import AnalysisOutput, ScriptOutput
from app.ai.provider import AIProvider, strict_schema
from app.core.errors import EditorialError, ProviderUnavailable
from app.models import EventArticle, NewsEvent, Organization, Source
from app.repositories.articles import store_article
from app.scrapers.base import CollectedArticle
from app.services.analysis import analyze_event, validate_evidence
from app.services.clustering import cluster_event, cosine_similarity
from app.services.scoring import (
    SourceSignal,
    calculate_confidence_score,
    calculate_importance_score,
)
from app.services.scripts import generate_script


class MockAI(AIProvider):
    """Explicit test double, never selected in production."""

    def __init__(self, output=None):
        self.output = output

    async def structured(self, prompt, payload, contract):
        return contract.model_validate(self.output)

    async def embeddings(self, texts):
        return [[1.0, 0.0] for text in texts]


def analysis(ids):
    return AnalysisOutput.model_validate(
        {
            "classification": {
                "category": "diplomacy",
                "region": "Europe",
                "countries": ["FR"],
                "entities": [{"name": "France", "type": "country", "importance": 70}],
                "sensitive": False,
                "urgency": 30,
                "geopolitical_impact": 60,
            },
            "fact_check": {
                "confirmed_facts": [
                    {"text": "Une réunion est annoncée.", "article_ids": ids}
                ],
                "official_statements": [],
                "claims": [],
                "disputed_information": [],
                "unknown_information": ["Date à préciser."],
                "estimates": [],
                "opinions": [],
            },
            "summary": {
                "headline": "Une réunion annoncée",
                "what_happened": "Une réunion est annoncée.",
                "where": "France",
                "when": "Date inconnue",
                "who": ["France"],
                "why_it_matters": "Échanges diplomatiques.",
                "context": "Discussions.",
                "sources": ids,
            },
        }
    )


def add_article(db, source, url="https://example.org/a"):
    identifier = store_article(
        db,
        source.id,
        CollectedArticle.model_validate(
            {
                "title": "Réunion annoncée",
                "url": url,
                "raw_content": "Une réunion est annoncée.",
            }
        ),
    )
    db.commit()
    return identifier


def test_cosine_validates_vectors():
    assert cosine_similarity([1, 0], [1, 0]) == 1
    assert cosine_similarity([1, 0], [0, 1]) == 0
    assert cosine_similarity([0, 0], [1, 0]) == 0
    for left, right in [([1], [1, 2]), ([float("nan")], [1])]:
        with pytest.raises(ValueError):
            cosine_similarity(left, right)


async def test_semantic_merge_and_tenant_boundary(db, source):
    add_article(db, source)
    first = db.scalar(select(NewsEvent))
    await cluster_event(db, first, MockAI())
    add_article(db, source, "https://example.org/b")
    second = db.scalar(select(NewsEvent).where(NewsEvent.id != first.id))
    target = await cluster_event(db, second, MockAI())
    assert target.id == first.id and second.status == "merged"
    db.flush()
    assert (
        len(
            db.scalars(
                select(EventArticle).where(EventArticle.event_id == first.id)
            ).all()
        )
        == 2
    )
    db.add(Organization(id=2, name="Other"))
    db.flush()
    other = Source(name="Other", url="https://other.org", organization_id=2)
    db.add(other)
    db.commit()
    add_article(db, other, "https://other.org/a")
    foreign = db.scalar(select(NewsEvent).where(NewsEvent.organization_id == 2))
    assert (await cluster_event(db, foreign, MockAI())).id == foreign.id


def test_republished_agency_and_unknown_citations_are_rejected():
    dossier = {
        "articles": [
            {"id": 1, "independence_group": "same", "source_type": "rss"},
            {"id": 2, "independence_group": "same", "source_type": "rss"},
        ]
    }
    with pytest.raises(EditorialError, match="independent"):
        validate_evidence(analysis([1, 2]), dossier)
    with pytest.raises(EditorialError, match="unknown"):
        validate_evidence(analysis([1, 99]), dossier)


def test_scores_distinguish_independence_and_impact():
    a, b = SourceSignal("one", 90), SourceSignal("two", 90)
    assert calculate_confidence_score([a, a], 1, 0) < calculate_confidence_score(
        [a, b], 1, 0
    )
    assert calculate_confidence_score([a, b], 0, 0) == 0
    assert calculate_confidence_score([a, b], 1, 2) < 40
    assert calculate_importance_score(
        [a], 95, datetime.now(UTC)
    ) > calculate_importance_score([a], 10, None)


async def test_uncorroborated_claim_never_becomes_verified(db, source):
    identifier = add_article(db, source)
    event = db.scalar(select(NewsEvent))
    output = analysis([identifier]).model_dump()
    output["fact_check"]["confirmed_facts"] = []
    output["fact_check"]["claims"] = [
        {"text": "Le média annonce une réunion.", "article_ids": [identifier]}
    ]
    await analyze_event(db, event, MockAI(output))
    db.commit()
    assert (
        event.status == "uncertain" and event.sensitive and event.confidence_score == 0
    )


async def test_script_structure_and_no_invented_numbers(db, source):
    identifier = add_article(db, source)
    event = db.scalar(select(NewsEvent))
    event.analysis = analysis([identifier]).model_dump()
    event.status = "developing"
    output = {
        "hook_a": "Une réunion se prépare.",
        "hook_b": "Que sait-on des discussions ?",
        "hook_c": "Le point sur les échanges.",
        "introduction": (
            "Selon les médias, une rencontre est annoncée. "
            "Les détails doivent encore être confirmés."
        ),
        "body": (
            "Cette annonce concerne les échanges diplomatiques. "
            "Les sources disponibles décrivent une préparation, "
            "mais elles ne permettent pas de conclure à un accord. "
            "Il faut distinguer cette annonce d'un résultat concret. "
            "Le contexte exact reste à préciser."
        ),
        "conclusion": (
            "Nous suivrons les prochaines déclarations "
            "et les confirmations indépendantes."
        ),
        "title": "Réunion annoncée",
        "caption": "Un point factuel.",
        "hashtags": ["#diplomatie"],
        "scenes": [
            {
                "scene": 1,
                "duration": 30,
                "text": "Une réunion annoncée",
                "visual_query": "diplomatie",
                "type": "text",
            }
        ],
    }
    script = await generate_script(db, event, 30, "fr", MockAI(output))
    assert len(script.hooks) == 3 and script.version == 1
    output["body"] += " Un accord de 999 milliards est conclu."
    with pytest.raises(EditorialError, match="numbers"):
        await generate_script(db, event, 30, "fr", MockAI(output))


def test_structured_json_schema():
    schema = strict_schema(ScriptOutput.model_json_schema())
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])


async def test_unconfigured_provider_reports_failure(monkeypatch):
    from app.ai.provider import OpenAIProvider
    from app.core.config import get_settings

    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(ProviderUnavailable, match="OPENAI_API_KEY"):
        await OpenAIProvider().embeddings(["test"])
    get_settings.cache_clear()
