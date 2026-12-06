# memory-ledger

A smmmall memory tool for AI agents that remembers facts, flags conflicts and keeps an audit log.

## The problem
AI agents forget things or remember wrong things, and nobody can see why.

## What it will do
- Remember facts for each user and keep them saved (persistence)
- Find the right memory later (retrieval)
- Pick the most relevant one (relevance)
- Flag a new fact that conflicts with an old one, for a human to check
- Keep a log of every change (audit log)

## What I will measure
- Speed (how long a lookup takes)
- Accuracy (does it return the right fact)
- How it behaves as the data grows

## Status
Day 2: plan written. Next: build the first version in Python and SQL. 
## How it will work
1. A fact comes in, for example "User lives in Delhi".
2. The tool saves it in a database table with the user, the time and where it came from.
3. If a new fact disagrees with an old one ("User lives in Pune"), it flags the conflict for a human to check.
4. When asked, it finds the facts that match the question and returns the newest, most relevant one.
5. Every save, flag and lookup is written to an audit log.
## Limits (honest)
- Only fake test data, no real user data
- Simple keyword matching, not AI search
- Not built for huge scale, only to show the idea
