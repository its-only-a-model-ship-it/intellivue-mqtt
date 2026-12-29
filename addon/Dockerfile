FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl git jq \
    && rm -rf /var/lib/apt/lists/*

# Install the bridge from its git repository. Pin to a release tag so the
# add-on is reproducible. Adjust the repository URL to your fork/account.
RUN pip install --no-cache-dir \
    "git+https://github.com/its-only-a-model-ship-it/intellivue-mqtt.git@v0.2.1"

COPY run.sh /
RUN chmod a+x /run.sh

CMD ["/run.sh"]
