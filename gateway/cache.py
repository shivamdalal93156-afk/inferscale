import hashlib
import json

from cachetools import TTLCache


def key(body):
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def create():
    return TTLCache(maxsize=1000, ttl=3600)
