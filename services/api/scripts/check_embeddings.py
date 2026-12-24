"""Checks the OpenAI key for AI search with one tiny, real request.

Run by the project owner, from services/api, with a development key in the
terminal only:

    $env:VELORAUG_OPENAI_API_KEY = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString "OpenAI key")).Password
    .\\.venv\\Scripts\\python.exe scripts\\check_embeddings.py
    Remove-Item Env:VELORAUG_OPENAI_API_KEY

It never prints the key. It embeds one fixed sentence, about 10 tokens:
roughly USD 0.0000002. It prints the model, the vector's length and size,
the tokens OpenAI billed, the cost and how long the request took. A failure
prints only its code, such as "refused" for a wrong key.
"""

import math
import sys
import time
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API_DIR))

from pydantic import ValidationError  # noqa: E402

from app.config import Settings  # noqa: E402
from app.embeddings import (  # noqa: E402
    EmbeddingError,
    UsageCounter,
    cost_usd,
    make_provider,
)

SENTENCE = "A check from VeloraUG: movies about prison escapes."


def main(settings: Settings | None = None, provider=None) -> int:
    try:
        settings = settings or Settings()
    except ValidationError:
        print("The settings are invalid. Check the VELORAUG_* variables.")
        return 1
    counter = UsageCounter(settings.openai_price_per_mtok_usd)
    provider = provider or make_provider(settings, meter=counter)
    if provider is None:
        print("Set VELORAUG_OPENAI_API_KEY in this terminal first.")
        return 1
    started = time.monotonic()
    try:
        got = provider.embed_query(SENTENCE)
    except EmbeddingError as error:
        print(f"Failed: {error.code}. {error}")
        return 1
    seconds = time.monotonic() - started
    vector = got.vectors[0]
    length = math.sqrt(sum(x * x for x in vector))
    print(f"Model: {got.model}")
    print(f"Dimensions: {len(vector)} ({len(vector) * 4:,} bytes as float32)")
    print(f"Vector length: {length:.4f} (OpenAI's vectors are 1.0)")
    print(f"Tokens billed: {got.tokens}")
    cost = cost_usd(got.tokens, settings.openai_price_per_mtok_usd)
    print(f"Cost: USD {cost:.8f}")
    print(f"Took: {seconds * 1000:.0f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
