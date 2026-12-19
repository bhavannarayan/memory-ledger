"""Memory Ledger: a tiny memory store for AI agents.

It does five things:
  1. remember()          save a fact about a user (and keep it after the program stops)
  2. recall()            find the facts that best match a question
  3. conflict flagging   a new fact that disagrees with an old one is NOT trusted yet
  4. resolve_conflict()  a human accepts or rejects the new fact
  5. audit log           every save, flag, review and lookup is written down

Only the Python standard library is used (SQLite is built in).
"""
import re
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    topic      TEXT NOT NULL,        -- e.g. 'home city'
    value      TEXT NOT NULL,        -- e.g. 'Delhi'
    source     TEXT NOT NULL,        -- where we learned it, e.g. 'signup form'
    status     TEXT NOT NULL CHECK (status IN
                 ('active', 'pending', 'superseded', 'rejected', 'forgotten')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_user_status ON facts (user_id, status);

CREATE TABLE IF NOT EXISTS conflicts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    old_fact_id INTEGER NOT NULL REFERENCES facts (id),
    new_fact_id INTEGER NOT NULL REFERENCES facts (id),
    status      TEXT NOT NULL CHECK (status IN ('open', 'accepted', 'rejected')),
    created_at  TEXT NOT NULL,
    resolved_by TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    action  TEXT NOT NULL,
    user_id TEXT NOT NULL,
    detail  TEXT NOT NULL
);
"""

# Words that carry no meaning for matching ("what is the ..."), so we ignore them.
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "what", "which", "where", "who",
    "does", "do", "did", "of", "in", "on", "my", "me", "i", "user", "their",
    "his", "her", "to", "for", "and", "or",
    "please",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_topic(text):
    """'  Home   CITY ' -> 'home city'"""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def keywords(text):
    """Split text into lowercase words and drop the stopwords."""
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]


class MemoryLedger:
    def __init__(self, path=":memory:", log_reads=True):
        self.log_reads = log_reads          # write every recall() into the audit log?
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)

    def close(self):
        self.con.close()

    # ---------------------------------------------------------------- helpers
    def _log(self, action, user_id, detail):
        self.con.execute(
            "INSERT INTO audit_log (ts, action, user_id, detail) VALUES (?, ?, ?, ?)",
            (now(), action, user_id, detail),
        )

    def _add_fact(self, user_id, topic, value, source, status):
        cur = self.con.execute(
            "INSERT INTO facts (user_id, topic, value, source, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, topic, value, source, status, now()),
        )
        return cur.lastrowid

    def _open_conflict_for_topic(self, user_id, topic):
        return self.con.execute(
            "SELECT c.id FROM conflicts c JOIN facts f ON f.id = c.new_fact_id "
            "WHERE c.user_id = ? AND c.status = 'open' AND f.topic = ?",
            (user_id, topic),
        ).fetchone()

    # ------------------------------------------------------------- 1. remember
    def remember(self, user_id, topic, value, source="user"):
        """Save a fact. Returns a dict whose 'result' says what happened:
        saved | duplicate | conflict | blocked"""
        topic = clean_topic(topic)
        value = value.strip()
        if not user_id or not topic or not value:
            raise ValueError("user_id, topic and value must not be empty")

        with self.con:  # one transaction: the fact and its log line are saved together
            active = self.con.execute(
                "SELECT * FROM facts WHERE user_id = ? AND topic = ? AND status = 'active'",
                (user_id, topic),
            ).fetchone()

            # Case A: we know nothing about this topic yet -> just save it.
            if active is None:
                fact_id = self._add_fact(user_id, topic, value, source, "active")
                self._log("remember", user_id,
                          f"fact #{fact_id}: {topic} = {value} (source: {source})")
                return {"result": "saved", "fact_id": fact_id}

            # Case B: same value again -> nothing new to store.
            if active["value"].lower() == value.lower():
                self._log("duplicate", user_id, f"{topic} = {value} already known")
                return {"result": "duplicate", "fact_id": active["id"]}

            # Case C: a review is already waiting for this topic -> do not pile up.
            waiting = self._open_conflict_for_topic(user_id, topic)
            if waiting is not None:
                self._log("blocked", user_id,
                          f"{topic} = {value} not stored: conflict #{waiting['id']} still open")
                return {"result": "blocked", "conflict_id": waiting["id"]}

            # Case D: a different value -> keep the old one, hold the new one for a human.
            new_id = self._add_fact(user_id, topic, value, source, "pending")
            cur = self.con.execute(
                "INSERT INTO conflicts (user_id, old_fact_id, new_fact_id, status, created_at) "
                "VALUES (?, ?, ?, 'open', ?)",
                (user_id, active["id"], new_id, now()),
            )
            self._log("conflict", user_id,
                      f"{topic}: '{active['value']}' (fact #{active['id']}) vs "
                      f"'{value}' (fact #{new_id}, source: {source}) -> conflict #{cur.lastrowid}")
            return {"result": "conflict", "fact_id": new_id,
                    "old_fact_id": active["id"], "conflict_id": cur.lastrowid}

    # --------------------------------------------------------------- 2. recall
    def recall(self, user_id, query, limit=3):
        """Return the best-matching ACTIVE facts for a question, best first.
        Matching is by keywords only: a topic word counts 2 points, a value word 1."""
        wanted = set(keywords(query))
        rows = self.con.execute(
            "SELECT * FROM facts WHERE user_id = ? AND status = 'active'", (user_id,)
        ).fetchall()
        under_review = {r["old_fact_id"] for r in self.con.execute(
            "SELECT old_fact_id FROM conflicts WHERE user_id = ? AND status = 'open'",
            (user_id,))}

        scored = []
        for r in rows:
            score = (2 * len(wanted & set(keywords(r["topic"])))
                     + len(wanted & set(keywords(r["value"]))))
            if score > 0:
                scored.append((score, r["id"], r))
        scored.sort(key=lambda s: (s[0], s[1]), reverse=True)  # best score, then newest

        results = [{
            "fact_id": r["id"], "topic": r["topic"], "value": r["value"],
            "source": r["source"], "score": score,
            "needs_review": r["id"] in under_review,   # a newer, different claim is waiting
        } for score, _, r in scored[:limit]]

        if self.log_reads:
            with self.con:
                self._log("recall", user_id, f"query '{query}' -> {len(results)} result(s)")
        return results

    # ------------------------------------------------------ 3. human review
    def open_conflicts(self, user_id=None):
        """List the conflicts waiting for a human."""
        sql = ("SELECT c.id AS conflict_id, c.user_id, fo.topic, "
               "fo.value AS old_value, fn.value AS new_value, fn.source AS new_source "
               "FROM conflicts c "
               "JOIN facts fo ON fo.id = c.old_fact_id "
               "JOIN facts fn ON fn.id = c.new_fact_id "
               "WHERE c.status = 'open'")
        args = ()
        if user_id is not None:
            sql += " AND c.user_id = ?"
            args = (user_id,)
        return [dict(r) for r in self.con.execute(sql + " ORDER BY c.id", args)]

    def resolve_conflict(self, conflict_id, accept_new, reviewer):
        """A human decides: accept_new=True keeps the new value, False keeps the old one."""
        with self.con:
            c = self.con.execute("SELECT * FROM conflicts WHERE id = ?", (conflict_id,)).fetchone()
            if c is None:
                raise ValueError(f"no conflict with id {conflict_id}")
            if c["status"] != "open":
                raise ValueError(f"conflict {conflict_id} is already {c['status']}")
            if accept_new:
                self.con.execute("UPDATE facts SET status = 'superseded' WHERE id = ?", (c["old_fact_id"],))
                self.con.execute("UPDATE facts SET status = 'active' WHERE id = ?", (c["new_fact_id"],))
                outcome = "accepted"
            else:
                self.con.execute("UPDATE facts SET status = 'rejected' WHERE id = ?", (c["new_fact_id"],))
                outcome = "rejected"
            self.con.execute(
                "UPDATE conflicts SET status = ?, resolved_by = ? WHERE id = ?",
                (outcome, reviewer, conflict_id),
            )
            self._log("resolve", c["user_id"],
                      f"conflict #{conflict_id} {outcome} by {reviewer}")
        return outcome

    # ------------------------------------------------------------------ forget
    def forget(self, user_id, topic):
        """Stop using the active fact for a topic (the row is kept for the audit trail)."""
        topic = clean_topic(topic)
        with self.con:
            active = self.con.execute(
                "SELECT id FROM facts WHERE user_id = ? AND topic = ? AND status = 'active'",
                (user_id, topic),
            ).fetchone()
            if active is None:
                return {"result": "nothing_to_forget"}
            waiting = self._open_conflict_for_topic(user_id, topic)
            if waiting is not None:
                return {"result": "blocked", "conflict_id": waiting["id"]}
            self.con.execute("UPDATE facts SET status = 'forgotten' WHERE id = ?", (active["id"],))
            self._log("forget", user_id, f"fact #{active['id']} ({topic}) forgotten")
            return {"result": "forgotten", "fact_id": active["id"]}

    # --------------------------------------------------------------- audit/info
    def audit(self, user_id=None, limit=100):
        """Newest-last list of everything that happened."""
        sql, args = "SELECT * FROM audit_log", ()
        if user_id is not None:
            sql += " WHERE user_id = ?"
            args = (user_id,)
        rows = self.con.execute(sql + " ORDER BY id DESC LIMIT ?", args + (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def stats(self):
        by_status = {r["status"]: r["n"] for r in self.con.execute(
            "SELECT status, COUNT(*) AS n FROM facts GROUP BY status")}
        return {
            "facts": by_status,
            "open_conflicts": self.con.execute(
                "SELECT COUNT(*) FROM conflicts WHERE status = 'open'").fetchone()[0],
            "audit_rows": self.con.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0],
        }
