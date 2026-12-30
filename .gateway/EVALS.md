# Evaluation plan

## Current status
No quality claims or routing wins are made. M0 uses one local model adapter and does not route among providers.

## M1 eval requirements
- Curate synthetic, non-sensitive prompts with expected task-quality labels.
- Record model/provider provenance, cache state, model-reported tokens, latency, and measured cost; never include real tenant prompts unless explicitly consented.
- Compare static cheap-first routing to a fixed baseline on held-out examples; report paired quality delta and cost ratio.
- Do not promote routing policy without held-out improvement, safety checks, and a rollback artifact.
