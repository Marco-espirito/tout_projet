"""Only the worker supplies the profile, mission and owner."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


PROPOSAL_INSTRUCTION = (
    ' Si un rapport est demandé, propose sa préparation avec un objet JSON exact '
    '{"request":"report.preview","answer":"ta réponse en deux phrases courtes"}. '
    'Limite ta réponse à 80 mots. La création du rapport nécessite la validation du propriétaire. Sinon réponds en texte.'
)


class ReportProposal(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    request: Literal['report.preview']
    answer: str = Field(min_length=1, max_length=31000)


class ArchiveProposal(ReportProposal):
    request: Literal['archive.preview']


def proposal_contract(spec):
    return {'mission.report': ReportProposal, 'report.archive': ArchiveProposal}[spec.key]


def read_proposal(spec, output):
    if not output:
        return None
    try:
        proposal = proposal_contract(spec).model_validate_json(output)
    except ValidationError:
        return None
    return proposal if proposal.answer.strip() else None
