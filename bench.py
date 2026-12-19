"""Measures speed, accuracy and growth, and writes the numbers to bench_results.md.
Run:  python3 bench.py        (takes under a minute)

Everything here uses FAKE data made by this script. Times depend on your computer.
"""
import os
import random
import statistics
import tempfile
import time

from memory_ledger import MemoryLedger, now

SEED = 42
ADJECTIVES = ["home", "work", "favorite", "current", "previous", "preferred", "primary",
              "backup", "emergency", "billing", "shipping", "secondary", "native", "usual",
              "main", "first", "last", "new", "old", "daily"]
NOUNS = ["city", "food", "phone", "email", "color", "language", "hobby", "employer",
         "address", "pet", "car", "school", "sport", "music", "drink", "team", "book",
         "movie", "device", "airline"]
TOPICS = [f"{a} {n}" for a in ADJECTIVES for n in NOUNS]      # 400 different topics


def bulk_load(m, rows):
    """Fast loading for the test setup only. (The real remember() is timed separately.)"""
    ts = now()
    m.con.executemany(
        "INSERT INTO facts (user_id, topic, value, source, status, created_at) "
        "VALUES (?, ?, ?, 'bench', 'active', ?)", [(u, t, v, ts) for u, t, v in rows])
    m.con.commit()


def timed_ms(fn, n):
    """Run fn() n times; return (median, 95th percentile) in milliseconds."""
    times = []
    for _ in range(n):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000)
    times.sort()
    return statistics.median(times), times[int(0.95 * (len(times) - 1))]


def many_users(total_facts, rng):
    """total_facts spread over users with 20 distinct topics each."""
    users = {}
    for u in range(total_facts // 20):
        users[f"user{u}"] = rng.sample(TOPICS, 20)
    rows = [(u, t, f"value{rng.randrange(10**6)}") for u, ts in users.items() for t in ts]
    return users, rows


def main():
    rng = random.Random(SEED)
    out = ["# Benchmark results", "",
           "Fake data. Times are in milliseconds on the computer that ran `bench.py`.", ""]

    # 1. Does lookup speed change when the TOTAL amount of data grows?
    out += ["## 1. Lookup speed as total data grows (20 facts per user, 500 lookups each)", "",
            "| Total facts | Median ms | 95th percentile ms |", "|---|---|---|"]
    for total in (1_000, 10_000, 100_000):
        m = MemoryLedger(":memory:", log_reads=False)
        users, rows = many_users(total, rng)
        bulk_load(m, rows)
        names = list(users)

        def one_lookup():
            u = rng.choice(names)
            m.recall(u, "what is the " + rng.choice(users[u]))

        med, p95 = timed_ms(one_lookup, 500)
        out.append(f"| {total:,} | {med:.3f} | {p95:.3f} |")
        m.close()

    # 2. The hard case: ONE user with a lot of facts (we score them all in Python).
    out += ["", "## 2. Worst case: one user with many facts (100 lookups each)", "",
            "| Facts for that one user | Median ms | 95th percentile ms |", "|---|---|---|"]
    for n in (1_000, 10_000, 50_000):
        m = MemoryLedger(":memory:", log_reads=False)
        bulk_load(m, [("big_user", f"item{i} thing", f"value{i}") for i in range(n)])
        med, p95 = timed_ms(lambda: m.recall("big_user", f"item{rng.randrange(n)}"), 100)
        out.append(f"| {n:,} | {med:.3f} | {p95:.3f} |")
        m.close()

    # 3. Cost of writing every read into the audit log, and of saving to a real file.
    out += ["", "## 3. Cost of the audit log and of saving to disk (300 operations each)", "",
            "| Setup | Median ms per operation |", "|---|---|"]
    for label, on_disk, log_reads in [("lookup, in memory, reads NOT logged", False, False),
                                      ("lookup, in memory, reads logged", False, True),
                                      ("lookup, file on disk, reads logged", True, True)]:
        with tempfile.TemporaryDirectory() as folder:
            m = MemoryLedger(os.path.join(folder, "b.db") if on_disk else ":memory:",
                             log_reads=log_reads)
            users, rows = many_users(2_000, rng)
            bulk_load(m, rows)
            names = list(users)
            med, _ = timed_ms(lambda: m.recall(rng.choice(names), "home city"), 300)
            out.append(f"| {label} | {med:.3f} |")
            m.close()
    for label, on_disk in [("save a fact with remember(), in memory", False),
                           ("save a fact with remember(), file on disk", True)]:
        with tempfile.TemporaryDirectory() as folder:
            m = MemoryLedger(os.path.join(folder, "b.db") if on_disk else ":memory:")
            counter = iter(range(10**9))
            med, _ = timed_ms(lambda: m.remember(f"user{next(counter)}", "home city", "Delhi"), 300)
            out.append(f"| {label} | {med:.3f} |")
            m.close()

    # 4. Accuracy.
    m = MemoryLedger(":memory:", log_reads=False)
    users, rows = many_users(10_000, rng)
    bulk_load(m, rows)
    values = {(u, t): v for u, t, v in rows}
    right = total = 0
    for u in rng.sample(list(users), 300):
        t = rng.choice(users[u])
        hits = m.recall(u, f"what is the {t}")
        total += 1
        right += bool(hits) and hits[0]["value"] == values[(u, t)]
    exact = 100 * right / total

    update_ok = update_total = 0
    for u in rng.sample(list(users), 100):
        t = rng.choice(users[u])
        res = m.remember(u, t, "brand new value", "bench")
        m.resolve_conflict(res["conflict_id"], accept_new=True, reviewer="bench")
        update_total += 1
        update_ok += m.recall(u, f"what is the {t}")[0]["value"] == "brand new value"
    m.close()

    paraphrases = [("home city", "where do I live"), ("favorite food", "what do I like to eat"),
                   ("pet name", "what is my dog called"), ("work email", "how do I reach them at the office"),
                   ("preferred language", "which tongue do they speak")]
    p = MemoryLedger(":memory:", log_reads=False)
    found = 0
    for topic, question in paraphrases:
        p.remember("u", topic, "something", "bench")
        found += bool(p.recall("u", question))
    p.close()

    out += ["", "## 4. Accuracy", "",
            "| Test | Result |", "|---|---|",
            f"| Ask with the topic's own words (e.g. 'what is the home city'), right fact ranked first | "
            f"{right}/{total} = {exact:.1f}% |",
            f"| After a human accepts a changed fact, recall returns the new value | "
            f"{update_ok}/{update_total} |",
            f"| Ask in DIFFERENT words (e.g. 'where do I live' for 'home city') | "
            f"{found}/{len(paraphrases)} found |", "",
            "The third row is the main limit: matching is by keywords, not by meaning."]

    text = "\n".join(out) + "\n"
    print(text)
    with open("bench_results.md", "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
