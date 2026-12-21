"""Measured backend runtime data; no claim to observe the Windows host/Ollama RAM."""
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .auth import current_user
from .db import get_db
from .super_agent.models import Mission

router = APIRouter(prefix='/api/v1/system', tags=['Backend monitoring'])


def read_metric(path: str) -> str | None:
    # All callers below use fixed application paths; no client-supplied path.
    try:
        return Path(path).read_text(encoding='ascii')[:16384]
    except (OSError, UnicodeError):
        return None


def positive_int(value: str | None) -> int | None:
    try:
        result = int(value.strip())
        return result if result >= 0 else None
    except (ValueError, TypeError, AttributeError):
        return None


class RuntimeSampler:
    def __init__(self):
        self.lock = Lock()
        self.wall, self.cpu = time.monotonic(), time.process_time()
        self.last = None

    def sample(self):
        with self.lock:
            wall, cpu = time.monotonic(), time.process_time()
            elapsed = wall - self.wall
            if self.last is None or elapsed >= 1:
                percent = max(0, (cpu - self.cpu) / elapsed * 100) if elapsed > 0 else None
                self.wall, self.cpu = wall, cpu
                rss = None
                status = read_metric('/proc/self/status') or ''
                for line in status.splitlines():
                    if line.startswith('VmRSS:') and len(line.split()) >= 2:
                        size = positive_int(line.split()[1])
                        rss = size * 1024 if size is not None else None
                quota = (read_metric('/sys/fs/cgroup/cpu.max') or '').split()
                cores = None
                if len(quota) == 2:
                    amount, period = positive_int(quota[0]), positive_int(quota[1])
                    if amount is not None and period and amount > 0:
                        cores = amount / period
                self.last = {'measured_at': datetime.now(timezone.utc).isoformat(),
                    'scope': 'backend_runtime', 'sample_seconds': round(elapsed, 3),
                    'process_cpu_percent': round(percent, 2) if percent is not None else None,
                    'process_rss_bytes': rss, 'logical_cpus': os.cpu_count(),
                    'cgroup_memory_bytes': positive_int(read_metric('/sys/fs/cgroup/memory.current')),
                    'cgroup_memory_limit_bytes': positive_int(read_metric('/sys/fs/cgroup/memory.max')),
                    'cgroup_cpu_limit_cores': cores,
                    'host_windows_measured': False, 'ollama_memory_measured': False}
            return dict(self.last)


sampler = RuntimeSampler()


@router.get('/resources')
def resources(db: Session = Depends(get_db), user=Depends(current_user)):
    result = sampler.sample()
    counts = dict(db.execute(select(Mission.status, func.count()).where(
        Mission.status.in_(('queued', 'running', 'cancel_requested'))).group_by(Mission.status)).all())
    result['queue'] = {'pending': counts.get('queued', 0),
        'running': counts.get('running', 0) + counts.get('cancel_requested', 0)}
    return result
