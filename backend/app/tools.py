"""Mock tools — the LangGraph loop chains at least 3 of these.

All data is fictional and all actions are SIMULATED: no real side effects.
Each tool records latency and a failure mode so fallback paths are testable:
pass ``fail=<tool>`` in the chat request's ``simulate_failure`` list.
"""
from __future__ import annotations

import time

MOCK_CUSTOMERS = {
    "demo@example.com": {
        "customer_id": "cust_001", "name": "Demo Customer",
        "subscription_tier": "pro", "contract_status": "active",
        "contract_renews": "2027-03-01", "monthly_spend_usd": 49,
        "plan": "Pro (monthly)",
    },
    "enterprise@example.com": {
        "customer_id": "cust_002", "name": "Enterprise Customer",
        "subscription_tier": "enterprise", "contract_status": "active",
        "contract_renews": "2027-01-15", "monthly_spend_usd": 1200,
        "plan": "Enterprise (annual)",
    },
    "free@example.com": {
        "customer_id": "cust_003", "name": "Free Customer",
        "subscription_tier": "free", "contract_status": "none",
        "contract_renews": None, "monthly_spend_usd": 0,
        "plan": "Free",
    },
}


class ToolError(Exception):
    pass


def _timed(name: str, fn, fail: bool):
    start = time.monotonic()
    if fail:
        raise ToolError(f"{name} timed out (simulated failure)")
    result = fn()
    return {"tool": name, "latency_ms": round((time.monotonic() - start) * 1000, 1),
            "result": result}


def get_identity(email: str, fail: bool = False):
    return _timed("get_identity",
                  lambda: MOCK_CUSTOMERS.get(email.lower())
                  or {"error": "no customer found for that email"}, fail)


def get_subscription_tier(customer_id: str, fail: bool = False):
    cust = next((c for c in MOCK_CUSTOMERS.values()
                 if c["customer_id"] == customer_id), None)
    return _timed("get_subscription_tier",
                  lambda: {"tier": cust["subscription_tier"], "plan": cust["plan"]}
                  if cust else {"error": "unknown customer"}, fail)


def get_contract_status(customer_id: str, fail: bool = False):
    cust = next((c for c in MOCK_CUSTOMERS.values()
                 if c["customer_id"] == customer_id), None)
    return _timed("get_contract_status",
                  lambda: {"contract_status": cust["contract_status"],
                           "renews": cust["contract_renews"]}
                  if cust else {"error": "unknown customer"}, fail)


def get_tier_docs(tier: str, fail: bool = False):
    """Tier-specific policy titles the agent may quote — chains off the tier tool."""
    from .policies import POLICIES
    return _timed("get_tier_docs",
                  lambda: {"tier": tier,
                           "docs": [p.title for p in POLICIES if p.tier in ("all", tier)]},
                  fail)


def simulate_action(action: str, customer_id: str, fail: bool = False):
    """Simulated action (e.g. 'reset_password', 'issue_credit'). Never real."""
    return _timed("simulate_action",
                  lambda: {"action": action, "customer_id": customer_id,
                           "status": "simulated — no real side effect",
                           "confirmation": f"SIM-{customer_id}-{action}"}, fail)
