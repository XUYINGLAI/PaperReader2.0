ARG NODE_IMAGE=node:22-bookworm-slim
ARG NGINX_IMAGE=nginx:1.28-alpine

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS babeldoc-native
ENV CARGO_HOME=/usr/local/cargo
WORKDIR /build
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 update \
    && apt-get -o Acquire::Retries=3 install -y --no-install-recommends ca-certificates curl gcc libc6-dev make pkg-config \
    && rm -rf /var/lib/apt/lists/*
ARG BABELDOC_RUST_MIRROR=https://static.rust-lang.org
RUN set -eu; \
    target="$(uname -m)-unknown-linux-gnu"; \
    release="dist/2026-05-28"; \
    for component in rustc rust-std cargo; do \
        archive="$component-1.96.0-$target.tar.xz"; \
        curl --fail --silent --show-error --location --retry 3 --output "$archive.sha256" \
            "https://static.rust-lang.org/$release/$archive.sha256"; \
        curl --fail --silent --show-error --location --retry 3 --output "$archive" \
            "${BABELDOC_RUST_MIRROR%/}/$release/$archive"; \
        sha256sum -c "$archive.sha256"; \
        python3 -m tarfile -e "$archive"; \
        "${archive%.tar.xz}/install.sh" --prefix=/usr/local --disable-ldconfig; \
        rm -rf "$archive" "$archive.sha256" "${archive%.tar.xz}"; \
    done
RUN curl --fail --location --retry 3 --output babeldoc.tar.gz \
    https://files.pythonhosted.org/packages/9c/47/e8f94cbc6703b801f4c43d33322e2fff81ac11f00427f5169d8a6f136a49/babeldoc-0.7.1.tar.gz \
    && echo "05a27d19e0b02e6afb4ca2946fa6fe7b431658d534628de33afd10d93d888b34  babeldoc.tar.gz" | sha256sum -c - \
    && tar -xzf babeldoc.tar.gz --strip-components=1
RUN apt-get -o Acquire::Retries=3 update \
    && apt-get -o Acquire::Retries=3 install -y --no-install-recommends zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*
COPY deploy/babeldoc_stream_capture.py /tmp/babeldoc_stream_capture.py
RUN python3 /tmp/babeldoc_stream_capture.py
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/root/.cache/uv \
    CARGO_BUILD_JOBS=4 uvx --from maturin==1.15.0 maturin build --locked --release --features stage-capture \
    --interpreter /usr/local/bin/python3 --compatibility linux --out /wheels

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS backend
WORKDIR /app
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy PAPER_READER_DATA_DIR=/data
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 update \
    && apt-get -o Acquire::Retries=3 install -y --no-install-recommends libglib2.0-0 libgl1 libgomp1 libxext6 libsm6 libxrender1 libfreetype6 \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
COPY vendor/PDFMathTranslate-next ./vendor/PDFMathTranslate-next
RUN uv sync --locked --no-dev --no-editable
RUN --mount=type=bind,from=babeldoc-native,source=/wheels,target=/wheels \
    uv pip install --python .venv/bin/python --no-deps --reinstall /wheels/babeldoc-0.7.1-*.whl \
    && .venv/bin/python -c "from importlib.metadata import version; from babeldoc import _rust_il; assert version('babeldoc') == '0.7.1' and _rust_il.stage_capture_enabled()"
COPY backend ./backend
CMD ["/app/.venv/bin/uvicorn", "--app-dir", "backend", "paper_reader.main:app", "--host", "0.0.0.0", "--port", "8018", "--workers", "1"]

FROM ${NODE_IMAGE} AS frontend-build
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM ${NGINX_IMAGE} AS frontend
COPY deploy/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=frontend-build /ui/dist /usr/share/nginx/html

