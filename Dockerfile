# Glama / stdio smoke: MCP server with no target database configured.
FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends unixodbc unixodbc-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY config/ config/
COPY db_mcp/ db_mcp/

RUN pip install --no-cache-dir .

ENV DB_MCP_HOME=/data \
    DB_MCP_INFRA_SOURCE=db \
    DB_MCP_TRANSPORT=stdio \
    DB_MCP_ADMIN_SIDECAR=0

RUN mkdir -p /data/data \
    && python -c "from cryptography.fernet import Fernet; k=Fernet.generate_key().decode(); open('/data/.env','w').write(f'DB_MCP_CREDS_KEY={k}\n')"

LABEL io.modelcontextprotocol.server.name="io.github.ergurjeetgrewal/multi-dbs-mcp"

ENTRYPOINT ["multi-dbs-mcp", "--transport", "stdio"]