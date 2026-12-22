"""Regression tests for malformed JSON payloads in /api/parse-spectrum-text and /api/parse-spectrum."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.mark.parametrize(
    "raw_text",
    [
        "null",
        "123",
        '"hello"',
        '{"peaks": "not_a_list"}',
        '{"peaks": [{"mz": null, "intensity": 1.0}]}',
        '{"peaks": [], "precursor_mz": 150.0}',
        '{"peaks": [{"mz": -10.0, "intensity": 1.0}]}',
    ],
)
def test_parse_spectrum_text_rejects_malformed_json_with_400(client: TestClient, raw_text: str):
    res = client.post(
        "/api/parse-spectrum-text",
        json={"raw_text": raw_text, "filename": "malformed.json"},
    )
    assert res.status_code == 400, f"Expected HTTP 400 for {raw_text!r}, got {res.status_code}: {res.text}"


@pytest.mark.parametrize(
    "raw_bytes",
    [
        b"null",
        b'{"peaks": [{"mz": null, "intensity": 1.0}]}',
        b'{"peaks": [], "precursor_mz": 150.0}',
    ],
)
def test_parse_spectrum_upload_rejects_malformed_json_with_400(client: TestClient, raw_bytes: bytes):
    res = client.post(
        "/api/parse-spectrum",
        files={"file": ("malformed.json", raw_bytes, "application/json")},
    )
    assert res.status_code == 400, f"Expected HTTP 400 for {raw_bytes!r}, got {res.status_code}: {res.text}"
