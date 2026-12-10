"""Optional: send per-turn timings to Langfuse (a website that shows them as charts).

Only switched on when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set. allow_pii=False keeps
what customers say out of the traces (golden rule 3: privacy first).
Not yet tried against a real Langfuse account.
"""

import base64
import os

from livekit.agents.telemetry import set_tracer_provider
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

DEFAULT_LANGFUSE_URL = "https://cloud.langfuse.com"


def setup_langfuse(session_id: str) -> TracerProvider | None:
    """The tracer (flush it when the meeting ends), or None when Langfuse is off."""
    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
    if not public_key or not secret_key:
        return None
    base_url = os.environ.get("LANGFUSE_BASE_URL", DEFAULT_LANGFUSE_URL).rstrip("/")
    auth = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
    exporter = OTLPSpanExporter(
        endpoint=f"{base_url}/api/public/otel/v1/traces",
        headers={"Authorization": f"Basic {auth}", "x-langfuse-ingestion-version": "4"},
    )
    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(exporter))
    set_tracer_provider(provider, metadata={"langfuse.session.id": session_id}, allow_pii=False)
    return provider
