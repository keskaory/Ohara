# Ohara

every time i want to learn a new DS topic, i end up with dozens of papers open. half the time i'm still trying to figure out which one to read first.

that's why i'm building Ohara. i want to search once, see how the papers fit together and have a good reason to start with one of them.

## say i search for diffusion policy learning

if the topic could mean two different things, ask me which one i meant. otherwise, run these four steps in the background and show me the actual paper count as each one finishes.

1. search arXiv up to five different ways. aim for 150 papers, including surveys, earlier work and recent papers. merge duplicates by arXiv ID.
2. use a local cross-encoder to narrow that down to 40. have the LLM pick up to 20 and tell me why each one made the cut. if only 12 fit, give me 12.
3. pull the problem, method, results and contribution from each abstract. keep the text that backs each claim. if the abstract leaves something out, show “Not reported”.
4. group papers by the question they're trying to answer. show me where the approaches disagree, what's still open and what to read first.

if fewer than five papers make it through, just show the summaries. with five to nine, make it clear how little of the field the map covers.

## what i want to see

when i open a topic, i want a short explanation and one paper to start with. the map, reading path, papers and research gaps should each be one tab away.

if i click a paper on the map, open the evidence next to it. i don't want to zoom back in and find my place every time i check a source. i should also be able to go through the papers in a list using the keyboard.

i want to click through to the source for every factual claim. if Ohara thinks two papers are related or spots a possible research gap, label that as an inference. a handful of abstracts can't tell me how influential a paper is or whether anyone's solved a problem since.

## build order

1. get Next.js, FastAPI and SQLite talking to each other.
2. pull papers from arXiv and save a fixed set for testing.
3. rank the same papers four ways. compare arXiv's order, the cross-encoder alone, the LLM alone and both models together.
4. pull out the findings, compare them across papers and check the sources before showing the map.
5. save jobs and progress in SQLite. stream updates with SSE. reuse analyses when papers haven't changed. if a refresh fails, keep the last good map.
6. build the search, library and reading views.
7. build the interactive map with React Flow and D3.
8. test the whole flow before release.

full PDFs, scheduled updates and other research databases can wait.

## how i'll know it's useful

give someone a topic they're new to. can they find their first paper in 30 seconds?

for development, use RAG, diffusion policy, graph neural networks, mechanistic interpretability, tabular deep learning, time series forecasting and causal inference. keep small language models, federated learning and agent memory separate for evaluation.

- aim for at least 16 relevant papers out of 20.
- check 50 analyses against the abstracts. at least 95% of factual claims should have direct support. if Ohara makes up a paper or a result, it doesn't ship.
- track retries and cost per search. aim for under $0.10 per search and a median time under 90 seconds. opening a map i've already saved should make zero paid calls.
