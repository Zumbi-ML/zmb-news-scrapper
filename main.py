import logging
import yaml
from collections import deque
from scrapper.redis_store import RedisStore
from scrapper.crawler import collect_links
from scrapper.http_client import build_http_client
from scrapper.processor import process_article

def load_config(path="config.yaml"):
    with open(path, "r") as f:
        return yaml.safe_load(f)

def is_article(url):
    return url.endswith(".shtml")

def run(config_path="config.yaml"):
    config = load_config(config_path)
    logging.basicConfig(
        level=config.get("logging", {}).get("level", "INFO")
    )
    crawler_cfg = config["crawler"]
    max_depth = crawler_cfg.get("max_depth", 1)
    seed_urls = crawler_cfg.get("seed_urls", [])

    store = RedisStore(config)
    # Cliente HTTP único: rotação de IP/UA + throttle mantidos entre requisições.
    http_client = build_http_client(config)
    queue = deque()

    for url in seed_urls:
        queue.append((url, 0))

    while queue:
        url, depth = queue.popleft()
        print(f" [DEPTH: {depth}] Visiting: {url}")

        if not store.claim(url):   # dedup ATÔMICO e CANÔNICO (marca ao pegar)
            continue

        links = collect_links(url, config, client=http_client)
        for link in links:
            if (depth + 1) <= max_depth and not store.already_visited(link):
                queue.append((link, depth + 1))

        if is_article(url):
            article = process_article(url, client=http_client)
            if article:
                print(f"\t[MATCH]")
                store.store_article(article)

if __name__ == "__main__":
    run()