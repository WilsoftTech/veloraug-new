# The API's image, used locally (infra/compose.local.yaml) and on the server
# (infra/compose.prod.yaml).
# No platform is set, so Docker builds for the machine it runs on.
#
# On Wolfi, a minimal Linux for containers whose packages are patched within
# days: none of Debian's system tools the API never uses, and so none of
# their vulnerabilities. See "Container package audit" in infra/README.md.
# The base is pinned by digest (amd64 and arm64); its packages are upgraded
# as the image builds, so each build takes Wolfi's latest fixes.
ARG WOLFI=cgr.dev/chainguard/wolfi-base@sha256:37b0731176b66bf79b928f00b7f0c650d18c633a862ac6b131eef58d2072e709

# --- Packages: installed with pip here, which the final image doesn't carry.
FROM ${WOLFI} AS packages
RUN apk add --no-cache python-3.13 py3.13-pip
COPY requirements.txt /tmp/requirements.txt
RUN python3.13 -m venv --without-pip /opt/venv \
    && python3.13 -m pip --python /opt/venv/bin/python install \
       --no-cache-dir --disable-pip-version-check -r /tmp/requirements.txt

# --- The API.
FROM ${WOLFI}
# wolfi-base pins each of its packages to an exact version in
# /etc/apk/world (glibc-2.44=2.44-r31), and apk upgrade never moves past a
# pin. Dropping the pins first is what lets the upgrade take Wolfi's fixes.
RUN sed -i 's/[=<>~].*$//' /etc/apk/world \
    && apk upgrade --no-cache && apk add --no-cache python-3.13

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY --from=packages /opt/venv /opt/venv

WORKDIR /srv/api
COPY app ./app

# The files above stay owned by root, so this user can read but not change
# them. UID and GID 999, as on the Debian image before, so the payment queue's
# volume, already owned by 999, stays writable.
RUN addgroup -S -g 999 veloraug \
    && adduser -S -D -H -u 999 -G veloraug -s /sbin/nologin veloraug \
    && install -d -o veloraug -g veloraug -m 700 /var/lib/veloraug-payments
USER veloraug

EXPOSE 8000

# 0.0.0.0 lets connections from outside the container reach Uvicorn. Which
# computers can reach the container is decided where the port is published.
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
