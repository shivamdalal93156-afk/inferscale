import os


def settings():
    key = os.environ["API_KEY"]
    if not key:
        raise ValueError("Empty API_KEY")
    return key, os.getenv("POLICY", "least-connections"), os.getenv("CACHE", "1") == "1"
