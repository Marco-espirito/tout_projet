import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1', 'host.docker.internal'}
MODEL_PATTERN = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._/-]*(?::[a-zA-Z0-9._-]+)?$')


@dataclass(frozen=True)
class Settings:
    ollama_url: str = 'http://127.0.0.1:11434'
    model: str = 'qwen2.5:3b'
    worker_enabled: bool = False
    timeout_seconds: int = 180
    read_timeout_seconds: int = 30
    num_ctx: int = 2048
    num_predict: int = 384
    global_queue_limit: int = 20
    per_user_queue_limit: int = 5

    def __post_init__(self):
        bounds = ((self.timeout_seconds, 1, 180), (self.read_timeout_seconds, 1, 30),
            (self.num_ctx, 256, 2048), (self.num_predict, 1, 384),
            (self.global_queue_limit, 1, 20), (self.per_user_queue_limit, 1, 5))
        if (not isinstance(self.worker_enabled, bool)
            or any(not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum
                for value, minimum, maximum in bounds)
            or self.per_user_queue_limit > self.global_queue_limit):
            raise ValueError('AI resource limits exceed the local safety budget')
        try:
            parsed = urlsplit(self.ollama_url)
            valid_port = parsed.port is None or 1 <= parsed.port <= 65535
        except ValueError:
            raise ValueError('Invalid local AI configuration') from None
        if (len(self.ollama_url) > 200 or parsed.scheme != 'http' or parsed.hostname not in LOCAL_HOSTS
            or parsed.username is not None or parsed.password is not None or not valid_port
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
            raise ValueError('Only a configured local Ollama endpoint is allowed')
        if (len(self.model) > 120 or not MODEL_PATTERN.fullmatch(self.model)
            or 'cloud' in self.model.lower()):
            raise ValueError('Only a local model is allowed')


def get_settings() -> Settings:
    return Settings(
        ollama_url=os.getenv('NEXUS_OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/'),
        model=os.getenv('NEXUS_OLLAMA_MODEL', 'qwen2.5:3b'),
        worker_enabled=os.getenv('NEXUS_AI_WORKER_ENABLED', 'false').lower() == 'true',
    )
