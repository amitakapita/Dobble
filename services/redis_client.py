import json
import logging
import os

import redis

from models.redis_keys import ROOM_KEY, ROOM_TTL

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

pool = redis.ConnectionPool(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
redis_db = redis.Redis(connection_pool=pool)


def get_from_cache(key: str) -> str | None:
    """GET a plain string value. Returns None on miss or connection error."""
    try:
        return redis_db.get(key)
    except redis.RedisError as e:
        logging.error(f"Redis GET error [{key}]: {e}")
        return None


def set_to_cache(
    key: str,
    value: str,
    ttl_seconds: int = 3600,
    is_set_member: bool = False,
    remove_from_set: bool = False,
) -> bool:
    """
    Multi-purpose setter:
      - Default:            SET key value EX ttl    (plain string)
      - is_set_member=True: SADD key value          (add to a Redis Set)
      - remove_from_set=True: SREM key value        (remove from a Redis Set)
    """
    try:
        if remove_from_set:
            redis_db.srem(key, value)
        elif is_set_member:
            redis_db.sadd(key, value)
        else:
            redis_db.set(key, value, ex=ttl_seconds)
        return True
    except redis.RedisError as e:
        logging.error(f"Redis SET error [{key}]: {e}")
        return False


def delete_from_cache(key: str) -> bool:
    """DEL a key. Returns True on success."""
    try:
        redis_db.delete(key)
        return True
    except redis.RedisError as e:
        logging.error(f"Redis DEL error [{key}]: {e}")
        return False


def scan_keys(set_key: str) -> list[str]:
    """
    SMEMBERS — return all members of a Redis Set.
    Used by GameManager to list open room IDs without a keyspace scan.
    """
    try:
        return list(redis_db.smembers(set_key))
    except redis.RedisError as e:
        logging.error(f"Redis SMEMBERS error [{set_key}]: {e}")
        return []

def update_room(room_id: str, room_dict: dict, ttl_seconds: int = ROOM_TTL) -> bool:
    """Overwrite the full room blob in Redis. Semantically a 'partial update'
    at the call site, but always a full SET under the hood."""
    return set_to_cache(ROOM_KEY.format(room_id), json.dumps(room_dict), ttl_seconds)
