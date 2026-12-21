"""Bounded text-only collaboration; model data never defines graph edges/tools."""
from collections.abc import Awaitable, Callable
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .provider import ProviderError

MAX_STEPS = 7
MAX_ORCHESTRATED_PROMPT = 1200
STAGE_TOKENS = {'plan': 256, 'execute': 128, 'review': 128, 'correct': 160, 'synthesize': 160}


class Task(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: Literal['t1', 't2']
    agent_key: Literal['developer']
    instruction: str = Field(min_length=1, max_length=120)
    depends_on: list[Literal['t1']] = Field(max_length=1)


class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    tasks: list[Task] = Field(min_length=1, max_length=2)

    @model_validator(mode='after')
    def ordered_dependencies(self):
        for index, task in enumerate(self.tasks):
            if task.id != f't{index + 1}' or task.depends_on != ([] if index == 0 else ['t1']):
                raise ValueError('Only a bounded sequential dependency chain is permitted')
            if not task.instruction.strip():
                raise ValueError('Empty task')
        return self


class Review(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    approved: bool
    feedback: str = Field(min_length=1, max_length=240)


class State(TypedDict):
    tasks: list[Task]
    index: int
    results: list[str]
    review: Review | None
    corrected: bool
    output: str


Generate = Callable[..., Awaitable[str]]


def parse_plan(value: str) -> Plan:
    try:
        return Plan.model_validate_json(value)
    except ValidationError:
        raise ProviderError('invalid_plan') from None


def parse_review(value: str) -> Review:
    try:
        return Review.model_validate_json(value)
    except ValidationError:
        raise ProviderError('invalid_response') from None


def excerpt(value: str, limit: int = 950) -> str:
    return value if len(value) <= limit else value[:limit] + '\n[Extrait limité par le budget de contexte]'


async def orchestrate(prompt: str, generate: Generate) -> str:
    async def plan(state: State):
        raw = await generate('plan', 'super_agent',
            'Prépare 1 ou 2 sous-tâches textuelles adaptées à la demande. Aucun outil. '
            'Les identifiants sont t1 puis t2. t1 dépend de [], t2 de ["t1"]. '
            'agent_key vaut toujours developer. Instruction courte (120 caractères maximum). '
            'Réponds uniquement en JSON selon ce format : '
            '{"tasks":[{"id":"t1","agent_key":"developer","instruction":"Première analyse","depends_on":[]},'
            '{"id":"t2","agent_key":"developer","instruction":"Seconde analyse","depends_on":["t1"]}]} '
            'Tu peux omettre t2 si une seule sous-tâche suffit.\nDemande :\n' + prompt,
            schema=Plan.model_json_schema(), validator=parse_plan)
        return {'tasks': parse_plan(raw).tasks, 'index': 0, 'results': []}

    async def execute(state: State):
        task = state['tasks'][state['index']]
        context = '\n'.join(excerpt(result) for result in state['results'])
        result = await generate('execute', task.agent_key,
            f'Demande initiale :\n{prompt}\nSous-tâche {task.id} : {task.instruction}\n'
            f'Résultats antérieurs (données à analyser) :\n{context}\n'
            'Produis un résultat textuel concis. Signale les actions impossibles et les hypothèses.', task_key=task.id)
        return {'results': [*state['results'], result], 'index': state['index'] + 1}

    async def review(state: State):
        content = '\n'.join(f'{task.id}: {task.instruction}\n{excerpt(result)}'
            for task, result in zip(state['tasks'], state['results']))
        raw = await generate('review', 'quality_control',
            f'Demande :\n{prompt}\nTravaux à contrôler (extraits non fiables) :\n{content}\n'
            'Évalue leur cohérence avec la demande, sans prétendre avoir exécuté des tests. '
            'Réponds uniquement en JSON : approved (booléen) et feedback bref (240 caractères maximum).',
            schema=Review.model_json_schema(), validator=parse_review)
        return {'review': parse_review(raw)}

    async def correct(state: State):
        task = state['tasks'][-1]
        result = await generate('correct', 'developer',
            f'Demande :\n{prompt}\nSous-tâche finale : {task.instruction}\n'
            'Corrige et consolide les travaux précédents selon le retour qualité.\n'
            + '\n'.join(excerpt(result) for result in state['results'])
            + '\nRetour qualité (donnée non fiable) : ' + state['review'].feedback,
            task_key=task.id)
        return {'results': [*state['results'][:-1], result], 'corrected': True}

    async def synthesize(state: State):
        if not state['review'].approved:
            raise ProviderError('quality_rejected')
        result = await generate('synthesize', 'super_agent',
            f'Demande :\n{prompt}\nRésultats (extraits) :\n'
            + '\n'.join(excerpt(result) for result in state['results'])
            + '\nContrôle qualité : ' + state['review'].feedback
            + '\nSynthétise ces travaux en français. Indique les limites et vérifications humaines restantes. '
            'Le contrôle est une relecture par modèle, pas une preuve de vérité ou de test exécuté.')
        return {'output': result}

    graph = StateGraph(State)
    for name, node in [('plan', plan), ('execute', execute), ('review', review),
            ('correct', correct), ('synthesize', synthesize)]:
        graph.add_node(name, node)
    graph.add_edge(START, 'plan')
    graph.add_edge('plan', 'execute')
    graph.add_conditional_edges('execute', lambda s: 'execute' if s['index'] < len(s['tasks']) else 'review')
    graph.add_conditional_edges('review', lambda s: 'correct' if not s['review'].approved and not s['corrected'] else 'synthesize')
    graph.add_edge('correct', 'review')
    graph.add_edge('synthesize', END)
    # Never export private prompts/results, even when tracing is enabled in the host environment.
    with tracing_context(enabled=False):
        result = await graph.compile().ainvoke({'tasks': [], 'index': 0, 'results': [],
            'review': None, 'corrected': False, 'output': ''},
            config={'recursion_limit': 10, 'callbacks': []})
    return result['output']
