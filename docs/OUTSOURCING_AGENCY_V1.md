# Buddy Agency Outsourcing Platform V1

## Purpose

Buddy Agency is the client-facing outsourcing layer for the Buddy ecosystem. A client describes a business process and intended outcome. The agency then scopes the work, recommends a service line and specialist team, proposes automation opportunities, sets human approval gates, and prepares a verifiable delivery plan.

AutoGenius remains the coordinator. Specialist agents perform bounded work under a shared policy. The owner/client process owner retains final authority.

## Service lines in the demo

- Payroll operations support
- Finance operations
- Customer support
- Business operations
- Research and intelligence
- Sales and marketing operations
- Software engineering
- IT and computer operations
- Document and administration

These are proposed service categories. A listing does not imply that a production connector, qualified professional, or live service team is currently available.

## Client workflow

1. **Intake:** collect a high-level process description, country, team size, systems by name, intended outcome and data classification. Do not collect credentials, bank details, raw employee records or personal contact details in the prototype.
2. **Discovery:** map steps, hand-offs, volume, service levels, dependencies and failure paths.
3. **Recommendation:** rank candidate automation opportunities and identify prerequisites, business owner and human reviewers.
4. **Model plan:** propose capabilities such as classification, document extraction, retrieval ranking, forecasting and anomaly detection. The current prototype uses deterministic rules only; no external or local ML model is connected or trained.
5. **Sandbox pilot:** work only with synthetic or redacted data, measure quality and compare against a human baseline.
6. **Controlled operation:** enable specific adapters only after separate identity, privacy, budget, security, legal and owner approval gates pass.
7. **Continuous review:** monitor quality, cost, latency, drift, exceptions and rollback readiness.

## Agent roles and permission boundary

| Role | Allowed prototype actions |
|---|---|
| Coordinator | Classify request, recommend a plan, delegate a bounded task |
| Analyst | Inspect metadata, read anonymised samples, summarise, draft recommendations |
| Service specialist | Draft outputs, prepare reconciliation drafts, flag exceptions |
| Quality reviewer | Review drafts and compare checks |
| Operations agent | Queue an approved task; it cannot execute it |
| Computer agent | Propose a computer operation; it cannot run it |

Unknown roles, unregistered actions, missing resource scopes and mismatched privileges fail closed.

### Action policy

- Advisory actions can be proposed within a declared scope. They do not modify source records.
- Business-record changes, external messages, computer control and deployments require scoped owner approval and a separately reviewed adapter. The prototype still does not execute them.
- Payroll submission, statutory filing, compliance sign-off and movement of money are blocked in the prototype.
- An approval record is not an execution grant. Future approvals must be short-lived, idempotent, task-bound, resource-bound and auditable.

## ML and model governance

The model layer must remain provider-neutral and separate from the agency policy engine. Candidate capabilities are:

- Classification and routing
- Document extraction
- Retrieval and ranking
- Forecasting
- Anomaly detection
- Process mining
- Language and code drafting

Before a model can handle business data, require an approved provider/local adapter, model identifier and version, data-processing agreement or equivalent controls, budget ceiling, purpose limitation, tenant isolation, evaluation set, quality threshold, human escalation, drift monitoring and rollback. Training or fine-tuning requires explicit dataset rights, minimisation, provenance, retention and owner approval. No model may grant itself new permissions.

## Payroll-specific safety

The payroll example is limited to planning input-completeness checks, exception triage, reconciliation drafts and non-posting GL export preparation. It does not calculate final pay, issue payslips, file statutory returns, interpret labour or tax law, approve payroll, or make payments.

A qualified local payroll/compliance professional must validate country-specific rules and review any live payroll process. Human sign-off remains mandatory for payroll runs, payslip release, statutory submissions and payments. The demo must never ingest real employee identities, bank details or salary records.

## API

- GET /api/agency/catalog
- POST /api/agency/intake
- GET /api/agency/intakes
- POST /api/agency/permission-check

The current intake index is in-memory and retains only an intake ID, service, country, timestamp and status. It does not retain process descriptions, company names, contact details or documents.

## Local demo

Run the existing Forge environment and open:

- http://127.0.0.1:8761/ — unified workflow demo
- http://127.0.0.1:8761/agency — outsourcing intake and permission demo

No provider calls, external communications, payroll actions, money movement, device control or computer execution occur.
