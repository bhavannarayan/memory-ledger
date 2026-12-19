# Benchmark results

Fake data. Times are in milliseconds on the computer that ran `bench.py`.

## 1. Lookup speed as total data grows (20 facts per user, 500 lookups each)

| Total facts | Median ms | 95th percentile ms |
|---|---|---|
| 1,000 | 0.081 | 0.132 |
| 10,000 | 0.083 | 0.136 |
| 100,000 | 0.090 | 0.151 |

## 2. Worst case: one user with many facts (100 lookups each)

| Facts for that one user | Median ms | 95th percentile ms |
|---|---|---|
| 1,000 | 4.616 | 6.132 |
| 10,000 | 103.050 | 145.869 |
| 50,000 | 301.217 | 809.895 |

## 3. Cost of the audit log and of saving to disk (300 operations each)

| Setup | Median ms per operation |
|---|---|
| lookup, in memory, reads NOT logged | 0.185 |
| lookup, in memory, reads logged | 0.206 |
| lookup, file on disk, reads logged | 8.480 |
| save a fact with remember(), in memory | 0.081 |
| save a fact with remember(), file on disk | 7.019 |

## 4. Accuracy

| Test | Result |
|---|---|
| Ask with the topic's own words (e.g. 'what is the home city'), right fact ranked first | 300/300 = 100.0% |
| After a human accepts a changed fact, recall returns the new value | 100/100 |
| Ask in DIFFERENT words (e.g. 'where do I live' for 'home city') | 0/5 found |

The third row is the main limit: matching is by keywords, not by meaning.
