import redis
import json
import hashlib

class RedisStore:
    def __init__(self, config):
        redis_config = config["redis"]
        self.r = redis.Redis(
            host=redis_config["host"],
            port=redis_config["port"],
            db=redis_config.get("db", 0),
            decode_responses=True
        )

    def already_visited(self, url):
        return self.r.sismember("zmb:visited_urls", url)

    def mark_visited(self, url):
        self.r.sadd("zmb:visited_urls", url)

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
