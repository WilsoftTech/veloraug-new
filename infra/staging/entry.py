"""Staging only: runs a media module, as `python -m <module>` would, against
the local S3-compatible store instead of R2.

    python /srv/staging/entry.py app.media_worker
    python /srv/staging/entry.py app.media_reconcile --json

R2Settings accepts only an https://<account>.r2.cloudflarestorage.com
address, and that check stays as it is in the app. So here, and only here,
R2Settings() answers settings built from STAGING_S3_*, unchecked. The module
then runs as __main__ through runpy, exactly as `python -m` runs it in
production, so staging starts the worker the same way.
"""

import os
import runpy
import sys

import app.media_publisher as publisher
from pydantic import SecretStr

_Checked = publisher.R2Settings


def staging_settings():
    return _Checked.model_construct(
        endpoint=os.environ["STAGING_S3_ENDPOINT"],
        bucket=os.environ["STAGING_S3_BUCKET"],
        access_key_id=SecretStr(os.environ["STAGING_S3_ACCESS_KEY"]),
        secret_access_key=SecretStr(os.environ["STAGING_S3_SECRET_KEY"]),
    )


publisher.R2Settings = staging_settings

if __name__ == "__main__":
    module = sys.argv[1]
    sys.argv = [module, *sys.argv[2:]]
    runpy.run_module(module, run_name="__main__", alter_sys=True)
