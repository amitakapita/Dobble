import redis
import logging
import os

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = os.getenv("REDIS_PORT", "6379")

pool = redis.ConnectionPool(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
redis_db = redis.Redis(connection_pool=pool)

def get_from_cache(key: str):
    try:
        return redis_db.get(key)
    except redis.ConnectionError as e:
        logging.error(f"Redis Connection Error on GET: {e}")
        return None

def set_to_cache(key: str, value: str, ttl_seconds: int = 3600):
    try:
        redis_db.set(key, value, ex=ttl_seconds)
        return True
    except redis.ConnectionError as e:
        logging.error(f"Redis Connection Error on SET: {e}")
        return False