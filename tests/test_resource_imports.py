"""Exercise lazy resources before any request in a fresh Python process."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize("client_name", ["Islo", "AsyncIslo"])
def test_every_resource_initializes_without_network_in_fresh_interpreter(client_name):
    program = """
import sys
from unittest.mock import patch
import islo

with (
    patch('httpx.Client.send', side_effect=AssertionError('unexpected network request')),
    patch('httpx.AsyncClient.send', side_effect=AssertionError('unexpected network request')),
):
    client = getattr(islo, sys.argv[1])(api_key='offline-import-test')
    names = sorted({
        name for cls in type(client).mro() for name, value in vars(cls).items()
        if isinstance(value, property) and not name.startswith('_')
    })
    assert {'factories', 'knowledge', 'integrations'} <= set(names)
    for name in names:
        assert getattr(client, name) is getattr(client, name), name
    print(f'{sys.argv[1]}: initialized {len(names)} resource clients')
"""
    result = subprocess.run([sys.executable, "-c", program, client_name], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "module_name,class_name,field",
    [
        ("factories.types.list_factory_knowledge_request_sort", "ListFactoryKnowledgeRequestSort", "updated_at"),
        (
            "factories.types.list_factory_knowledge_versions_request_sort",
            "ListFactoryKnowledgeVersionsRequestSort",
            "version_number",
        ),
        ("knowledge.types.list_knowledge_request_sort", "ListKnowledgeRequestSort", "updated_at"),
        ("knowledge.types.list_knowledge_versions_request_sort", "ListKnowledgeVersionsRequestSort", "version_number"),
        (
            "integrations.types.list_integration_trigger_events_request_sort",
            "ListIntegrationTriggerEventsRequestSort",
            "received_at",
        ),
    ],
)
def test_sort_directions_preserve_wire_values_and_independent_visitors(module_name, class_name, field):
    from importlib import import_module

    from pydantic import BaseModel, create_model

    enum = getattr(import_module("islo." + module_name), class_name)
    desc = enum("-" + field)
    asc = enum(field)
    assert desc is getattr(enum, field.upper() + "_DESC")
    assert asc is getattr(enum, field.upper() + "_ASC")
    visitors = {field + "_desc": lambda: "descending", field + "_asc": lambda: "ascending"}
    assert desc.visit(**visitors, _unknown_member=lambda value: value) == "descending"
    assert asc.visit(**visitors, _unknown_member=lambda value: value) == "ascending"
    assert enum("future_sort").visit(**visitors, _unknown_member=lambda value: value) == "future_sort"
    model = create_model("SortRequest", __base__=BaseModel, sort=(enum, ...))
    assert model(sort=desc).model_dump(mode="json") == {"sort": "-" + field}
    assert model(sort=asc).model_dump(mode="json") == {"sort": field}
