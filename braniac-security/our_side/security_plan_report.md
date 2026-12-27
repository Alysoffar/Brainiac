# Base Security Engine Plan

Blueprint: **Smart College Campus MVP**

## Selected Tools

- `identity_pki`
- `macaroon_tokens`
- `quarantined_intake`
- `action_gateway`
- `supply_chain_registry`
- `a2a_signed_envelopes`
- `memory_broker_verifier`
- `audit_saga_wal`
- `safeclaw_sentinel`
- `ts_guard`
- `bpd_trust_monitor`
- `kill_switch_control_plane`
- `consensus_approval_queue`

## Agent Rules

- `campus_supervisor` (tier1_supervisor, medium): tools=[], sentinel=False, gateway=False
- `academic_advisor` (tier2_coordinator, medium): tools=[], sentinel=False, gateway=False
- `registrar_executor` (tier3_worker, high): tools=['commit_enrollment', 'update_grade'], sentinel=True, gateway=True
- `financial_aid_executor` (tier3_worker, high): tools=['issue_grant_disbursement'], sentinel=True, gateway=True
- `student_assistant` (tier3_worker, low): tools=[], sentinel=False, gateway=False

## Handoff Configuration

- SPIFFE template: `spiffe://client.local/role/{role_id}/run/{uuid}`
- Maximum token TTL: 30 minutes
- OWASP coverage: ASI01, ASI02, ASI03, ASI04, ASI05, ASI06, ASI07, ASI08, ASI09, ASI10
