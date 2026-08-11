from bs4 import BeautifulSoup
from urllib.parse import urljoin

from scrapper.http_client import build_http_client


def extract_links(html_content, base_url):
    links = set()
    soup = BeautifulSoup(html_content, 'html.parser')
    for tag in soup.find_all('a', href=True):
        full_url = urljoin(base_url, tag['href'])
        if full_url.endswith('.shtml'):
            links.add(full_url)
    return links


def collect_links(base_url, config, client=None):
    """Coleta links de matérias a partir de ``base_url``.

    A requisição usa o :class:`~scrapper.http_client.HttpClient`, que rotaciona
    IP (proxy) e User-Agent e trata bloqueio (403/429...) com backoff. Passe um
    ``client`` compartilhado (recomendado, para preservar o estado de rotação
    entre chamadas); se omitido, um cliente é criado a partir do ``config``.
    """
    if client is None:
        client = build_http_client(config)

    response = client.get(base_url)
    if response is None:
        return []

    return list(extract_links(response.text, base_url))
