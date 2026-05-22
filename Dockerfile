FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /research_workspace

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    procps \
    && rm -rf /var/lib/apt/lists/*

COPY config/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY wednesday_core.py wednesday_brain.py ./
COPY scripts/ ./scripts/
COPY plots/ ./plots/
COPY *.csv ./
COPY *.json ./

RUN useradd --create-home --uid 8888 research_user && \
    chown -R research_user:research_user /research_workspace

USER research_user

EXPOSE 8080

CMD ["python", "wednesday_core.py"]