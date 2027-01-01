# Running Ohara locally

I use Python 3.13 and Node.js 24 with npm. From the repo root in PowerShell, run `.\setup.ps1` once, then `.\start.ps1`. Run setup again when dependencies change.

The [home page](http://127.0.0.1:3000) checks the connection to SQLite through FastAPI. To search, open the [API docs](http://127.0.0.1:8000/docs), expand `POST /api/v1/retrieval` and choose **Try it out**.

```json
{"query": "RAG"}
```

You can also try `diffusion policy learning` or `gnn`. If you get a clarification question, run the search again with a more specific topic.

## What gets saved

Each search waits for up to five arXiv queries. The response includes up to 150 papers in retrieval order. These still need ranking. If a query fails, check `failed_queries` before using the results.

Ohara saves successful searches, including the query and abstracts, in `data/ohara.sqlite3`. After 24 hours, the next search checks arXiv again. Set `force_refresh` to `true` to check sooner. A partial refresh leaves the last complete result in place.

By default, Ohara expands common terms locally. To have OpenAI plan searches and review shortlisted papers, copy `.env.example` to `.env`, set `OPENAI_API_KEY` and restart. This sends the topic to OpenAI and can incur charges. Use `OHARA_PLANNER_MODEL` and `OHARA_CURATOR_MODEL` to pick models that support structured outputs.

## Rank the results

Send the same request to `POST /api/v1/ranking`. The first run downloads [MiniLM](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) from Hugging Face. The quantized model runs locally on an AVX2 CPU.

Ohara scores each title and abstract against the topic. The shortlist keeps up to 40 papers and reserves space for surveys, earlier work, recent papers and other research areas. The endpoint returns up to 20 papers with selection reasons. The raw `score` isn't a probability. The local cutoff is 2.5. A search with papers below the cutoff returns `insufficient_relevance`. `no_results` means retrieval found nothing.

With a key, each ranking request sends the shortlisted titles, dates, IDs and abstracts to OpenAI, even when retrieval was cached. The curator scores relevance, contribution, distinctiveness, educational value and emerging research coverage. Ohara weights those scores at 35%, 25%, 15%, 15% and 10%. Papers below 60/100 for direct relevance drop out. The remaining papers compete for slots by reading role. Roles are estimates.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
```

The tests use a temporary database and don't need an API key. Run one server worker so searches share the same arXiv rate limit.

## Ranking benchmarks

Each file in `backend/benchmarks/*.txt` contains 150 versioned arXiv IDs in retrieval order. Keep these lists fixed when comparing rankers. The searches were `rag`, `diffusion policy learning` and `gnn`, all with local query expansion.

`reference.csv` lists five papers per topic to check for coverage. Compare IDs without the version suffix. The first two searches found all five. The GNN search found three and missed papers on graph convolution and graph attention. A ranker can't recover those two from this candidate pool.

I picked these examples after looking at the results. Use them for debugging, not as an independent quality score.

After starting Ohara once, run `.\.venv\Scripts\python.exe -m backend.benchmarks.compare`. It checks the cached IDs and downloads the pinned versions from arXiv if needed. Stop other searches while it runs. The default comparison makes no paid calls.

Across all three top-20 lists, the original retrieval order included 0 of the 15 reference papers. MiniLM alone found 4. Reserving spots for different kinds of work brought that to 6, including the original RAG paper. Local ranking took about 6–7 seconds per pool on my machine.

Add `--llm` to compare the curator on the first 40 retrieved papers against the same curator on the local shortlist. This runs six paid reviews before any retries.

## Relevance checks

Run `.\.venv\Scripts\python.exe -m backend.benchmarks.precision`. It fetches exact paper versions from arXiv. Precision@20 counts relevant papers in the first 20 slots and divides by 20. An empty slot counts as a miss.

The [labels](../backend/benchmarks/relevance.csv) came from a separate pass over titles and selected abstracts before scoring. Each pool pairs 25 topic matches with eight papers from a nearby search. A paper counts if it studies the topic or uses it as a primary method. These are assistant judgments on small, constructed pools. They don't measure end-to-end search quality or replace independent human review.

On time series forecasting, the highest negative score was 1.93 and the lowest positive was 3.42. The cutoff of 2.5 falls between them. I kept the three other topics separate for evaluation.

| Held-out topic | MiniLM | With diversity |
| --- | ---: | ---: |
| Small language models | 95% | 85% |
| Federated learning | 100% | 100% |
| AI agent memory | 100% | 100% |

Reserving slots can cost relevance. The small language model results lost two relevant papers. Keep these labels fixed and use fresh topics before tuning again.
