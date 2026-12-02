# memory-ledger

A small memory tool for AI agents that remembers facts, flags conflicts and keeps an audit log.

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
