# Ohara

Every time I want to learn a new DS topic, I end up with dozens of papers and no clear starting point. I want to search once and see what to read first, why it matters, and how the papers fit together.

## What a search should do

Take a topic like diffusion policy learning. If a term has two plausible meanings, ask which one I meant.

1. Search arXiv with up to five variations. Aim for 150 papers across older work, surveys and recent papers. Merge duplicate arXiv IDs.
2. Use a local cross-encoder to shortlist 40. Have the LLM pick up to 20 and explain each choice. Leave slots empty if the papers don't fit.
3. Extract the problem, method, results and contribution from each abstract. Keep the supporting text. Show “Not reported” when the abstract leaves something out.
4. Group the papers by research question. Explain where approaches disagree, which questions remain open and what to read first.

Show the actual counts as each step finishes. With fewer than five papers, show summaries only. With five to nine, flag limited coverage.

## What I want to see

Open the overview with a short explanation and a starting paper. Keep the map, reading path, papers and research gaps one tab away. Selecting a paper should open its evidence beside the map without losing my place. Keep a keyboard-accessible list too.

Label inferred links and hypotheses. Every factual claim needs a source I can open. An abstract can't tell me how influential a paper is or whether the whole field considers a problem unsolved.

## Build order

1. Connect Next.js, FastAPI and SQLite.
2. Retrieve papers and save a fixed set for ranking tests.
3. Compare arXiv ranking, the cross-encoder, the LLM and both models together.
4. Extract and synthesize findings. Check sources before publishing a map.
5. Save jobs and progress in SQLite. Stream updates with SSE. On refresh, reuse unchanged analyses and keep the last good map if an update fails.
6. Build the search, library and reading views.
7. Add the interactive map with React Flow and D3.
8. Test the full workflow before release.

Full PDFs, scheduled updates and other databases can wait.

## How I'll check it

Use RAG, diffusion policy, graph neural networks, mechanistic interpretability, tabular deep learning, time series forecasting and causal inference during development. Hold out small language models, federated learning and agent memory for the final check.

Aim for 16 relevant papers out of 20. Review 50 analyses against their abstracts. At least 95% of factual claims should have direct support. Any invented reference or result blocks release.

Track retries and cost per search. Target under $0.10 and a median under 90 seconds. Reopening a saved map should make zero paid calls. Ask a new reader to find their first paper within 30 seconds.
