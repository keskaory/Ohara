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

By default, Ohara expands common terms locally. To have OpenAI plan searches, copy `.env.example` to `.env`, set `OPENAI_API_KEY` and restart. This sends the topic to OpenAI and can incur charges. Use `OHARA_PLANNER_MODEL` to pick a model that supports structured outputs.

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
