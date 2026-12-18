"""Catalog clients preserve Factory scope and arbitrary JSON Schemas."""

import pytest
from pytest_httpx import HTTPXMock

from islo import AsyncIslo, EventTypeCatalog, EventTypeDetails, Islo
from islo.core.api_error import ApiError

SCHEMA = {"type": "object", "$defs": {"ref": {"type": "string"}}, "properties": {"value": {"$ref": "#/$defs/ref"}}}
DETAIL = {
    "type": "ci.result",
    "source": "https://app.islo.dev",
    "subject_rule": "factories/example",
    "dataschema": "https://api.islo.dev/event-types/ci.result/schemas/hash?factory_id=my-factory",
    "schema_version": "hash",
    "data_schema": SCHEMA,
    "artifact_types": [],
    "artifact_schemas": {},
    "example": {"value": "ok"},
    "published": False,
}


@pytest.fixture(autouse=True)
def no_ambient_credentials(monkeypatch):
    monkeypatch.delenv("ISLO_API_KEY", raising=False)


def add_responses(httpx_mock: HTTPXMock):
    for suffix, body in [("", {"items": [DETAIL]}), ("/ci.result", DETAIL), ("/ci.result/schemas/hash", SCHEMA)]:
        httpx_mock.add_response(url=f"https://control.example.com/event-types{suffix}?factory_id=my-factory", json=body)


def test_catalog_sync(httpx_mock: HTTPXMock):
    add_responses(httpx_mock)
    client = Islo(base_url="https://control.example.com", api_key=None)
    page = client.event_types.get_event_types(factory_id="my-factory")
    assert isinstance(page, EventTypeCatalog)
    assert isinstance(page.items[0], EventTypeDetails)
    assert page.items[0].published is False
    assert client.event_types.get_event_type("ci.result", factory_id="my-factory").data_schema == SCHEMA
    assert client.event_types.get_event_type_schema("ci.result", "hash", factory_id="my-factory") == SCHEMA


async def test_catalog_async(httpx_mock: HTTPXMock):
    add_responses(httpx_mock)
    client = AsyncIslo(base_url="https://control.example.com", api_key=None)
    page = await client.event_types.get_event_types(factory_id="my-factory")
    assert page.items[0].published is False
    detail = await client.event_types.get_event_type("ci.result", factory_id="my-factory")
    assert detail.data_schema == SCHEMA
    assert await client.event_types.get_event_type_schema("ci.result", "hash", factory_id="my-factory") == SCHEMA


def test_catalog_404_keeps_http_status(httpx_mock: HTTPXMock):
    httpx_mock.add_response(
        url="https://control.example.com/event-types/unknown.type", status_code=404, json={"code": "RESOURCE_NOT_FOUND"}
    )
    with pytest.raises(ApiError) as error:
        Islo(base_url="https://control.example.com", api_key=None).event_types.get_event_type("unknown.type")
    assert error.value.status_code == 404
