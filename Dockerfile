FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml requirements.lock ./
COPY src ./src
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps . \
    && useradd --create-home vox && chown -R vox:vox /app
USER vox
EXPOSE 8000
CMD ["uvicorn", "vox.api:app", "--host", "0.0.0.0", "--port", "8000"]
