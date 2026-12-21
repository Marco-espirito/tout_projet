import pytest
import asyncio
from sqlalchemy.orm import sessionmaker
from app.super_agent.worker import run_once
from test_super_agent import ai_client, create, sign_in


@pytest.mark.parametrize('command', ['/rapport','/archive'])
def test_local_report_proposal(ai_client, command, tmp_path, monkeypatch):
    client, engine, settings, _ = ai_client
    assert engine.url.port == 55439 and engine.url.host == "127.0.0.1"
    sign_in(client)
    created = create(client, agent_key="super_agent", prompt=f"{command} Propose un rapport sur le vélo en une phrase de dix mots maximum.")
    created.raise_for_status()
    assert asyncio.run(run_once(session_factory=sessionmaker(bind=engine), settings=settings))
    result = client.get("/api/v1/super-agent/missions/" + created.json()["id"]).json()
    assert result["status"] == "succeeded", result["error_code"]
    actions = client.get("/api/v1/tools/actions").json()["items"]
    if not actions:
        from app.tools.proposals import ReportProposal
        from pydantic import ValidationError
        try:
            ReportProposal.model_validate_json(result['output'])
        except ValidationError as exc:
            raise AssertionError([e['type'] for e in exc.errors()]) from None
    assert len(actions) == 1 and actions[0]["status"] == "pending"

    if command == '/archive':
        from app.tools.archive_models import ArchiveIntent
        with sessionmaker(bind=engine)() as db:
            assert db.get(ArchiveIntent, actions[0]['id']).state == 'pending'

        monkeypatch.setenv('NEXUS_ARCHIVE_PATH', str(tmp_path / 'real-receiver.db'))
        url = '/api/v1/tools/actions/' + actions[0]['id']
        report = client.get(url).json()
        client.post(url+'/approve', json={'fingerprint': report['fingerprint']}).raise_for_status()
        archive = client.post(url+'/archive').json()
        confirmed = client.post(url+'/archive/approve', json={'fingerprint': archive['fingerprint']})
        confirmed.raise_for_status()
        assert confirmed.json()['state'] == 'stored'
