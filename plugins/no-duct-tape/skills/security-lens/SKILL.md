---
name: security-lens
description: Security lens for designing, building or reviewing software, including security products and AI agents. Use when the work touches authentication, authorization, user input, secrets, sensitive data, external integrations, LLM or agent tools, or when the product itself is a security tool.
---

# Security lens

Security is part of "done", not a later pass. Apply this lens at design time and before finishing any change in its scope.

## 1. Model the threats (5 minutes, every time)
- **Assets**: what is worth stealing, changing or breaking (data, credentials, money, availability, the agent's tool access).
- **Entry points and trust boundaries**: every place input crosses from less trusted to more trusted: HTTP, CLI args, files, queues, webhooks, third-party APIs, model output, tool results, documents an agent reads.
- **Actors**: anonymous user, authenticated user, other tenant, admin, compromised dependency, malicious content fed to a model.
- For each boundary, ask: who can send what here, and what is the worst thing it can make the system do?

## 2. Check the usual failure points
- **Authorization** on every operation, server-side, per object (not only per route). Tenant isolation on every query.
- **Input**: validated by allow-list at the boundary; parameterized queries; no shell, template or path built from input; safe deserialization; output encoding for the context it lands in.
- **Secrets**: none in code, logs, errors, URLs or client bundles; least-privilege credentials; rotation possible.
- **Data**: minimum collected, encrypted where it matters, retention defined, sensitive fields kept out of logs and analytics.
- **Dependencies**: pinned, from trusted sources, no known critical vulnerabilities (run the ecosystem's audit tool).
- **Failure**: errors fail closed; messages don't leak internals; rate limits on expensive or sensitive operations; audit log for security-relevant actions.

## 3. AI and agent components
- Treat model output and anything the model read (web pages, files, emails, tool results) as untrusted input: it can carry prompt injection.
- Give tools the least privilege they need; require human approval for consequential or irreversible actions; never let model output reach a shell, query or file path unvalidated.
- Validate structured output against a schema; handle refusals, timeouts and wrong answers explicitly.
- Log decisions and tool calls so a human can reconstruct what happened. Reference: OWASP Top 10 for LLM Applications.

## 4. When the product is a security tool
Hold its content to the standard a practitioner would: correct terminology, sound methodology, conclusions traceable to evidence, explicit handling of false positives and false negatives, provenance of every indicator or detection. Map to frameworks only where they add precision for the user, never to pad features:
- MITRE ATT&CK for adversary behaviour and detection coverage; MITRE D3FEND for countermeasures.
- NIST CSF, CIS Controls, ISO/IEC 27001 for control and governance language.
- OWASP ASVS and Top 10 for application security requirements.

## 5. Prove it
For each risk you addressed, add a test that would fail if the protection were removed (unauthorized access returns 403, injection payload is rejected, secret absent from logs). Put those commands in the contract's Verify block. Risks inside the task are fixed, not listed. A risk you found outside the task goes under **Open** as `Out of scope: <risk, severity> — <why it matters>`.
