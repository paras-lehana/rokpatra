# The RokPatra server with saved readings: the site, the app, the rooms and the API. No model, no graphics card.
#   docker build -f deploy/Dockerfile -t rokpatra .        from the project folder
#   docker run --rm --read-only --cap-drop ALL -p 127.0.0.1:8770:8770 rokpatra
# The assistant door:  docker run --rm -i --entrypoint python rokpatra rokpatra_mcp.py
# deploy/Dockerfile.dockerignore names the only files that go in.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1
RUN useradd --system --uid 10001 --no-create-home patra
WORKDIR /srv
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
COPY . .
USER patra
EXPOSE 8770
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8770/api/v1/health', timeout=4)"]
ENTRYPOINT ["python", "-m", "server", "--host", "0.0.0.0", "--no-answers"]
