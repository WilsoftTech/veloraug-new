# The API's image, used locally (infra/compose.local.yaml) and on the server
# (infra/compose.prod.yaml).
# No platform is set, so Docker builds for the machine it runs on.
FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Debian's security updates released since the base image was built.
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/api

# Copied before the code, so changing the code does not reinstall packages.
# pip is removed once they're in: nothing runs it here, and it carries its
# own copies of urllib3, msgpack and setuptools, which the audit would flag.
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && pip uninstall --yes pip

COPY app ./app

# The files above stay owned by root, so this user can read but not change them.
RUN useradd --system --no-create-home --shell /usr/sbin/nologin veloraug
RUN install -d -o veloraug -g veloraug -m 700 /var/lib/veloraug-payments
USER veloraug

EXPOSE 8000

# 0.0.0.0 lets connections from outside the container reach Uvicorn. Which
# computers can reach the container is decided where the port is published.
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
