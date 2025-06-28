from fastapi import FastAPI
from scrapper.redis_store import RedisStore

app = FastAPI()
store = RedisStore()

@app.get("/novas")
def novas():
    return store.get_new_articles()
