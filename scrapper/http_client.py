"""Cliente HTTP com rotação de IP (proxy) e User-Agent, backoff e throttle.

Centraliza todas as requisições do coletor para evitar bloqueio do alvo:
- rotaciona User-Agent a cada requisição (pool configurável);
- rotaciona proxies/IPs (round-robin ou aleatório), com cooldown para proxy que falha;
- trata status de bloqueio (403/429/503...) com backoff exponencial + jitter,
  respeitando o cabeçalho ``Retry-After`` quando presente;
- aplica throttle (atraso sorteado) entre requisições para não martelar o servidor.

Construa uma única instância por processo com :func:`build_http_client` e reutilize-a,
para que o estado de cooldown/throttle seja mantido entre as chamadas.
"""

from __future__ import annotations

import logging
import random
import time

import requests

logger = logging.getLogger(__name__)

# User-Agents usados quando a config não fornece uma lista própria.
DEFAULT_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
]

# Status que indicam bloqueio/limite e disparam rotação de IP/UA + retry.
DEFAULT_BLOCK_STATUSES = [403, 407, 408, 429, 500, 502, 503, 504]


def renew_tor_identity(control_host="127.0.0.1", control_port=9051,
                       password=None, wait=10, sleep=time.sleep):
    """Pede um novo circuito (IP de saída) ao Tor via porta de controle.

    Requer ``stem`` e um Tor local com a porta de controle habilitada. O Tor
    impõe um intervalo mínimo entre sinais NEWNYM, por isso o ``wait``.
    """
    from stem import Signal
    from stem.control import Controller

    with Controller.from_port(address=control_host, port=control_port) as controller:
        if password:
            controller.authenticate(password=password)
        else:
            controller.authenticate()  # CookieAuthentication
        controller.signal(Signal.NEWNYM)
    sleep(wait)


class HttpClient:
    """Faz GETs resilientes rotacionando proxy/User-Agent."""

    def __init__(
        self,
        user_agents=None,
        proxies=None,
        proxy_strategy="round_robin",
        timeout=15,
        max_retries=4,
        backoff_base=1.0,
        backoff_max=60.0,
        respect_retry_after=True,
        min_delay=1.0,
        max_delay=3.0,
        proxy_cooldown=120.0,
        block_statuses=None,
        tor_control=None,
        renew_tor=None,
        session=None,
        sleep=time.sleep,
        monotonic=time.monotonic,
    ):
        self.user_agents = list(user_agents) if user_agents else list(DEFAULT_USER_AGENTS)
        self.proxies = list(proxies) if proxies else []
        self.proxy_strategy = proxy_strategy
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.backoff_max = backoff_max
        self.respect_retry_after = respect_retry_after
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.proxy_cooldown = proxy_cooldown
        self.block_statuses = set(
            block_statuses if block_statuses is not None else DEFAULT_BLOCK_STATUSES
        )

        # Controle do Tor (renovação de IP via NEWNYM) — opcional.
        tor_control = tor_control or {}
        self.tor_enabled = bool(tor_control.get("enabled"))
        self._tor_control = tor_control
        if renew_tor is not None:
            self._renew_tor = renew_tor
        else:
            self._renew_tor = lambda: renew_tor_identity(
                control_host=tor_control.get("control_host", "127.0.0.1"),
                control_port=tor_control.get("control_port", 9051),
                password=tor_control.get("password"),
                wait=tor_control.get("newnym_wait", 10),
                sleep=sleep,
            )

        # Injetáveis para facilitar os testes.
        self._session = session or requests.Session()
        self._sleep = sleep
        self._monotonic = monotonic

        self._rr_index = 0
        # proxy -> instante (monotonic) em que volta a ficar disponível.
        self._cooldown_until = {}
        # instante mínimo permitido para a próxima requisição (throttle).
        self._next_allowed = 0.0

    # ------------------------------------------------------------------ #
    # Seleção de UA / proxy
    # ------------------------------------------------------------------ #
    def _pick_user_agent(self):
        return random.choice(self.user_agents)

    def _available_proxies(self, now):
        return [p for p in self.proxies if self._cooldown_until.get(p, 0.0) <= now]

    def _pick_proxy(self, now):
        """Retorna o próximo proxy disponível, ou ``None`` para conexão direta."""
        if not self.proxies:
            return None

        available = self._available_proxies(now)
        if not available:
            # Todos em cooldown: usa o que volta mais cedo (melhor esforço).
            soonest = min(self.proxies, key=lambda p: self._cooldown_until.get(p, 0.0))
            logger.warning("Todos os proxies em cooldown; reutilizando %s", soonest)
            return soonest

        if self.proxy_strategy == "random":
            return random.choice(available)

        # round_robin sobre a lista completa, pulando os em cooldown.
        for _ in range(len(self.proxies)):
            proxy = self.proxies[self._rr_index % len(self.proxies)]
            self._rr_index += 1
            if proxy in available:
                return proxy
        return available[0]

    def _cool_down(self, proxy):
        if proxy is not None:
            self._cooldown_until[proxy] = self._monotonic() + self.proxy_cooldown

    def _renew_identity(self):
        """Renova o IP no Tor, se habilitado. Retorna True se tentou renovar.

        A própria renovação já aguarda (``newnym_wait``), então quando ela roda
        dispensamos o backoff daquela tentativa.
        """
        if not self.tor_enabled:
            return False
        try:
            self._renew_tor()
            logger.info("Tor: nova identidade (IP) solicitada")
        except Exception as exc:  # não deixar a renovação derrubar o crawl
            logger.warning("Tor: falha ao renovar identidade: %s", exc)
        return True

    # ------------------------------------------------------------------ #
    # Throttle / backoff
    # ------------------------------------------------------------------ #
    def _throttle(self):
        now = self._monotonic()
        wait = self._next_allowed - now
        if wait > 0:
            self._sleep(wait)
            now = self._monotonic()
        self._next_allowed = now + random.uniform(self.min_delay, self.max_delay)

    def _backoff_delay(self, attempt, retry_after=None):
        if retry_after is not None:
            return min(retry_after, self.backoff_max)
        delay = self.backoff_base * (2 ** attempt)
        delay = min(delay, self.backoff_max)
        # jitter para dessincronizar tentativas.
        return delay * (0.5 + random.random())

    @staticmethod
    def _parse_retry_after(response):
        value = response.headers.get("Retry-After")
        if not value:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            # Formato de data HTTP não é suportado; deixa o backoff padrão agir.
            return None

    # ------------------------------------------------------------------ #
    # API pública
    # ------------------------------------------------------------------ #
    def get(self, url):
        """Faz um GET resiliente. Retorna o ``Response`` (200) ou ``None``.

        ``None`` significa que a URL não deve ser processada: ou esgotou as
        tentativas sob bloqueio, ou retornou um status definitivo (ex.: 404).
        """
        self._throttle()

        for attempt in range(self.max_retries + 1):
            now = self._monotonic()
            proxy = self._pick_proxy(now)
            proxies = {"http": proxy, "https": proxy} if proxy else None
            headers = {"User-Agent": self._pick_user_agent()}

            try:
                response = self._session.get(
                    url, headers=headers, proxies=proxies, timeout=self.timeout
                )
            except requests.RequestException as exc:
                # Falha de rede/proxy: penaliza o proxy e tenta de novo.
                self._cool_down(proxy)
                renewed = self._renew_identity()
                delay = self._backoff_delay(attempt)
                logger.warning(
                    "[tentativa %d/%d] erro de rede em %s via %s: %s (aguardando %.1fs)",
                    attempt + 1, self.max_retries + 1, url, proxy or "direto", exc, delay,
                )
                if attempt < self.max_retries and not renewed:
                    self._sleep(delay)
                continue

            status = response.status_code

            if status == 200:
                return response

            if status in self.block_statuses:
                # Bloqueio/limite: penaliza o proxy, renova IP (Tor), respeita
                # Retry-After e reidera.
                self._cool_down(proxy)
                renewed = self._renew_identity()
                retry_after = (
                    self._parse_retry_after(response)
                    if self.respect_retry_after else None
                )
                delay = self._backoff_delay(attempt, retry_after)
                logger.warning(
                    "[tentativa %d/%d] status %d em %s via %s (aguardando %.1fs)",
                    attempt + 1, self.max_retries + 1, status, url, proxy or "direto", delay,
                )
                if attempt < self.max_retries and not renewed:
                    self._sleep(delay)
                continue

            # Status definitivo (ex.: 404/410): não adianta insistir.
            logger.info("status %d em %s; ignorando", status, url)
            return None

        logger.error("desisti de %s após %d tentativas", url, self.max_retries + 1)
        return None


def build_http_client(config):
    """Cria um :class:`HttpClient` a partir do dicionário de configuração.

    Usa a seção ``http`` do config; na ausência de valores, cai para os campos
    legados de ``crawler`` (``user_agent``, ``timeout``, ``max_retries``).
    """
    http_cfg = (config or {}).get("http", {}) or {}
    crawler_cfg = (config or {}).get("crawler", {}) or {}

    user_agents = http_cfg.get("user_agents")
    if not user_agents:
        legacy_ua = crawler_cfg.get("user_agent")
        user_agents = [legacy_ua] if legacy_ua else None

    return HttpClient(
        user_agents=user_agents,
        proxies=http_cfg.get("proxies", []),
        proxy_strategy=http_cfg.get("proxy_strategy", "round_robin"),
        timeout=http_cfg.get("timeout", crawler_cfg.get("timeout", 15)),
        max_retries=http_cfg.get("max_retries", crawler_cfg.get("max_retries", 4)),
        backoff_base=http_cfg.get("backoff_base", 1.0),
        backoff_max=http_cfg.get("backoff_max", 60.0),
        respect_retry_after=http_cfg.get("respect_retry_after", True),
        min_delay=http_cfg.get("min_delay", 1.0),
        max_delay=http_cfg.get("max_delay", 3.0),
        proxy_cooldown=http_cfg.get("proxy_cooldown", 120.0),
        block_statuses=http_cfg.get("block_statuses"),
        tor_control=http_cfg.get("tor"),
    )
