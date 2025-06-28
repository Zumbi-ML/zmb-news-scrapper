from zmb_classifiers.inference import ZmbClassifier
from zmb_newslink_extractor.extractor import extract_folha_article

clf = ZmbClassifier()

def process_article(url):
    try:
        content = extract_folha_article(url)
        if content and clf.predict(content):
            return {
                "url": url,
                "text": content
            }
    except Exception as e:
        print(f"[Erro] Falha ao processar {url}: {e}")
    return None
