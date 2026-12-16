from __future__ import annotations

import asyncio
import sys
import threading
from typing import Any
from unittest.mock import patch

import httpx2
import openai
import pytest
from x402 import x402Client, x402ClientSync

import x402_openai as api
from tests.test_transport import AsyncStubHttp, StubHttp
from x402_openai import AsyncX402OpenAI, SvmConfig, TvmConfig, X402OpenAI
from x402_openai._payments import BuiltClient
from x402_openai._transport import PaymentError

EVM_KEY = "0xac0974dac38f24671676c33098b7abf185c4d7b8d04844c06a56a24126c6dcbd"
TVM_KEY = "11" * 32


def _install_mock_transport(client: X402OpenAI | AsyncX402OpenAI, handler: Any) -> None:
    transport = client._lifecycle.http_client._transport
    transport._inner = httpx2.MockTransport(handler)


def _disable_env_proxy_mounts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("x402_openai._client.get_environment_proxies", lambda: {})


def test_defaults_base_url() -> None:
    client = X402OpenAI(evm="0x1")
    assert str(client.base_url).rstrip("/") == "https://llm.qntx.org/v1"


def test_async_defaults_base_url() -> None:
    client = AsyncX402OpenAI(evm="0x1")
    assert str(client.base_url).rstrip("/") == "https://llm.qntx.org/v1"


def test_is_openai_subclass() -> None:
    client = X402OpenAI(evm="0x1")
    assert isinstance(client, openai.OpenAI)


def test_sync_client_defaults_to_no_retries() -> None:
    client = X402OpenAI(evm="0x1")
    assert client.max_retries == 0
    assert client.with_options(timeout=5).max_retries == 0
    explicit = X402OpenAI(evm="0x1", max_retries=2)
    assert explicit.with_options(timeout=5).max_retries == 2


def test_async_client_defaults_to_no_retries() -> None:
    client = AsyncX402OpenAI(evm="0x1")
    assert client.max_retries == 0
    assert client.with_options(timeout=5).max_retries == 0
    explicit = AsyncX402OpenAI(evm="0x1", max_retries=2)
    assert explicit.with_options(timeout=5).max_retries == 2


def test_throws_when_no_credentials() -> None:
    with pytest.raises(ValueError, match=r"'evm', 'svm', 'tvm', or 'x402_client'"):
        X402OpenAI()


def test_throws_on_empty_evm_string() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        X402OpenAI(evm="")


def test_throws_on_empty_evm_config() -> None:
    from x402_openai import EvmConfig

    with pytest.raises(ValueError, match="non-empty"):
        X402OpenAI(evm=EvmConfig(private_key=""))


def test_throws_on_empty_svm_string() -> None:
    with pytest.raises(ValueError, match="'svm' private key must be a non-empty string"):
        X402OpenAI(svm="")


def test_throws_on_empty_svm_config() -> None:
    from x402_openai import SvmConfig

    with pytest.raises(ValueError, match="'svm' private key must be a non-empty string"):
        X402OpenAI(svm=SvmConfig(private_key=""))


def test_throws_on_removed_names() -> None:
    for name in ("wallet", "wallets", "mnemonic", "max_amount", "http_client"):
        with pytest.raises(TypeError, match="was removed"):
            X402OpenAI(evm="0x1", **{name: object()})


def test_http_client_typeerror() -> None:
    with pytest.raises(TypeError, match="http_client"):
        X402OpenAI(evm="0x1", http_client=object())


def test_accepts_svm_without_evm() -> None:
    client = X402OpenAI(svm="base58")
    assert isinstance(client, X402OpenAI)


def test_async_accepts_svm_without_evm() -> None:
    client = AsyncX402OpenAI(svm="base58")
    assert isinstance(client, AsyncX402OpenAI)


def test_accepts_evm_and_svm() -> None:
    client = X402OpenAI(evm="0x1", svm="base58")
    assert isinstance(client, X402OpenAI)


def test_accepts_tvm_without_evm() -> None:
    client = X402OpenAI(tvm=TVM_KEY)
    assert isinstance(client, X402OpenAI)
    assert client._lifecycle._options.tvm == TVM_KEY


def test_throws_on_empty_tvm_string() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        X402OpenAI(tvm="")


def test_throws_on_empty_tvm_config() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        X402OpenAI(tvm=TvmConfig(private_key=""))


def test_prebuilt_exclusive_with_evm() -> None:
    with pytest.raises(ValueError, match="Cannot combine"):
        X402OpenAI(x402_client=x402ClientSync(), evm="0x1")


def test_prebuilt_exclusive_with_svm() -> None:
    with pytest.raises(ValueError, match="Cannot combine"):
        X402OpenAI(x402_client=x402ClientSync(), svm="base58")


def test_prebuilt_exclusive_with_tvm() -> None:
    with pytest.raises(ValueError, match="Cannot combine"):
        X402OpenAI(x402_client=x402ClientSync(), tvm=TVM_KEY)


def test_prebuilt_exclusive_with_policies() -> None:
    with pytest.raises(ValueError, match="Cannot combine"):
        X402OpenAI(x402_client=x402ClientSync(), policies=[lambda _v, reqs: reqs])


def test_prebuilt_exclusive_with_spend_controls() -> None:
    with pytest.raises(ValueError, match="Cannot combine"):
        X402OpenAI(
            x402_client=x402ClientSync(),
            spend_controls={"max_amount_per_payment": "$5"},
        )


def test_prebuilt_exclusive_with_selector() -> None:
    with pytest.raises(ValueError, match="Cannot combine"):
        X402OpenAI(
            x402_client=x402ClientSync(),
            payment_requirements_selector=lambda _v, reqs: reqs[0],
        )


def test_accepts_prebuilt_alone() -> None:
    client = X402OpenAI(x402_client=x402ClientSync())
    assert isinstance(client, X402OpenAI)


def test_accepts_spend_controls_with_keys() -> None:
    client = X402OpenAI(
        evm="0x1",
        spend_controls={"max_amount_per_payment": "$5"},
        payment_requirements_selector=lambda _v, reqs: reqs[0],
    )
    assert isinstance(client, X402OpenAI)


def test_close_before_build_is_noop() -> None:
    client = X402OpenAI(evm=EVM_KEY)
    client.close()
    assert client._lifecycle._built is None


def test_tvm_close_before_build_is_noop_and_does_not_import_tvm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in list(sys.modules):
        if name == "x402.mechanisms.tvm" or name.startswith("x402.mechanisms.tvm."):
            monkeypatch.delitem(sys.modules, name, raising=False)
    client = X402OpenAI(tvm=TVM_KEY)
    client.close()
    assert client._lifecycle._built is None
    assert "x402.mechanisms.tvm" not in sys.modules
    assert not any(name.startswith("x402.mechanisms.tvm.") for name in sys.modules)


def test_request_after_close_raises_and_does_not_rebuild() -> None:
    client = X402OpenAI(evm=EVM_KEY)
    client.close()
    with pytest.raises(RuntimeError, match="X402OpenAI is closed"):
        client._lifecycle._ensure_http()
    assert client._lifecycle._built is None
    with pytest.raises(RuntimeError, match="X402OpenAI is closed"):
        client._lifecycle._ensure_http()
    assert client._lifecycle._built is None


def test_close_concurrent_with_first_request_disposes_and_raises() -> None:
    dispose_calls = 0

    def dispose() -> None:
        nonlocal dispose_calls
        dispose_calls += 1

    built_started = threading.Event()
    continue_build = threading.Event()

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        built_started.set()
        assert continue_build.wait(timeout=2)
        return BuiltClient(http=object(), dispose=dispose)

    client = X402OpenAI(evm=EVM_KEY)
    errors: list[BaseException] = []

    def run_ensure() -> None:
        try:
            client._lifecycle._ensure_http()
        except BaseException as e:
            errors.append(e)

    with patch("x402_openai._client.build_x402_client", fake_build):
        thread = threading.Thread(target=run_ensure)
        thread.start()
        assert built_started.wait(timeout=2)
        client.close()
        continue_build.set()
        thread.join(timeout=2)

    assert any(isinstance(e, RuntimeError) and "X402OpenAI is closed" in str(e) for e in errors)
    assert dispose_calls == 1
    assert client._lifecycle._built is None


async def test_async_two_concurrent_first_requests_build_once() -> None:
    builds = 0

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        nonlocal builds
        builds += 1
        return BuiltClient(http=object(), dispose=lambda: None)

    client = AsyncX402OpenAI(evm=EVM_KEY)
    with patch("x402_openai._client.build_x402_client", fake_build):
        h1, h2 = await asyncio.gather(
            client._lifecycle._ensure_http(),
            client._lifecycle._ensure_http(),
        )
    assert builds == 1
    assert h1 is h2


async def test_async_close_before_build_is_noop() -> None:
    client = AsyncX402OpenAI(evm=EVM_KEY)
    await client.aclose()
    assert client._lifecycle._built is None


async def test_async_request_after_close_raises() -> None:
    client = AsyncX402OpenAI(evm=EVM_KEY)
    await client.aclose()
    with pytest.raises(RuntimeError, match="X402OpenAI is closed"):
        await client._lifecycle._ensure_http()


def test_public_api_does_not_export_removed_names() -> None:
    assert not hasattr(api, "EvmWallet")
    assert not hasattr(api, "SvmWallet")
    assert not hasattr(api, "Wallet")
    assert not hasattr(api, "max_amount")
    assert not hasattr(api, "PaymentError")
    assert not hasattr(api, "X402Transport")
    assert api.TvmConfig is TvmConfig
    assert api.SvmConfig is SvmConfig


def test_async_prebuilt_uses_async_client() -> None:
    client = AsyncX402OpenAI(x402_client=x402Client())
    assert isinstance(client, AsyncX402OpenAI)


def test_copy_with_tvm_reuses_lifecycle() -> None:
    client = X402OpenAI(tvm=TVM_KEY)
    copied = client.copy()
    assert copied._lifecycle is client._lifecycle
    assert copied._lifecycle._options.tvm == TVM_KEY
    assert copied.with_options(timeout=10)._lifecycle is client._lifecycle


def test_copy_reuses_lifecycle_and_http_client() -> None:
    client = X402OpenAI(evm="0x1")
    copied = client.copy()
    assert copied is not client
    assert copied._lifecycle is client._lifecycle
    assert copied._client is client._client


def test_copy_with_svm_reuses_lifecycle() -> None:
    client = X402OpenAI(svm="base58")
    copied = client.copy()
    assert copied._lifecycle is client._lifecycle
    assert copied._lifecycle._options.svm == "base58"
    assert copied.with_options(timeout=10)._lifecycle is client._lifecycle


def test_with_options_timeout_reuses_lifecycle() -> None:
    client = X402OpenAI(evm="0x1")
    copied = client.with_options(timeout=10)
    assert copied.timeout == 10
    assert copied._lifecycle is client._lifecycle


def test_copy_rejects_caller_http_client() -> None:
    client = X402OpenAI(evm="0x1")
    with pytest.raises(TypeError, match="http_client"):
        client.copy(http_client=httpx2.Client())


def test_constructor_still_rejects_http_client() -> None:
    with pytest.raises(TypeError, match="http_client"):
        X402OpenAI(evm="0x1", http_client=httpx2.Client())


def test_async_copy_reuses_lifecycle() -> None:
    client = AsyncX402OpenAI(evm="0x1")
    copied = client.copy()
    assert copied._lifecycle is client._lifecycle
    assert copied.with_options(timeout=5)._lifecycle is client._lifecycle


def test_async_copy_with_svm_reuses_lifecycle() -> None:
    client = AsyncX402OpenAI(svm="base58")
    copied = client.copy()
    assert copied._lifecycle is client._lifecycle
    assert copied._lifecycle._options.svm == "base58"


async def test_async_close_during_first_request_observes_closed() -> None:
    dispose_calls = 0

    def dispose() -> None:
        nonlocal dispose_calls
        dispose_calls += 1

    client = AsyncX402OpenAI(evm=EVM_KEY)
    lifecycle = client._lifecycle

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        return BuiltClient(http=object(), dispose=dispose)

    await lifecycle._lock.acquire()
    try:
        with patch("x402_openai._client.build_x402_client", fake_build):
            ensure_task = asyncio.create_task(lifecycle._ensure_http())
            await asyncio.sleep(0)
            close_task = asyncio.create_task(client.close())
            await asyncio.sleep(0)
            assert lifecycle._closed is True
            lifecycle._lock.release()
            results = await asyncio.gather(ensure_task, close_task, return_exceptions=True)
    except BaseException:
        if lifecycle._lock.locked():
            lifecycle._lock.release()
        raise

    assert any(isinstance(r, RuntimeError) and "X402OpenAI is closed" in str(r) for r in results)


async def test_async_close_during_build_disposes_just_built_client() -> None:
    dispose_calls = 0

    def dispose() -> None:
        nonlocal dispose_calls
        dispose_calls += 1

    client = AsyncX402OpenAI(evm=EVM_KEY)
    lifecycle = client._lifecycle

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        lifecycle._closed = True
        return BuiltClient(http=object(), dispose=dispose)

    with (
        patch("x402_openai._client.build_x402_client", fake_build),
        pytest.raises(RuntimeError, match="X402OpenAI is closed"),
    ):
        await lifecycle._ensure_http()
    assert dispose_calls == 1
    assert lifecycle._built is None


def test_sync_default_client_paid_timeout_signs_once(monkeypatch: pytest.MonkeyPatch) -> None:
    _disable_env_proxy_mounts(monkeypatch)
    client = X402OpenAI(evm=EVM_KEY)
    http = StubHttp()
    calls = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if "PAYMENT-SIGNATURE" not in request.headers:
            return httpx2.Response(402, content=b"{}", request=request)
        raise httpx2.ReadTimeout("timed out")

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        assert sync is True
        return BuiltClient(http=http, dispose=lambda: None)

    _install_mock_transport(client, handler)
    with (
        patch("x402_openai._client.build_x402_client", fake_build),
        pytest.raises(openai.APIConnectionError) as exc_info,
    ):
        client.models.list()

    assert type(exc_info.value) is openai.APIConnectionError
    assert isinstance(exc_info.value.__cause__, PaymentError)
    assert isinstance(exc_info.value.__cause__.__cause__, httpx2.ReadTimeout)
    assert http.create_calls == 1
    assert calls["n"] == 2


async def test_async_default_client_paid_503_signs_once(monkeypatch: pytest.MonkeyPatch) -> None:
    _disable_env_proxy_mounts(monkeypatch)
    client = AsyncX402OpenAI(evm=EVM_KEY)
    http = AsyncStubHttp()
    calls = {"n": 0}

    async def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if "PAYMENT-SIGNATURE" not in request.headers:
            return httpx2.Response(402, content=b"{}", request=request)
        return httpx2.Response(503, content=b"upstream error", request=request)

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        assert sync is False
        return BuiltClient(http=http, dispose=lambda: None)

    _install_mock_transport(client, handler)
    with (
        patch("x402_openai._client.build_x402_client", fake_build),
        pytest.raises(openai.InternalServerError),
    ):
        await client.models.list()

    assert http.create_calls == 1
    assert calls["n"] == 2


def test_sync_explicit_max_retries_can_sign_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opt-in retries re-enter the 402 flow and sign a new payment each attempt."""
    _disable_env_proxy_mounts(monkeypatch)
    client = X402OpenAI(evm=EVM_KEY, max_retries=2)
    http = StubHttp()
    calls = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if "PAYMENT-SIGNATURE" not in request.headers:
            return httpx2.Response(402, content=b"{}", request=request)
        return httpx2.Response(
            503,
            content=b"upstream error",
            headers={"retry-after-ms": "1"},
            request=request,
        )

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        assert sync is True
        return BuiltClient(http=http, dispose=lambda: None)

    _install_mock_transport(client, handler)
    with (
        patch("x402_openai._client.build_x402_client", fake_build),
        pytest.raises(openai.InternalServerError),
    ):
        client.models.list()

    assert http.create_calls == 3
    assert calls["n"] == 6


async def test_async_explicit_max_retries_can_sign_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opt-in retries re-enter the 402 flow and sign a new payment each attempt."""
    _disable_env_proxy_mounts(monkeypatch)
    client = AsyncX402OpenAI(evm=EVM_KEY, max_retries=2)
    http = AsyncStubHttp()
    calls = {"n": 0}

    async def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if "PAYMENT-SIGNATURE" not in request.headers:
            return httpx2.Response(402, content=b"{}", request=request)
        return httpx2.Response(
            503,
            content=b"upstream error",
            headers={"retry-after-ms": "1"},
            request=request,
        )

    def fake_build(options: object, *, sync: bool) -> BuiltClient:
        assert sync is False
        return BuiltClient(http=http, dispose=lambda: None)

    _install_mock_transport(client, handler)
    with (
        patch("x402_openai._client.build_x402_client", fake_build),
        pytest.raises(openai.InternalServerError),
    ):
        await client.models.list()

    assert http.create_calls == 3
    assert calls["n"] == 6


def test_inner_transport_uses_openai_limits_and_env_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, Any]] = []
    real = httpx2.HTTPTransport

    def capturing_transport(*args: Any, **kwargs: Any) -> httpx2.HTTPTransport:
        captured.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr("x402_openai._client.httpx2.HTTPTransport", capturing_transport)
    monkeypatch.setattr(
        "x402_openai._client.get_environment_proxies",
        lambda: {"https://": "http://proxy.example:8080"},
    )
    X402OpenAI(evm="0x1")
    assert captured
    assert all(k.get("limits") == openai.DEFAULT_CONNECTION_LIMITS for k in captured)
    assert any(k.get("proxy") == "http://proxy.example:8080" for k in captured)
