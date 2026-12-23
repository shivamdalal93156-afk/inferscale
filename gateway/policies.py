import random


def available(workers, exclude=None):
    return [
        w for w in workers if w is not exclude and w.healthy and w.inflight < w.limit
    ]


def round_robin(workers, cursor, exclude=None):
    choices = available(workers[cursor:] + workers[:cursor], exclude)
    if not choices:
        raise ValueError("No capacity")
    return choices[0]


def least_connections(workers, exclude=None):
    return min(available(workers, exclude), key=lambda w: (w.inflight, random.random()))
