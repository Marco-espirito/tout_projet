from dataclasses import dataclass
from types import MappingProxyType
from fastapi import HTTPException


@dataclass(frozen=True)
class ToolSpec:
    key: str
    name: str
    description: str
    command: str
    proposal: str
    proposers: frozenset[str]
    version: int = 1


TOOLS = MappingProxyType({tool.key: tool for tool in (
    ToolSpec('mission.report', 'Rapport de mission', 'Prépare un rapport Markdown privé.',
             '/rapport', 'report.preview', frozenset({'super_agent'})),
    ToolSpec('report.archive', 'Archive locale', 'Propose une copie du rapport dans le volume privé des archives.',
             '/archive', 'archive.preview', frozenset({'super_agent'})),
)})


def requested_tool(profile: str, mode: str, prompt: str) -> ToolSpec | None:
    command = prompt.split(maxsplit=1)[:1]
    return next((spec for spec in TOOLS.values() if mode == 'single' and
                 profile in spec.proposers and command == [spec.command]), None)


def authorize(tool_key: str, principal: str = 'human') -> ToolSpec:
    if principal != 'human' or tool_key not in TOOLS:
        raise HTTPException(403, 'Tool is not permitted')
    return TOOLS[tool_key]
