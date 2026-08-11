from zmb_newslink_extractor.extractor import extract_folha_article
from zmb_classifiers.inference import ZmbClassifier

clf = ZmbClassifier()


def _make_fetch(client):
    """Adapta o HttpClient compartilhado para o `fetch` esperado pelo extrator.

    O extrator quer um callable ``url -> html``. Aqui a busca do HTML da matéria
    passa pela mesma rotação de IP/User-Agent + backoff do coletor.
    """
    def fetch(url):
        response = client.get(url)
        if response is None:
            raise RuntimeError(f"sem resposta (bloqueio/erro) ao baixar {url}")
        response.encoding = "utf-8"
        return response.text
    return fetch


def process_article(url, client=None):
    try:
        # Com client: usa o anti-bloqueio compartilhado. Sem client: o extrator
        # cai no download padrão via Tor (comportamento legado).
        fetch = _make_fetch(client) if client is not None else None
        article = extract_folha_article(url, fetch=fetch)

        if not article or not article.get("text"):
            return None

        result = clf.predict(article["text"])
        if result.get("predicted_class") == 1:
            # Matéria é de interesse
            return article

    except Exception as e:
        print(f"[ERRO] Falha ao processar {url}: {e}")

    return None
