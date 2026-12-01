FROM python:3.12-slim
WORKDIR /srv/api
COPY pyproject.toml .
RUN pip install --no-cache-dir .
COPY . .
ENV PYTHONPATH=/srv/api
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
