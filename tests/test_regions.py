import pytest

from islo import AsyncIslo, Islo


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    for key in ("ISLO_API_KEY", "ISLO_BASE_URL", "ISLO_COMPUTE_URL"):
        monkeypatch.delenv(key, raising=False)


def regions():
    return {
        "items": [
            {"key": "other", "label": "Other", "api_url": "https://wrong.example", "ws_url": "wss://wrong.example"},
            {
                "key": "default",
                "label": "Default",
                "api_url": "https://compute.example/prefix",
                "ws_url": "wss://compute.example",
                "is_default": True,
            },
        ],
        "next_cursor": None,
    }


def test_sync_discovery_authenticated_cached_and_streamed(httpx_mock):
    httpx_mock.add_response(
        url="https://control.example/api/auth/token", json={"session_token": "jwt", "cookie_max_age": 600}
    )
    httpx_mock.add_response(url="https://control.example/api/tenants/regions", json=regions())
    httpx_mock.add_response(
        url="https://compute.example/prefix/sandboxes",
        json={"items": [], "next_cursor": None, "total": 0, "limit": 20, "offset": 0},
        is_reusable=True,
    )
    client = Islo(api_key="ak_test_regions", base_url="https://control.example/api")
    assert not httpx_mock.get_requests()
    client.sandboxes.list_sandboxes()
    client.sandboxes.list_sandboxes()
    with client._client_wrapper.httpx_client.stream(
        "sandboxes", method="GET", base_url="https://compute.invalid"
    ) as response:
        assert response.status_code == 200
    requests = httpx_mock.get_requests()
    assert len(requests) == 5
    assert all(r.headers["Authorization"] == "Bearer jwt" for r in requests[1:])


async def test_async_discovery_cached_and_streamed(httpx_mock):
    async def token():
        return "custom-jwt"

    httpx_mock.add_response(url="https://control.example/tenants/regions", json=regions())
    httpx_mock.add_response(
        url="https://compute.example/prefix/sandboxes",
        json={"items": [], "next_cursor": None, "total": 0, "limit": 20, "offset": 0},
        is_reusable=True,
    )
    client = AsyncIslo(async_token=token, base_url="https://control.example")
    await client.sandboxes.list_sandboxes()
    await client.sandboxes.list_sandboxes()
    async with client._client_wrapper.httpx_client.stream(
        "sandboxes", method="GET", base_url="https://compute.invalid"
    ) as response:
        assert response.status_code == 200
    requests = httpx_mock.get_requests()
    assert len(requests) == 4
    assert all(r.headers["Authorization"] == "Bearer custom-jwt" for r in requests)


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_environment_variable_skips_discovery(asynchronous, monkeypatch, httpx_mock):
    monkeypatch.setenv("ISLO_COMPUTE_URL", "https://override.example")
    httpx_mock.add_response(
        url="https://override.example/sandboxes",
        json={"items": [], "next_cursor": None, "total": 0, "limit": 20, "offset": 0},
    )
    options = {"base_url": "https://control.example"}
    if asynchronous:
        await AsyncIslo(**options).sandboxes.list_sandboxes()
    else:
        Islo(**options).sandboxes.list_sandboxes()
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.parametrize(
    "body",
    [{"items": [], "next_cursor": None}, {"items": [{**regions()["items"][1], "api_url": ""}], "next_cursor": None}],
)
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_missing_default_fails(body, asynchronous, httpx_mock):
    httpx_mock.add_response(url="https://control.example/tenants/regions", json=body)
    with pytest.raises(ValueError, match="default region"):
        if asynchronous:
            await AsyncIslo(base_url="https://control.example").sandboxes.list_sandboxes()
        else:
            Islo(base_url="https://control.example").sandboxes.list_sandboxes()
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_discovery_http_error_does_not_send_compute(asynchronous, httpx_mock):
    httpx_mock.add_response(url="https://control.example/tenants/regions", status_code=401, json={"message": "denied"})
    with pytest.raises(Exception) as error:
        if asynchronous:
            await AsyncIslo(base_url="https://control.example").sandboxes.list_sandboxes()
        else:
            Islo(base_url="https://control.example").sandboxes.list_sandboxes()
    assert getattr(error.value, "status_code", None) == 401
    assert len(httpx_mock.get_requests()) == 1


async def test_file_helpers_discover_before_first_compute_request(httpx_mock):
    from islo.custom.files import _async_get_client_internals

    httpx_mock.add_response(url="https://control.example/tenants/regions", json=regions())
    client = AsyncIslo(base_url="https://control.example")
    compute_url, _ = await _async_get_client_internals(client)
    assert compute_url == "https://compute.example/prefix"
    await _async_get_client_internals(client)
    assert len(httpx_mock.get_requests()) == 1
