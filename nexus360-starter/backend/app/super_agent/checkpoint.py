"""Server-validated text checkpoints, never arbitrary serialized graph state."""
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json

from .config import Settings
from .models import MissionStep
from .orchestration import MAX_STEPS, STAGE_TOKENS, Plan, Review, orchestrate
from .provider import ProviderError
from .registry import PROFILES

MAX_RESUMES = 2
WORKFLOW_VERSION = 'bounded-text-v1'


def workflow_signature(settings: Settings) -> str:
    contract = {'version': WORKFLOW_VERSION, 'model': settings.model,
        'num_ctx': settings.num_ctx, 'num_predict': settings.num_predict,
        'timeout_seconds': settings.timeout_seconds, 'max_steps': MAX_STEPS, 'max_resumes': MAX_RESUMES,
        'stages': STAGE_TOKENS, 'plan': Plan.model_json_schema(), 'review': Review.model_json_schema(),
        'profiles': {key: profile.system_prompt for key, profile in PROFILES.items()}}
    return hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class SavedStep:
    id: str
    position: int
    phase: str
    agent_key: str
    task_key: str | None
    instruction: str
    output: str
    started_at: datetime
    finished_at: datetime
    reused_from_step_id: str | None

    @classmethod
    def from_row(cls, row: MissionStep):
        if (row.status != 'succeeded' or not row.output or not row.output.strip()
                or len(row.output) > 32000 or row.finished_at is None):
            raise ProviderError('configuration_error')
        return cls(row.id, row.position, row.phase, row.agent_key, row.task_key,
            row.instruction, row.output, row.started_at, row.finished_at, row.reused_from_step_id)


def saved_prefix(rows: list[MissionStep]) -> list[SavedStep]:
    if not rows or len(rows) > MAX_STEPS:
        raise ProviderError('configuration_error')
    prefix: list[SavedStep] = []
    for index, row in enumerate(rows):
        if row.position != index + 1:
            raise ProviderError('configuration_error')
        if row.status != 'succeeded':
            if index != len(rows) - 1 or row.status != 'failed':
                raise ProviderError('configuration_error')
            break
        prefix.append(SavedStep.from_row(row))
    if not prefix:
        raise ProviderError('configuration_error')
    return prefix


class ReplayCursor:
    def __init__(self, steps: list[SavedStep]):
        self.steps, self.index = steps, 0
        if [step.position for step in steps] != list(range(1, len(steps) + 1)):
            raise ProviderError('configuration_error')

    def take(self, phase: str, agent_key: str, prompt: str, *, task_key=None, validator=None) -> str | None:
        if self.index >= len(self.steps):
            return None
        step = self.steps[self.index]
        if (step.phase, step.agent_key, step.instruction, step.task_key) != (phase, agent_key, prompt, task_key):
            raise ProviderError('configuration_error')
        if validator is not None:
            try:
                validator(step.output)
            except ProviderError:
                raise ProviderError('configuration_error') from None
        self.index += 1
        return step.output

    def assert_consumed(self):
        if self.index != len(self.steps):
            raise ProviderError('configuration_error')


class _PendingInference(Exception):
    pass


async def verify_checkpoint(prompt: str, steps: list[SavedStep]) -> bool:
    """Replay the fixed graph without a provider. Return True if calls remain."""
    cursor = ReplayCursor(steps)
    async def replay(phase, agent_key, instruction, *, task_key=None, validator=None, schema=None):
        result = cursor.take(phase, agent_key, instruction, task_key=task_key, validator=validator)
        if result is None:
            raise _PendingInference()
        return result
    try:
        await orchestrate(prompt, replay)
    except _PendingInference:
        cursor.assert_consumed()
        return True
    cursor.assert_consumed()
    return False
