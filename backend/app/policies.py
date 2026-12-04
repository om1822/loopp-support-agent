"""Seed support-policy docs (MOCK data — fictional company, fictional policies).

10 docs, each a short policy a support agent would actually quote. Chunking
(~400-600 tokens / ~80 overlap) lives in retrieval.py.
"""
from dataclasses import dataclass


@dataclass
class PolicyDoc:
    doc_id: str
    title: str
    tier: str  # free | pro | enterprise — which tiers the policy applies to
    text: str


POLICIES: list[PolicyDoc] = [
    PolicyDoc("billing-001", "Billing cycle and invoices", "all",
              "Invoices are issued on the anniversary of your subscription start date. "
              "You can download any invoice from Settings > Billing > Invoices. Failed payments "
              "retry automatically after 24 hours and again after 72 hours; after the second "
              "failed retry the workspace is paused (not deleted) until payment succeeds."),
    PolicyDoc("refund-001", "Refunds", "all",
              "Refunds are available within 14 days of a charge for annual plans and within "
              "7 days for monthly plans, provided the workspace used fewer than 100 agent "
              "conversations in that period. Refunds go back to the original payment method "
              "within 5-10 business days. Usage beyond the limit, or a refund requested after "
              "the window, is escalated to a human agent — the AI agent must not promise a refund."),
    PolicyDoc("plan-change-001", "Changing plans", "all",
              "You can upgrade at any time; the new plan takes effect immediately and the "
              "remaining days on the old plan are credited pro-rata. Downgrades take effect at "
              "the next renewal date. Switching from monthly to annual billing applies a 20% "
              "discount from the next invoice."),
    PolicyDoc("cancel-001", "Cancellation", "all",
              "Cancel from Settings > Subscription > Cancel. Cancellation takes effect at the "
              "end of the current billing period and your data is retained for 30 days after "
              "cancellation, then deleted. Enterprise contracts cannot be cancelled self-serve; "
              "contact your account manager at least 30 days before renewal."),
    PolicyDoc("sla-001", "Support SLAs by tier", "all",
              "Free tier: community support, best effort. Pro tier: email support, first response "
              "within 1 business day. Enterprise tier: 24/7 chat and phone, first response within "
              "1 hour, 99.9% uptime SLA, and a named support engineer. SLA credits are 10% of the "
              "monthly fee per 0.1% below the SLA, capped at 50%."),
    PolicyDoc("data-001", "Data export and deletion", "all",
              "You can export all workspace data (conversations, policies, settings) as JSON or "
              "CSV from Settings > Data > Export. Exports are prepared within 24 hours and the "
              "download link expires after 7 days. Deletion requests are processed within 30 days "
              "and confirmed by email; backups are purged within a further 30 days."),
    PolicyDoc("access-001", "Account access and SSO", "pro",
              "Pro and Enterprise workspaces support SSO (SAML/OIDC) and SCIM provisioning. "
              "Free workspaces use email + password and optional two-factor authentication. "
              "If you are locked out, use the password-reset link; after 5 failed attempts the "
              "account locks for 15 minutes. SSO configuration changes require a workspace admin."),
    PolicyDoc("downtime-001", "Downtime credits", "enterprise",
              "Enterprise customers receive service credits when uptime falls below 99.9% in a "
              "calendar month: 10% of the monthly fee per 0.1% shortfall, capped at 50%. Credits "
              "are applied automatically to the next invoice; no action is needed. Pro and Free "
              "tiers are not eligible for downtime credits."),
    PolicyDoc("security-001", "Security and privacy", "all",
              "All data is encrypted in transit (TLS 1.2+) and at rest (AES-256). We are SOC 2 "
              "Type II certified and GDPR compliant. Customer conversation data is never used to "
              "train models. Data residency is US by default; EU residency is available on "
              "Enterprise plans on request."),
    PolicyDoc("integrations-001", "Integrations", "pro",
              "Pro and Enterprise workspaces can connect Slack, Zendesk, Salesforce, and "
              "HubSpot. Each integration needs a workspace admin to authorise it, and tokens can "
              "be revoked at any time from Settings > Integrations. The free tier includes a "
              "read-only Slack notification integration only."),
]
