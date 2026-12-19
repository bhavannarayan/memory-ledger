"""A short story that shows every feature. Run:  python3 demo.py"""
from memory_ledger import MemoryLedger


def show(title, rows):
    print(f"\n--- {title}")
    for r in rows:
        print("   ", r)


m = MemoryLedger(":memory:")

print("1) The agent learns two facts about customer_17.")
m.remember("customer_17", "home city", "Delhi", "signup form")
m.remember("customer_17", "employer", "Acme Traders", "signup form")

show("recall: 'what is the home city?'", m.recall("customer_17", "what is the home city?"))

print("\n2) A chat message says a different city. The ledger does NOT trust it yet.")
res = m.remember("customer_17", "home city", "Pune", "chat message")
print("   result:", res["result"])
show("recall again (old value stays, but is marked needs_review)",
     m.recall("customer_17", "what is the home city?"))
show("waiting for a human", m.open_conflicts())

print("\n3) A human reviewer accepts the new value.")
m.resolve_conflict(res["conflict_id"], accept_new=True, reviewer="analyst_asha")
show("recall after the decision", m.recall("customer_17", "what is the home city?"))

print("\n4) Everything that happened is in the audit log:")
for row in m.audit():
    print(f"    #{row['id']:<2} {row['action']:<9} {row['user_id']:<12} {row['detail']}")

print("\nStats:", m.stats())
m.close()
