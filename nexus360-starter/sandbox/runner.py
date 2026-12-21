"""One disposable, syscall-restricted child per batch. Only the parent owns the socket."""
import ctypes
import errno
import json
import os
import resource
import socketserver
import subprocess
import sys

import quickjs

SOCKET = '/ipc/runner.sock'


def restrict():
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_AS, (120_000_000, 120_000_000))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    lib = ctypes.CDLL('libseccomp.so.2')
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    policy = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not policy:
        raise RuntimeError()
    for name in ('write', 'close', 'fstat', 'brk', 'mmap', 'mremap', 'munmap', 'madvise',
                 'clock_gettime', 'gettimeofday', 'getrusage', 'times', 'getrandom',
                 'rt_sigaction', 'rt_sigprocmask', 'rt_sigreturn', 'exit', 'exit_group'):
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if number < 0 or lib.seccomp_rule_add(policy, 0x7fff0000, number, 0):
            raise RuntimeError()
    if lib.seccomp_load(policy):
        raise RuntimeError()


def execute(ctx, code, value):
    ctx.set_memory_limit(16 * 1024 * 1024)
    ctx.set_max_stack_size(256 * 1024)
    ctx.set_time_limit(0.2)
    try:
        # Capture the JSON primitives before running any user expression.
        invoke = ctx.eval("""(() => {
            const parse = JSON.parse, stringify = JSON.stringify, finite = Number.isFinite;
            return (fn, input) => {
                const value = fn(parse(input));
                if (value && typeof value.then === 'function') return undefined;
                return stringify(value, (key, item) => {
                    if (typeof item === 'number' && !finite(item)) throw new TypeError();
                    return item;
                });
            };
        })()""")
        ctx.eval('"use strict";\n' + code)
        output = invoke(ctx.eval('solve'), json.dumps(value))
        if not isinstance(output, str) or len(output.encode()) > 4096:
            return {'error':'invalid_output'}
        result = json.loads(output)
        if '\\u0000' in output:
            return {'error':'invalid_output'}
        json.dumps(result, ensure_ascii=False).encode()
        return {'value':result}
    except (quickjs.JSException, ValueError, RecursionError, UnicodeError) as exc:
        reason = str(exc).split(':',1)[0]
        if 'interrupted' in str(exc):
            return {'error':'timeout'}
        return {'error':reason if reason in ('SyntaxError','ReferenceError','TypeError','RangeError') else 'runtime'}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        line = self.rfile.readline(100001)
        if not line.endswith(b'\n'):
            return
        try:
            child = subprocess.run([sys.executable,'-I','-B',__file__,'job'], input=line,
                capture_output=True, timeout=3, env={}, check=True)
            data = child.stdout
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            data = b'{"error":"interrupted"}'
        self.wfile.write(data)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        os.umask(0o077)
        if os.path.exists(SOCKET):
            os.unlink(SOCKET)
        with socketserver.UnixStreamServer(SOCKET, Handler) as server:
            server.serve_forever()
    else:
        job = json.loads(sys.stdin.buffer.read(100001))
        if not 1 <= len(job['inputs']) <= 8 or len(job['code']) > 12000:
            sys.exit(1)
        contexts = [quickjs.Context() for _ in job["inputs"]]
        restrict()
        print(json.dumps([execute(ctx, job['code'], value) for ctx, value in zip(contexts, job['inputs'])], allow_nan=False))
