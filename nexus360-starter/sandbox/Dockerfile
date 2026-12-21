FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libseccomp2 && rm -rf /var/lib/apt/lists/* \
    && pip install --only-binary=:all: --no-cache-dir quickjs-ng==0.18.0.2 \
    && install -d -m 700 -o 1000 -g 1000 /ipc
WORKDIR /runner
COPY runner.py .
USER 1000:1000
CMD ["python","-I","-B","runner.py"]
