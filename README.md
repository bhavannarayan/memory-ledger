# memory-ledger

A small memory tool for AI agents. It remembers facts about each user, flags new facts that disagree with old ones, lets a human decide, and keeps an audit log of everything.

Python and SQLite only. Nothing to install.

## The problemm
AI agents forget things or remember wrong things, and nobody can see why. When a user says one thing today and something different tomorrow, an agent that simply overwrites the old fact can be silently wrong, and there is no record of how it got there.

## What it does
- **Remembers** facts per user and keeps them after the program stops (SQLite file).
- **Recalls** the facts that best match a question, best match first.
- **Flags conflicts.** A different value for the same topic is *not trusted yet*. The old fact stays active and is marked `needs_review`.
- **Human review.** A person accepts or rejects the new value.
- **Audit log.** Every save, duplicate, conflict, review, forget and lookup is written down with a time.

## Try it
```bash
python3 demo.py                 # a short story showing every feature
python3 -m unittest -v          # 16 tests
python3 bench.py                # speed and accuracy numbers (about 20 seconds)
```

```python
from memory_ledger import MemoryLedger

m = MemoryLedger("ledger.db")
m.remember("customer_17", "home city", "Delhi", source="signup form")
m.remember("customer_17", "home city", "Pune", source="chat")   # -> conflict, held for review
m.recall("customer_17", "what is the home city?")               # -> Delhi, needs_review=True
m.resolve_conflict(1, accept_new=True, reviewer="asha")
```

## How it works
Three SQLite tables:

| Table | What it holds |
|---|---|
| `facts` | user, topic, value, source, time, and a status: `active`, `pending`, `superseded`, `rejected`, `forgotten` |
| `conflicts` | the old fact, the new fact, and whether a human has decided (`open`, `accepted`, `rejected`) |
| `audit_log` | one row for every action |

Recall scores each of a user's active facts by keywords: a matching topic word is worth 2 points, a matching value word 1 point. Ties go to the newer fact. An index on `(user_id, status)` means a lookup only touches that one user's facts.

## Decisions I made, and why
- **Hold conflicting facts for a human instead of overwriting.** In regulated work such as banking back-office, a wrong silent update is worse than a slow one.
- **Old facts are never deleted.** They become `superseded`, `rejected` or `forgotten`, so the audit trail stays complete.
- **A second different claim is blocked while a review is open.** This keeps the review queue simple. The cost is that the blocked claim is logged but not stored.
- **SQLite.** One file, no server, and a real SQL index.
- **Keyword matching, not AI search.** It is easy to explain and test. See the limits below.

## Results
Fake data, measured by `bench.py` (full tables in `bench_results.md`). Times depend on the computer.

| Measure | Result |
|---|---|
| Lookup, 100,000 facts spread over 5,000 users | about 0.05 ms (median) |
| Lookup, one user with 1,000 / 10,000 / 50,000 facts | about 2 ms / 24 ms / 126 ms |
| Save one fact, file on disk | about 0.5 ms |
| Right fact ranked first, query uses the topic's words | 300 of 300 |
| After a human accepts a change, recall returns the new value | 100 of 100 |
| Query in different words ("where do I live" for "home city") | 0 of 5 |

What these say: lookup time does **not** grow with the total amount of data, because only one user's facts are scanned. It **does** grow with the number of facts for a single user, roughly in a straight line.

## Limits (honest)
- Matching is by keywords, not meaning. A question in different words finds nothing (0 of 5 above). Real memory systems use embeddings for this.
- The 100% accuracy is on easy, made-up data where every topic is a distinct short phrase. It shows the logic is correct, not that it would be 100% on real conversations.
- One user with tens of thousands of facts gets slow (126 ms at 50,000).
- Only fake data. No real user data, and no authentication.
- It is one process on one SQLite file, not a distributed system, so it does not claim to handle large-scale traffic.
- Reads are logged by default, which adds a write to every lookup. Turn it off with `MemoryLedger(path, log_reads=False)`.

## Next steps
- Search by meaning (embeddings) so different wording still works.
- Let the review queue handle several claims for the same topic.
- A small web page for the reviewer.

## About how this was built
Built with help from an AI assistant (Claude). I am reading and testing every part, and I keep changing it.

My own changes so far:
- Added "please" to the STOPWORDS list so it is ignored when matching.
