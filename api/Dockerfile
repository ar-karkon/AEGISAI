FROM python:3.12-slim
WORKDIR /srv/api
# set PIP_INDEX_URL in .env if pypi.org is not reachable from the server (docs/DEPLOY.md)
ARG PIP_INDEX_URL=https://pypi.org/simple
COPY pyproject.toml .
RUN pip install --no-cache-dir .
COPY . .
ENV PYTHONPATH=/srv/api
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
