FROM python:3.12-slim AS builder
WORKDIR /app
COPY runtime/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim

# Install tool binaries for validation pipeline
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl git nodejs npm \
    && curl -sfL https://raw.githubusercontent.com/aquasecurity/trivy/main/contrib/install.sh \
       | sh -s -- -b /usr/local/bin \
    && npm install -g typescript eslint \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

RUN addgroup --system app && adduser --system --group app
USER app
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=builder /usr/local/bin /usr/local/bin
COPY . .

RUN mkdir -p /tmp/workspace && chmod 777 /tmp/workspace

EXPOSE 8080
CMD ["python", "-m", "runtime.main"]
