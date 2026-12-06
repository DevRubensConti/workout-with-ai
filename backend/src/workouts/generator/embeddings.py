import math
from collections.abc import Sequence

import httpx

EMBEDDING_DIMENSIONS = 768


class EmbeddingRequestError(RuntimeError):
    pass


def request_embeddings(
    client: httpx.Client,
    texts: Sequence[str],
    api_key: str,
    model: str,
) -> list[list[float]]:
    if not texts or any(not text.strip() for text in texts):
        raise ValueError("Embedding inputs must be non-empty text.")

    model_resource = f"models/{model}"
    payload = {
        "model": model_resource,
        "requests": [
            {
                "model": model_resource,
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": EMBEDDING_DIMENSIONS,
            }
            for text in texts
        ],
    }
    try:
        response = client.post(
            f"https://generativelanguage.googleapis.com/v1beta/{model_resource}:batchEmbedContents",
            headers={"x-goog-api-key": api_key},
            json=payload,
        )
    except httpx.TimeoutException:
        raise EmbeddingRequestError("Gemini embedding request timed out.") from None
    except httpx.HTTPError:
        raise EmbeddingRequestError("Could not connect to Gemini embeddings.") from None

    if response.status_code != 200:
        raise EmbeddingRequestError(
            f"Gemini embedding request failed with HTTP {response.status_code}."
        )
    try:
        body = response.json()
    except ValueError:
        raise EmbeddingRequestError("Gemini returned invalid JSON for embeddings.") from None

    embeddings = body.get("embeddings") if isinstance(body, dict) else None
    if not isinstance(embeddings, list) or len(embeddings) != len(texts):
        raise EmbeddingRequestError("Gemini returned an unexpected embedding count.")

    vectors = []
    for embedding in embeddings:
        values = embedding.get("values") if isinstance(embedding, dict) else None
        if (
            not isinstance(values, list)
            or len(values) != EMBEDDING_DIMENSIONS
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                for value in values
            )
        ):
            raise EmbeddingRequestError("Gemini returned an invalid embedding vector.")
        vectors.append([float(value) for value in values])
    return vectors
