import redis
import json

class RedisStore:
    def __init__(self, host="localhost", port=6379, db=0):
        self.r = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def already_visited(self, url):
        return self.r.sismember("zmb:visited", url)

    def mark_visited(self, url):
        self.r.sadd("zmb:visited", url)

    def store_article(self, article):
        self.r.rpush("zmb:novas", json.dumps(article))

    def get_new_articles(self):
        articles = []
        while True:
            raw = self.r.lpop("zmb:novas")
            if raw is None:
                break
            articles.append(json.loads(raw))
        return articles