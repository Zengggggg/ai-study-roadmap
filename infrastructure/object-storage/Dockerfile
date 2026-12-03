# syntax=docker/dockerfile:1.7

FROM alpine:3.22.2 AS downloader

ARG TARGETARCH
ARG MINIO_RELEASE=RELEASE.2025-09-07T16-13-09Z
ARG MC_RELEASE=RELEASE.2025-08-13T08-35-41Z

RUN apk add --no-cache ca-certificates curl \
    && case "${TARGETARCH}" in \
        amd64) \
            MINIO_SHA256="7c5bd8512c6e966455b1d198209358b2d191c77a83ab377c4073281065fb855f"; \
            MC_SHA256="01f866e9c5f9b87c2b09116fa5d7c06695b106242d829a8bb32990c00312e891" \
            ;; \
        arm64) \
            MINIO_SHA256="5c83cd2cf151717ba0243f73e1c7802ff36e272b67144bdd7f1f7d684fd6f03d"; \
            MC_SHA256="14c8c9616cfce4636add161304353244e8de383b2e2752c0e9dad01d4c27c12c" \
            ;; \
        *) echo "Unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
    && curl --fail --location --silent --show-error \
        "https://github.com/minio/minio/releases/download/${MINIO_RELEASE}/minio.linux-${TARGETARCH}.${MINIO_RELEASE}" \
        --output /usr/local/bin/minio \
    && curl --fail --location --silent --show-error \
        "https://github.com/minio/mc/releases/download/${MC_RELEASE}/mc.linux-${TARGETARCH}.${MC_RELEASE}" \
        --output /usr/local/bin/mc \
    && echo "${MINIO_SHA256}  /usr/local/bin/minio" | sha256sum -c - \
    && echo "${MC_SHA256}  /usr/local/bin/mc" | sha256sum -c - \
    && chmod 0755 /usr/local/bin/minio /usr/local/bin/mc

FROM alpine:3.22.2 AS runtime

RUN apk add --no-cache ca-certificates \
    && addgroup --system --gid 10001 minio \
    && adduser --system --uid 10001 --ingroup minio --home /home/minio minio \
    && mkdir -p /data /home/minio/.mc \
    && chown -R minio:minio /data /home/minio

COPY --from=downloader /usr/local/bin/minio /usr/local/bin/minio
COPY --from=downloader /usr/local/bin/mc /usr/local/bin/mc

ENV HOME=/home/minio \
    MC_CONFIG_DIR=/home/minio/.mc

USER minio
EXPOSE 9000 9001
VOLUME ["/data"]

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=10 \
    CMD wget -q -O /dev/null http://127.0.0.1:9000/minio/health/live || exit 1

ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
