MAX_BATCH = 100000


def available_count(intros, mains, excluded=()):
    a, b = set(intros), set(mains)
    return len(a) * len(b) - sum(x in a and y in b for x, y in set(excluded))
