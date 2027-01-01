# running Ohara locally

i'm using Python 3.13 and Node.js 24 with npm. open PowerShell in the repo root. run `.\setup.ps1` once, then `.\start.ps1` to start both servers. after that, you only need setup again when the dependencies change.

the [home page](http://127.0.0.1:3000) just checks that Next.js can reach SQLite through FastAPI. for now, i run searches from the [API docs](http://127.0.0.1:8000/docs).

open `POST /api/v1/retrieval`, click **Try it out** and paste this in.

```json
{"query": "RAG"}
```

`diffusion policy learning` and `gnn` work too. if Ohara asks what you meant, run it again with a more specific topic.

## where the papers come from

one search can make up to five arXiv queries. you get up to 150 papers back in the order Ohara pulled them. check `failed_queries` if the list looks short.

Ohara saves the query and abstracts in `data/ohara.sqlite3` after a successful search. search again within 24 hours and you'll get the saved results. after that, the next search checks arXiv again.

set `force_refresh` to `true` if you want to check sooner. if part of the refresh fails, you still have the last complete result.

## how i narrow it down to 20

send the same request to `POST /api/v1/ranking`. you can do this without a key. Ohara expands common terms locally and downloads [MiniLM](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) from Hugging Face on the first run. the quantized model runs on a CPU with AVX2.

MiniLM scores each title and abstract against your topic. Ohara keeps up to 40 papers, saving room for surveys, earlier work, recent papers and work from other research areas. you get up to 20 back, each with a reason it made the list.

- `score` is a raw model score. it isn't a probability. the local cutoff is 2.5.
- `no_results` means retrieval came back empty.
- `insufficient_relevance` means Ohara found papers but none made the cut.

## using OpenAI

copy `.env.example` to `.env`, set `OPENAI_API_KEY` and restart. this turns on paid calls for query planning and paper review. OpenAI gets your topic when planning a search. for a new review, it also gets the shortlisted titles, dates, IDs and abstracts.

both stages default to `gpt-6-luna`. if you change `OHARA_PLANNER_MODEL` or `OHARA_CURATOR_MODEL`, add verified prices in `backend/budget.py` first. Ohara blocks calls it can't price.

i gave relevance the most weight because a good paper can still be a bad fit for the question.

| what the curator scores | weight |
| --- | ---: |
| how closely the paper matches the topic | 35% |
| how much it helps explain the field | 25% |
| what it adds compared with the other papers | 15% |
| how useful it is for learning | 15% |
| how well it covers emerging research | 10% |

anything below 60/100 for direct relevance drops out. Ohara picks from the rest based on the role each paper might play in a reading list. those roles are estimates.

## getting a research map

once the key is set, send the same query to `POST /api/v1/research`. this runs retrieval and ranking first. Ohara then reads up to 20 abstracts, five at a time. the request stays open until it finishes.

i'd start with the first paper in `reading_path.steps`. look up its `paper_id` in `records` under `selection.paper.arxiv_id`. each record has the original abstract, the selection reason and the analysis.

if you want to check a finding, follow its evidence keys. for example, `2005.11401:2` means the second claim for paper `2005.11401`. the record lists `evidence_ids` in the same order as `analysis.claims`. each claim includes the exact quote. a missing claim type means the analysis didn't establish it. Ohara checks the quote and numbers, but you still need to read the passage to see if the interpretation holds.

with fewer than five usable papers you get summaries only. with five to nine, the map carries a limited coverage warning. if a stage fails, check `issues` and `failed_queries`. rerunning the search reuses validated analyses, including work from a partial run.

`OHARA_ANALYST_MODEL` defaults to `gpt-6-luna`. `OHARA_SYNTHESIS_MODEL` and `OHARA_GUIDE_MODEL` default to `gpt-6.1-terra`. OpenAI receives titles and abstracts for extraction, then the extracted findings and learning notes for the map and reading path.

## what a search costs

i set the default budget to $0.10 per API request. planning, ranking, analysis, synthesis and the reading path all share it. change `MAX_SEARCH_COST_USD` in `.env` to adjust it. zero blocks new paid calls. a new request gets a fresh budget. the research response includes the search ID and an estimated cost in dollars.

before each call, Ohara estimates input tokens from the size of the request and sets aside enough for the maximum output. it uses [standard short-context prices](https://developers.openai.com/api/docs/pricing/) without cached-input discounts. HTTP 402 usually means the next call won't fit or Ohara doesn't know the price.

if you're checking a charge, look up the search ID in the local `api_usage` table. each attempt gets a row. divide `cost_nano_usd` by one billion to get dollars.

- `reported` uses the token counts OpenAI sent back.
- `unconfirmed` means Ohara didn't get those counts. it keeps the full estimate against the budget before retrying.

the provider invoice has the final charge.

changing the planning mode, model or planner version triggers a fresh search. even after a refresh, identical batches can reuse local scores. Ohara also reuses validated reviews when the topic, paper versions, content, order, model and prompt version match. bump the planner or curator version when you edit its prompt.

## checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --test frontend/health.test.mjs
npm.cmd --prefix frontend run build
```

the tests use a temporary database and don't need an API key. run one server worker so all searches share the same arXiv rate limit.

## did ranking help?

the original RAG paper didn't make the first 20 results in retrieval order. it made the list once i saved a few spots for earlier work.

to compare the rankers, start Ohara once, stop any other searches and run `.\.venv\Scripts\python.exe -m backend.benchmarks.compare`. it checks the cached IDs and downloads the exact versions from arXiv if needed. the default run makes no paid calls.

each file in `backend/benchmarks/*.txt` has 150 versioned arXiv IDs in retrieval order. i used local query expansion for `rag`, `diffusion policy learning` and `gnn`. keep the lists fixed so every ranker gets the same papers.

i picked five papers per topic for `reference.csv` after seeing the results. it's a quick way to debug what got lost. compare IDs without the version suffix.

- retrieval found all five for RAG and all five for diffusion policy learning.
- GNN only found three. the papers on graph convolution and graph attention never made it into the pool, so reranking couldn't bring them back.
- across all three top-20 lists, retrieval order gave me 0 of the 15 reference papers. MiniLM alone got 4. saving spots for different kinds of work brought it to 6. local ranking took about 6–7 seconds per pool on my machine.

add `--llm` to compare what the same curator picks from the first 40 retrieved papers and from the local shortlist. that can run up to six separately budgeted reviews. retries come out of those budgets. Ohara reuses compatible cached reviews.

## how many of the first 20 are actually relevant?

run `.\.venv\Scripts\python.exe -m backend.benchmarks.precision` to fetch the exact paper versions from arXiv. precision@20 is the number of relevant papers in the first 20 slots divided by 20. empty slots count as misses.

each pool mixes 25 topic matches with eight papers from a nearby search. a paper counts if it studies the topic or uses it as a primary method. an AI assistant assigned the [labels](../backend/benchmarks/relevance.csv) from titles and selected abstracts before scoring. these small, handpicked pools still need independent human review. they only test ranking.

i used time series forecasting to set the cutoff. the highest score for an unrelated paper was 1.93. the lowest for a relevant one was 3.42. i went with 2.5 and kept the other three topics separate.

| Held-out topic | MiniLM | With diversity |
| --- | ---: | ---: |
| Small language models | 95% | 85% |
| Federated learning | 100% | 100% |
| AI agent memory | 100% | 100% |

the tradeoff shows up in small language models. saving slots for different kinds of work cost two relevant papers out of 20. keep these labels fixed and use fresh topics for the next round of tuning.
