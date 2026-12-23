from gateway.cache import key


def test_cache_identity():
    body = {"temperature": 0, "messages": [{"content": "a"}, {"content": "b"}]}
    assert key(body) == key(dict(reversed(list(body.items()))))
    assert key(body) != key({**body, "messages": body["messages"][::-1]})
    assert key(body) != key({**body, "max_tokens": 1})
