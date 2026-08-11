import hashlib
import json

import redis

from zmb_core.seen import RedisSeenGate


class RedisStore:
    """Estado do crawler no Redis.

    - **Dedup de URL**: delega ao ``RedisSeenGate`` do ``zmb_core`` — chave CANÔNICA
      (``url_key``: sem ?utm/#/barra/caixa) + ``claim`` ATÔMICO. Conserta o bug antigo de
      dedup por URL crua e a corrida entre ``already_visited``/``mark_visited``.
    - **Dedup por conteúdo** (SHA1 do texto) + fila de artigos: mantidos — pegam a mesma
      matéria republicada em URLs diferentes (sindicância).
    """

    def __init__(self, config):
        rc = config["redis"]
        self.r = redis.Redis(host=rc["host"], port=rc["port"], db=rc.get("db", 0),
                             decode_responses=True)
        self._seen = RedisSeenGate(client=self.r, set_key="zmb:visited_urls")

    # --- dedup de URL (canônico, compartilhado) ---
    def claim(self, url):
        """Marca a URL como visitada de forma ATÔMICA; True se era nova (deve processar)."""
        return self._seen.claim(url)

    def already_visited(self, url):
        return self._seen.seen(url)

    def mark_visited(self, url):
        self._seen.add(url)

    def release(self, url):
        """Solta o claim (ex.: falha de fetch) — permite retry."""
        self._seen.release(url)

    # --- dedup por conteúdo + fila (mantidos) ---
    def store_article(self, article):
        hash_id = hashlib.sha1(article["text"].encode("utf-8")).hexdigest()
        if not self.r.sismember("zmb:articles:seen", hash_id):
            self.r.rpush("zmb:articles:queue", json.dumps(article))
            self.r.sadd("zmb:articles:seen", hash_id)

    def get_new_articles(self):
        articles = []
        while True:
            raw = self.r.lpop("zmb:articles:queue")
            if raw is None:
                break
            articles.append(json.loads(raw))
        return articles
