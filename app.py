"""Keep the existing `uvicorn app:app` entry point."""
from paperlink.api.application import create_app

app = create_app()
