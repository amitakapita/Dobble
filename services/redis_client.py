import json
import logging
import os

import redis

from models.redis_keys import ROOM_KEY, ROOM_TTL
from core.exceptions import RedisUnavailableError

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

pool = redis.ConnectionPool(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
redis_db = redis.Redis(connection_pool=pool)


def get_from_cache(key: str) -> str | None:
    """
    GET a plain string value.
    Returns None on a cache miss.
    Raises RedisUnavailableError on connection failure.
    """
    try:
        return redis_db.get(key)
    except redis.RedisError as e:
        logging.error(f"Redis GET error [{key}]: {e}")
        raise RedisUnavailableError(f"Could not read from Redis: {e}") from e


def set_to_cache(
    key: str,
    value: str,
    ttl_seconds: int = 3600,
    is_set_member: bool = False,
    remove_from_set: bool = False,
) -> None:
    """
    Multi-purpose setter:
      - Default:              SET key value EX ttl   (plain string)
      - is_set_member=True:   SADD key value         (add to a Redis Set)
      - remove_from_set=True: SREM key value         (remove from a Redis Set)

    Raises RedisUnavailableError on failure — never silently swallows errors.
    """
    try:
        if remove_from_set:
            redis_db.srem(key, value)
        elif is_set_member:
            redis_db.sadd(key, value)
        else:
            redis_db.set(key, value, ex=ttl_seconds)
    except redis.RedisError as e:
        logging.error(f"Redis SET error [{key}]: {e}")
        raise RedisUnavailableError(f"Could not write to Redis: {e}") from e


def delete_from_cache(key: str) -> None:
    """
    DEL a key.
    Raises RedisUnavailableError on failure.
    """
    try:
        redis_db.delete(key)
    except redis.RedisError as e:
        logging.error(f"Redis DEL error [{key}]: {e}")
        raise RedisUnavailableError(f"Could not delete from Redis: {e}") from e


def scan_keys(set_key: str) -> list[str]:
    """
    SMEMBERS — return all members of a Redis Set.
    Raises RedisUnavailableError on failure.
    """
    try:
        return list(redis_db.smembers(set_key))
    except redis.RedisError as e:
        logging.error(f"Redis SMEMBERS error [{set_key}]: {e}")
        raise RedisUnavailableError(f"Could not scan Redis set: {e}") from e


def update_room(room_id: str, room_dict: dict, ttl_seconds: int = ROOM_TTL) -> None:
    """
    Overwrite the full room blob in Redis.
    Raises RedisUnavailableError on failure.
    """
    set_to_cache(ROOM_KEY.format(room_id), json.dumps(room_dict), ttl_seconds)
