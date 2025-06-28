import yaml
from collections import deque
from scrapper.redis_store import RedisStore
from scrapper.crawler import collect_links
from scrapper.processor import process_article

def load_config(path="config.yaml"):
    with open(path, "r") as f:
        return yaml.safe_load(f)

def is_article(url):
    return url.endswith(".shtml")

def run(config_path="config.yaml"):
    config = load_config(config_path)
    crawler_cfg = config["crawler"]
    max_depth = crawler_cfg.get("max_depth", 1)
    seed_urls = crawler_cfg.get("seed_urls", [])

    store = RedisStore(config)
    queue = deque()

    for url in seed_urls:
        queue.append((url, 0))

    while queue:
        url, depth = queue.popleft()
        print(" [INFO] Visiting:", url, "at depth:", depth)

        if store.already_visited(url):
            continue

        links = collect_links(url, config)
        print(f"[INFO] Found {len(links)} links on {url}")
        for link in links:
            if not store.already_visited(link) and (depth + 1) <= max_depth:
                queue.append((link, depth + 1))

        if is_article(url):
            article = process_article(url)
            if article:
                store.store_article(article)

        store.mark_visited(url)

if __name__ == "__main__":
    run()