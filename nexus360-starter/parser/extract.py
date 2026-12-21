"""Internal service. Each request runs in a fresh resource-limited process."""
import io
import json
import os
import re
import resource
import signal
import subprocess
import sys
import tempfile
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from defusedxml.ElementTree import fromstring

MAX_BYTES = 8 * 1024 * 1024


def office(data, kind):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        files = book.infolist()
        if len(files) > 400 or sum(f.file_size for f in files) > 16_000_000:
            raise ValueError()
        names = book.namelist()
        if len(set(names)) != len(names) or any('vbaproject' in n.lower() for n in names):
            raise ValueError()

        def xml(name):
            return fromstring(book.read(name), forbid_dtd=True)

        if kind == 'docx':
            root = xml('word/document.xml')
            return '\n'.join(''.join(t.text or '' for t in p.findall('.//{*}t'))
                             for p in root.findall('.//{*}p'))
        if kind == 'odt':
            return '\n'.join(''.join(p.itertext()) for p in xml('content.xml').iter()
                             if p.tag.split('}')[-1] in ('p', 'h'))
        if kind == 'pptx':
            slides = sorted(int(m[1]) for n in names if (m := re.fullmatch(r'ppt/slides/slide(\d+)\.xml', n)))
            return '\n'.join(f'Diapositive {i}\n' + '\n'.join(
                t.text or '' for t in xml(f'ppt/slides/slide{i}.xml').findall('.//{*}t')) for i in slides)
        strings = []
        if 'xl/sharedStrings.xml' in names:
            strings = [''.join(item.itertext()) for item in xml('xl/sharedStrings.xml')]
        rows = []
        for name in sorted(names):
            if not re.fullmatch(r'xl/worksheets/sheet\d+\.xml', name):
                continue
            rows.append(name)
            for row in xml(name).findall('.//{*}row'):
                cells = []
                for cell in row.findall('{*}c'):
                    value = cell.findtext('{*}v', '')
                    if cell.get('t') == 's':
                        value = strings[int(value)]
                    if cell.get('t') == 'inlineStr':
                        value = ''.join(cell.itertext())
                    cells.append(cell.get('r', '') + '=' + value)
                rows.append(' | '.join(cells))
        return '\n'.join(rows)


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL).decode('utf-8')


def ocr(path):
    return run('tesseract', path, 'stdout', '-l', 'fra+eng', '--psm', '6')


def extract(data, kind):
    if kind in ('docx', 'odt', 'xlsx', 'pptx'):
        return office(data, kind), False
    if kind in ('txt', 'md', 'csv'):
        return data.decode('utf-8-sig'), False
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'input'
        path.write_bytes(data)
        if kind in ('png', 'jpg', 'jpeg'):
            if not data.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')):
                raise ValueError()
            return ocr(path), True
        if kind != 'pdf' or not data.startswith(b'%PDF-'):
            raise ValueError()
        pages = int(re.search(r'(?m)^Pages:\s+(\d+)', run('pdfinfo', path))[1])
        if not 1 <= pages <= 40:
            raise ValueError()
        text = run('pdftotext', '-enc', 'UTF-8', path, '-').split('\f')
        result = []
        scanned = False
        for index in range(pages):
            body = text[index].strip()
            if not body:
                scanned = True
                page = str(index + 1)
                prefix = str(path) + '-scan'
                run('pdftoppm', '-f', page, '-l', page, '-singlefile', '-scale-to', '1800', '-png', path, prefix)
                body = ocr(prefix + '.png').strip()
            result.append(f'Page {index+1}\n{body}')
        if not any(len(p.split('\n', 1)[1]) for p in result):
            raise ValueError()
        return '\n\n'.join(result), scanned


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= MAX_BYTES:
            return self.send_error(413)
        self.connection.settimeout(8)
        data = self.rfile.read(size)
        with subprocess.Popen([sys.executable, __file__, self.path[1:]], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True) as child:
            try:
                payload, _ = child.communicate(data, timeout=40)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
                return self.send_error(408)
            if child.returncode:
                return self.send_error(422)
        self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        HTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
    else:
        resource.setrlimit(resource.RLIMIT_AS, (350_000_000, 350_000_000))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16_000_000, 16_000_000))
        text, scanned = extract(sys.stdin.buffer.read(MAX_BYTES), sys.argv[1])
        if not 1 <= len(text.strip()) <= 120000:
            sys.exit(1)
        print(json.dumps({'text': text, 'ocr': scanned}, ensure_ascii=False))
