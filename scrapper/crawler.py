from bs4 import BeautifulSoup
from urllib.parse import urljoin
import requests
from time import sleep

def extract_links(html_content, base_url):
    links = set()
    soup = BeautifulSoup(html_content, 'html.parser')
    for tag in soup.find_all('a', href=True):
        full_url = urljoin(base_url, tag['href'])
        if full_url.endswith('.shtml'):
            links.add(full_url)
    return links

def collect_links(base_url, config):
    crawler_cfg = config.get("crawler", {})
    headers = {
        "User-Agent": crawler_cfg.get("user_agent", "Mozilla/5.0 (compatible; NewsCollector/1.0)")
    }
    timeout = crawler_cfg.get("timeout", 10)
    max_retries = crawler_cfg.get("max_retries", 3)

    for attempt in range(max_retries):
        try:
            response = requests.get(base_url, headers=headers, timeout=timeout)
            if response.status_code != 200:
                return []

            return list(extract_links(response.text, base_url))

        except Exception as e:
            print(f"[Tentativa {attempt+1}] Erro ao coletar links de {base_url}: {e}")
            sleep(1)

    return []