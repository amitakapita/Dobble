class RedisUnavailableError(Exception):
    """Redis is down or unreachable"""
    pass

class RoomNotFoundError(Exception):
    """Requested room does not exist."""
    pass