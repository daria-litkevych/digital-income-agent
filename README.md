# Digital Product Studio

A private studio where the user is the director and the agents are her team. The current work is to finish and prove the agent team using the user's own real assignments. Products for external users are a later studio capability, after the user confirms the agents are ready.

## Current priority — agent team readiness

- Build and complete the internal agent studio before publishing agents online or researching what external product to make.
- The user directs the agents and tests their readiness by giving them her own assignments.
- Do not resume external product opportunity research, product selection, launch preparation or publication until the user has reviewed the agents on her assignments and explicitly confirms the team is ready.
- External digital products remain a future goal of the studio, not the current task. Existing product workspaces and reports are historical artifacts and do not change this priority.

## Long-term business goal

Build a mostly automated digital-product portfolio targeting **€1,000/month within five years**, with an initial revenue milestone of €100–300. The operating principle is to ship simple products that solve a concrete job and are immediately usable—not generic templates or generic AI wrappers.

## Studio operating model

When the studio is ready and the user chooses to start an external product, that product can follow this lifecycle:

1. Opportunity discovery across consumer, small-business and independent-professional markets.
2. Evidence collection: customer pain, workarounds, competitors, substitutes, pricing and distribution.
3. Opportunity scoring and validation experiments.
4. Product requirements, user journey and prototype.
5. MVP development in an isolated product workspace.
6. Quality assurance, privacy and usability checks.
7. Sales assets and marketplace listing preparation.
8. Explicit user approval before any public listing, payment, outreach or account change.
9. Analytics, iteration or product retirement based on actual behaviour.

Previous opportunity candidates are historical hypotheses, not active assignments. See [evidence grading rules](docs/EVIDENCE_GRADING.md) for research standards.

## Current technical state — important distinction

The repository currently contains a **deterministic Python workflow**, not a fully autonomous AI studio.

- `agent/main.py` collects Google News RSS discovery signals. It now collects Google News RSS discovery signals across B2C, B2B and prosumer. RSS is a weak discovery input, not customer research or demand validation.
- `agent/engine.py` contains five deterministic specialist handlers.
- `agent/project_manager.py` executes one eligible task per run, checks dependencies, persists state and produces reports.
- `agent/brain.py` now defines nine specialist roles and a guarded structured-output dispatcher. It defaults to an explicitly labelled offline mock; Project Manager integration, role evaluations and live budget-gated dispatch are still in progress.
- `agent/llm.py` provides a provider-neutral client and offline mock. The live client is **not enabled** in scheduled runs.
- `agent/spend_ledger.py` protects future live calls with reservations and settlement. No live provider request or charge is enabled.
- `dashboard/` displays project plan, task, research and finance snapshots.
- `tests/` and GitHub Actions provide automated checks.

The current phase is **agent team readiness and user-directed evaluation**. The guarded Agent Brain, role specialists and local-model path are implemented to varying levels, but the user must validate them through her own assignments before the team is called ready. Scheduled automation remains deterministic; local inference is opt-in, and paid inference is disabled by default. See [docs/AGENT_BRAIN.md](docs/AGENT_BRAIN.md).

## Specialist roster

| Role | Current status |
|---|---|
| Project Manager | Deterministic workflow handler; Agent Brain routing in progress |
| Market Researcher | RSS discovery and evidence organisation; role prompt/dispatcher registered, task tools and evals pending |
| Business Analyst | Deterministic analysis; role prompt/dispatcher registered, task tools and evals pending |
| Product Strategist | Deterministic candidate comparison; role prompt/dispatcher registered, task tools and evals pending |
| Product Designer | Planned |
| Developer | Planned |
| Quality Controller | Deterministic evidence checks; role prompt/dispatcher registered, task tools and evals pending |
| Growth & Launch | Planned |

## Product portfolio

Discovery is deliberately open across three segments:

- **B2C:** personal-finance decision tools, low-friction life-admin tools, modular wedding planning.
- **B2B:** micro-business admin workflows, focused operations tools, café/hospitality tools.
- **Prosumer:** freelancer scope/pricing tools and creator workflow utilities.

These examples are research candidates only. The studio must compare them using evidence and buildability rather than choosing based on personal preference or trend articles.

## Budget, privacy and approval gates

- Initial project budget: €0–50; preferred recurring cost: ≤€10/month.
- No paid API, subscription, domain, hosting change, credit purchase or other spending without explicit approval.
- No customer outreach or public publishing without explicit approval.
- Keep source, research and product work private until a specific launch is approved.
- Do not treat marketplace search volume, competitor existence or anecdotal posts as proof of sales or willingness to pay.
- GitHub Actions usage remains subject to the GitHub account plan and limits.
- Netlify auto-publishing remains locked. The €9 plan upgrade is a recorded expense; verify renewal terms before recommending further use.

## Local test

```bash
python -m unittest discover -s tests -v
```

## Scheduled workflow

GitHub Actions runs the bounded workflow on its configured schedule or by manual dispatch. It runs tests, collects RSS signals, executes one Project Manager task, syncs snapshots and commits changed state. The workflow does not make paid LLM calls, contact customers or publish products.

See [docs/DIGITAL_PRODUCT_STUDIO.md](docs/DIGITAL_PRODUCT_STUDIO.md) for the architecture and implementation roadmap.
