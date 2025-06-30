from zmb_newslink_extractor.extractor import extract_folha_article
from zmb_classifiers.inference import ZmbClassifier

clf = ZmbClassifier()

def process_article(url):
    try:
        article = extract_folha_article(url)

        if not article or not article.get("text"):
            return None

        result = clf.predict(article["text"])
        if result.get("predicted_class") == 1:
            # Matéria é de interesse
            return article

    except Exception as e:
        print(f"[ERRO] Falha ao processar {url}: {e}")

    return None
