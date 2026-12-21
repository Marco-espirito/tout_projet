"""Only for the temporary Compose test networks and synthetic sources."""
import asyncio
from io import BytesIO

from sqlalchemy.orm import sessionmaker

from app.super_agent.worker import run_once
from app.super_agent.config import Settings
from test_super_agent import ai_client, create, sign_in


def test_formats(client):
    from docx import Document
    from pptx import Presentation
    from openpyxl import Workbook
    from odf.opendocument import OpenDocumentText
    from odf.text import P
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import ImageReader
    from PIL import Image, ImageDraw, ImageFont
    c, engine = client
    assert engine.url.database == 'research_recipe'
    sign_in(c)
    marker = 'HELLO NEXUS'
    doc = Document()
    doc.add_paragraph(marker)
    slides = Presentation()
    slides.slides.add_slide(slides.slide_layouts[0]).shapes.title.text = marker
    sheet = Workbook()
    sheet.active['A1'] = marker
    odt = OpenDocumentText()
    odt.text.addElement(P(text=marker))
    image = Image.new('RGB',(800,160),'white')
    ImageDraw.Draw(image).text((40,30),marker,fill='black',font=ImageFont.load_default(size=76))
    for ext, obj in [('docx',doc),('pptx',slides),('xlsx',sheet),('odt',odt),('png',image),('jpg',image),
                     ('pdf',None),('csv',None),('md',None),('txt',None)]:
        buffer = BytesIO()
        if obj is image:
            image.save(buffer,'JPEG' if ext=='jpg' else 'PNG')
        elif obj is not None:
            obj.save(buffer)
        elif ext == 'pdf':
            canvas = Canvas(buffer)
            canvas.drawString(40,700, marker)
            canvas.showPage()
            canvas.drawImage(ImageReader(image),30,400,500,100)
            canvas.save()
        else:
            buffer.write(marker.encode())
        res = c.post('/api/v1/research/document',content=buffer.getvalue(),headers={'X-Document-Name':'test.'+ext})
        assert res.status_code == 200, ext
        data = res.json()[0]
        assert marker in data['content'], ext
        if ext == 'pdf':
            assert data['provenance']['ocr'] and data['content'].count(marker)==2


def test_web_and_model(ai_client):
    c, engine, *_ = ai_client
    assert engine.url.database == 'research_recipe'
    sign_in(c)
    root = '/api/v1/research/'
    results = c.post(root+'search',json={'language':'fr','query':'Tesseract OCR'})
    results.raise_for_status()
    hit = results.json()[0]
    fetched = c.post(root+'article',json={'language':'fr','page':hit['page']})
    fetched.raise_for_status()
    row = fetched.json()[0]
    c.post('/api/v1/memory/notes/'+row['id']+'/confirm',json={'expected_hash':row['content_hash']}).raise_for_status()
    created = create(c,prompt='Résume la source en une seule phrase en citant [S1].',context_query='Tesseract')
    created.raise_for_status()
    settings = Settings(worker_enabled=True,ollama_url='http://host.docker.internal:11434')
    assert asyncio.run(run_once(session_factory=sessionmaker(bind=engine),settings=settings))
    result = c.get('/api/v1/super-agent/missions/'+created.json()['id']).json()
    assert result['status']=='succeeded', result['error_code']
    assert result['context_sources'][0]['provenance']['url']==hit['url']
    assert '[S1]' in result['output']

