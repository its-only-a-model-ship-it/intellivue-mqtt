FROM python:3.12-slim

# git is needed at build time to install the intellipy git dependency.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir .

RUN useradd --create-home --shell /usr/sbin/nologin intellivue
USER intellivue

ENTRYPOINT ["intellivue-mqtt"]
