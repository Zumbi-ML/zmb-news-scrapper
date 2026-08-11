"""Testes do HttpClient: rotação de IP/UA, backoff, cooldown e throttle.

Sem rede real: a Session é falsa e sleep/monotonic são injetados.
"""

import random

import pytest
import requests

from scrapper.http_client import HttpClient, build_http_client


class FakeResponse:
    def __init__(self, status_code, text="ok", headers=None):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}


class FakeSession:
    """Devolve respostas/erros enfileirados e registra o que recebeu."""

    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls = []  # (url, headers, proxies)

    def get(self, url, headers=None, proxies=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "proxies": proxies})
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClock:
    """monotonic controlável; sleep apenas avança o relógio e é registrado."""

    def __init__(self):
        self.now = 0.0
        self.slept = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def make_client(outcomes, **kwargs):
    clock = FakeClock()
    session = FakeSession(outcomes)
    defaults = dict(
        user_agents=["UA-1", "UA-2", "UA-3"],
        min_delay=0.0,
        max_delay=0.0,
        backoff_base=1.0,
        backoff_max=60.0,
        max_retries=3,
        proxy_cooldown=100.0,
        session=session,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    )
    defaults.update(kwargs)
    return HttpClient(**defaults), session, clock


def test_get_200_returns_response():
    client, session, _ = make_client([FakeResponse(200, "corpo")])
    resp = client.get("http://x")
    assert resp is not None
    assert resp.text == "corpo"
    assert len(session.calls) == 1


def test_user_agent_always_from_pool():
    random.seed(1)
    outcomes = [FakeResponse(200) for _ in range(10)]
    client, session, _ = make_client(outcomes)
    for _ in range(10):
        client.get("http://x")
    uas = {c["headers"]["User-Agent"] for c in session.calls}
    assert uas <= {"UA-1", "UA-2", "UA-3"}
    assert len(uas) > 1  # de fato rotacionou


def test_proxy_round_robin_cycles():
    proxies = ["http://p1", "http://p2", "http://p3"]
    outcomes = [FakeResponse(200) for _ in range(3)]
    client, session, _ = make_client(outcomes, proxies=proxies)
    for _ in range(3):
        client.get("http://x")
    used = [c["proxies"]["http"] for c in session.calls]
    assert used == proxies  # rodou p1 -> p2 -> p3 na ordem


def test_no_proxy_means_direct_connection():
    client, session, _ = make_client([FakeResponse(200)])
    client.get("http://x")
    assert session.calls[0]["proxies"] is None


def test_retries_on_block_then_succeeds():
    outcomes = [FakeResponse(429), FakeResponse(200, "ok")]
    client, session, clock = make_client(outcomes)
    resp = client.get("http://x")
    assert resp is not None and resp.text == "ok"
    assert len(session.calls) == 2
    assert len(clock.slept) == 1  # esperou uma vez (backoff)


def test_respects_retry_after_header():
    outcomes = [FakeResponse(429, headers={"Retry-After": "7"}), FakeResponse(200)]
    client, session, clock = make_client(outcomes, backoff_max=60.0)
    client.get("http://x")
    assert clock.slept[-1] == 7.0  # honrou Retry-After exatamente


def test_gives_up_after_max_retries():
    outcomes = [FakeResponse(403) for _ in range(4)]  # max_retries=3 => 4 tentativas
    client, session, _ = make_client(outcomes, max_retries=3)
    assert client.get("http://x") is None
    assert len(session.calls) == 4


def test_definitive_status_not_retried():
    client, session, _ = make_client([FakeResponse(404)])
    assert client.get("http://x") is None
    assert len(session.calls) == 1  # 404 não gera retry


def test_network_exception_then_success():
    outcomes = [requests.ConnectionError("boom"), FakeResponse(200, "ok")]
    client, session, clock = make_client(outcomes)
    resp = client.get("http://x")
    assert resp is not None and resp.text == "ok"
    assert len(session.calls) == 2
    assert len(clock.slept) == 1


def test_failed_proxy_goes_on_cooldown_and_is_skipped():
    proxies = ["http://p1", "http://p2"]
    # p1 falha (429) na 1a tentativa; 2a tentativa deve usar p2 e ter sucesso.
    outcomes = [FakeResponse(429), FakeResponse(200)]
    client, session, _ = make_client(
        outcomes, proxies=proxies, proxy_strategy="round_robin", proxy_cooldown=100.0
    )
    resp = client.get("http://x")
    assert resp is not None
    used = [c["proxies"]["http"] for c in session.calls]
    assert used[0] == "http://p1"
    assert used[1] == "http://p2"  # p1 em cooldown foi pulado


def test_throttle_waits_between_requests():
    outcomes = [FakeResponse(200), FakeResponse(200)]
    client, session, clock = make_client(outcomes, min_delay=2.0, max_delay=2.0)
    client.get("http://x")   # 1a não espera (relógio em 0, next_allowed 0)
    first_sleeps = list(clock.slept)
    client.get("http://x")   # 2a deve respeitar o intervalo mínimo
    assert clock.slept[len(first_sleeps):] == [2.0]


def test_tor_renew_called_on_block():
    calls = {"n": 0}
    def fake_renew():
        calls["n"] += 1
    outcomes = [FakeResponse(429), FakeResponse(200, "ok")]
    client, _, clock = make_client(
        outcomes,
        tor_control={"enabled": True},
        renew_tor=fake_renew,
    )
    resp = client.get("http://x")
    assert resp is not None and resp.text == "ok"
    assert calls["n"] == 1                 # renovou o IP no bloqueio
    assert clock.slept == []               # renovação dispensa o backoff daquela tentativa


def test_tor_not_renewed_when_disabled():
    calls = {"n": 0}
    def fake_renew():
        calls["n"] += 1
    outcomes = [FakeResponse(429), FakeResponse(200)]
    client, _, _ = make_client(outcomes, renew_tor=fake_renew)  # tor_control ausente
    client.get("http://x")
    assert calls["n"] == 0                  # sem Tor habilitado, não renova


def test_tor_renew_survives_renewal_failure():
    def boom_renew():
        raise RuntimeError("tor caiu")
    outcomes = [FakeResponse(429), FakeResponse(200, "ok")]
    client, _, _ = make_client(
        outcomes, tor_control={"enabled": True}, renew_tor=boom_renew
    )
    # falha na renovação não pode derrubar o get.
    assert client.get("http://x").text == "ok"


def test_socks_proxy_passed_through():
    outcomes = [FakeResponse(200)]
    client, session, _ = make_client(outcomes, proxies=["socks5h://127.0.0.1:9050"])
    client.get("http://x")
    assert session.calls[0]["proxies"] == {
        "http": "socks5h://127.0.0.1:9050",
        "https": "socks5h://127.0.0.1:9050",
    }


def test_build_http_client_falls_back_to_legacy_user_agent():
    config = {
        "crawler": {"user_agent": "Legacy-UA/1.0", "timeout": 10, "max_retries": 2},
    }
    client = build_http_client(config)
    assert client.user_agents == ["Legacy-UA/1.0"]
    assert client.timeout == 10
    assert client.max_retries == 2


def test_build_http_client_prefers_http_section():
    config = {
        "crawler": {"user_agent": "Legacy", "timeout": 10},
        "http": {
            "user_agents": ["A", "B"],
            "proxies": ["http://p1"],
            "timeout": 20,
            "min_delay": 0.5,
        },
    }
    client = build_http_client(config)
    assert client.user_agents == ["A", "B"]
    assert client.proxies == ["http://p1"]
    assert client.timeout == 20
