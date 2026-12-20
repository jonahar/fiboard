"""Dump the backend OpenAPI schema to openapi.json (contract source)."""
import json
from pathlib import Path

from beanlens.app import create_app
from beanlens.service import LedgerService

service = LedgerService(Path("fixtures/minimal.beancount"))
schema = create_app(service).openapi()
Path("openapi.json").write_text(json.dumps(schema, indent=2) + "\n")
print("wrote openapi.json")
