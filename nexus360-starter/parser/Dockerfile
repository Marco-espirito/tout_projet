FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir defusedxml==0.7.1
ENV OMP_THREAD_LIMIT=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /parser
COPY extract.py .
USER 65534:65534
CMD ["python", "extract.py"]
