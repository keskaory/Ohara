# running Ohara locally

i'm using Python 3.13 and Node.js 24 with npm. open PowerShell in the repo root. run `.\setup.ps1` once, then `.\start.ps1` to start both servers. after that, you only need setup again when the dependencies change.

i run [Ollama](https://ollama.com/) on this laptop. start it on the default port (11434) and pull gemma once.

```powershell
ollama pull gemma3:4b
```

i use gemma for every stage so the laptop doesn't have to swap models. to try qwen for the map, run `ollama pull qwen3:8b`, set `OHARA_OLLAMA_SYNTHESIS_MODEL=qwen3:8b` in `.env` and restart. the other switches are in `.env.example`. Ohara sends one request at a time to keep memory use down. arXiv still gets the search terms. if Ollama stops, Ohara won't switch to OpenAI.

open [Ohara](http://127.0.0.1:3000), type a topic and hit **Explore**. the four steps show how many papers made it through. i can leave the page midway and pick up the same search from [Library](http://127.0.0.1:3000/library).

i usually start with the first paper on the reading path. click a citation in the overview to see the exact passage in the abstract. **Esc** closes the paper and takes you back to where you were. **Papers** lets you filter by research direction, title, author or arXiv id.

## finding a starting point

try `show me where to start with RAG` on the home page. Ohara looks for a matching saved topic first. if it can't find one, it starts a search. when the reading path is ready, the map opens on the first paper and explains why it's worth reading.

press `/` on the map to search for a paper, author or cluster. i also use `next paper`, `previous paper`, `show me the evidence` and `reset map`. these are typed shortcuts. they don't need a separate model call.

drag a cluster to move its papers together. the solid lines show which papers belong to each group. a dashed line is a connection Ohara inferred from the abstracts. click a paper to see the explanation and the supporting passages when available. closing the paper keeps the map where you left it.

**Browse map as a list** shows the same groups and links without the graph. switch between night and light mode in the top bar. the diagram on the RAG overview is a fixed illustration of the process.

## testing retrieval from the [API docs](http://127.0.0.1:8000/docs)

open `POST /api/v1/retrieval`, click **Try it out** and paste this in.

```json
{"query": "RAG"}
```

`diffusion policy learning` and `gnn` work too. if Ohara asks what you meant, run it again with a more specific topic.

## running a search in the background

i use `POST /api/v1/jobs` when i want to see progress. the old `/research` route still waits for the whole search. with both servers running, try this in PowerShell.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$job = Invoke-RestMethod "$api/jobs" -Method Post -ContentType 'application/json' -Body '{"query":"rag"}'
curl.exe -N "$api/jobs/$($job.id)/events"
Invoke-RestMethod "$api/jobs/$($job.id)/result"
```

the first request returns a job id right away. the stream shows how many papers made it through retrieval, ranking, extraction and synthesis. ranking can include spares. extraction counts usable analyses. a job can finish with a clarification, a partial result or just summaries. check the result's `status` before opening a map.

if i close the stream, the search keeps going. `GET /api/v1/jobs` lists the last 50 jobs. `GET /api/v1/jobs/{id}` includes the event history and any error. an EventSource reconnects with `Last-Event-ID` to pick up where it left off. close it when the job says `finished` or `failed`.

i run one API process and one job at a time. submitting the same query twice while it's active returns the same id. if the API crashes, the next startup marks unfinished jobs as failed. i can retry them myself without risking an automatic paid rerun.

## reopening and refreshing maps

`GET /api/v1/landscapes` lists saved maps. open one with `GET /api/v1/landscapes/{id}`. that reads SQLite without calling arXiv or a model.

to refresh, post the same query to `/api/v1/jobs` with `"force_refresh": true`. wait for an ordinary search on that query to finish first or you'll get a 409. Ohara checks arXiv again and reuses matching analyses. changing a paper version, abstract, provider, model, prompt or output schema can trigger another extraction.

a complete or limited result with a map and reading path updates the saved entry in place. if a refresh fails or returns a partial result, the last good map stays put. older results are still available by job id.

i tried this over HTTP with the same 150 RAG abstracts, `balanced` ranking and a fresh test library. i disconnected and rejoined both streams. the first job took 62.54s and the repeat took 0.56s including the stream's polling delay. both used Ollama. those times skip live arXiv retrieval.

## where the papers come from

one search can make up to five arXiv queries. you get up to 150 papers back in the order Ohara pulled them. check `failed_queries` if the list looks short.

Ohara saves the query and abstracts in `data/ohara.sqlite3` after a successful search. search again within 24 hours and you'll get the saved results. after that, the next search checks arXiv again.

set `force_refresh` to `true` if you want to check sooner. if part of the refresh fails, you still have the last complete result.

## how i narrow it down to 20

send the same request to `POST /api/v1/ranking`. you can do this without a key. Ohara expands common terms locally and downloads [MiniLM](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) from Hugging Face on the first run. the quantized model runs on a CPU with AVX2.

MiniLM scores each title and abstract against your topic. Ohara keeps up to 40 papers, saving room for surveys, earlier work, recent papers and work from other research areas. you get up to 20 back, each with a reason it made the list.

- `score` is a raw model score. it isn't a probability. the MiniLM cutoff is 2.5.
- `no_results` means retrieval came back empty.
- `insufficient_relevance` means Ohara found papers but none made the cut.

## switching to OpenAI

copy `.env.example` to `.env`, set `OHARA_PROVIDER=openai` and `OPENAI_API_KEY`, then restart. a key alone won't turn on billing. OpenAI gets your topic when planning a search. for a new review, it also gets the shortlisted titles, dates, IDs and abstracts.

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

on local runs, i also check for repeated abstracts across batches. if two papers share at least 80% of their combined set of four-word phrases, Ohara keeps the higher-scoring one. i skip this check for abstracts with fewer than ten distinct phrases. two papers that describe the same idea in different words can still get through.

## getting a research map

send the same query to `POST /api/v1/research`. this runs retrieval and ranking first. by default, i have gemma review candidates in batches of five and aim for five usable analyses. if a paper fails, Ohara can try up to two more from the shortlist. `selected` counts attempts. `records` holds the usable ones. with OpenAI, Ohara analyzes up to 20 abstracts, five at a time. the request stays open until it finishes.

i use one method claim per paper to group the local map. if there's no method, i use the first claim that passed the checks. a separate call compares the quoted results and limitations. a disagreement needs results from two papers. a reported gap needs an explicit limitation. if the comparison fails, you still get the map and a `comparison` entry in `issues`.

i'd start with the first paper in `reading_path.steps`. look up its `paper_id` in `records` under `selection.paper.arxiv_id`. each record has the original abstract, the selection reason and the analysis.

if you want to check a finding, follow its evidence keys. for example, `2005.11401:2` means the second claim for paper `2005.11401`. the record lists `evidence_ids` in the same order as `analysis.claims`. each claim includes the exact quote. on local runs, Ohara drops claims with missing sentence references or unsupported numbers. if none survive, it retries. the checks also catch some mixed-up metrics and reversed comparisons. i still read the quote. a model can get every number right and miss the point.

with fewer than five usable papers you get summaries only. with five to nine, the map carries a limited coverage warning. if a stage fails, check `issues` and `failed_queries`. rerunning the search reuses validated analyses, including work from a partial run.

for OpenAI, `OHARA_ANALYST_MODEL` defaults to `gpt-6-luna`. `OHARA_SYNTHESIS_MODEL` and `OHARA_GUIDE_MODEL` default to `gpt-6.1-terra`. OpenAI receives titles and abstracts for extraction, then the extracted findings and learning notes for the map and reading path.

## why i'm using gemma

i tried both models on the original RAG abstract. each returned five claims. gemma split the QA and text generation results into separate claims. qwen combined them under a quote that only covered QA. it also added a limitation the authors didn't mention.

| model | first extraction | map with the shorter prompt |
| --- | ---: | ---: |
| gemma3:4b | 127.4s | 11.4s |
| qwen3:8b | 110.9s | 197.3s |

these timings are from the first version of the shorter prompt, before i added a reminder to keep ids out of prose. this is one run on a laptop with a 6 GB RTX 4050. the extraction times include loading each model. i timed the map separately with the first sentence from each of five RAG abstracts so both models got the same input. the original prompt timed out at five minutes on qwen and failed validation on gemma.

gemma was already loaded for the shorter prompt. qwen had to load and took three tries to pass validation. both maps had two clusters. gemma mentioned transparency without citing the sentence about it. qwen described multimodal retrieval based on a sentence about rare facts. the checks catch broken references and unsupported numbers, but a valid reference can still point to the wrong sentence.

to repeat it, install both models and run `.\.venv\Scripts\python.exe -m backend.benchmarks.local`. it skips the model cache and always uses Ollama. it can fetch the reference papers from arXiv if they're missing locally. model load times vary, so i'd check the actual claims and citations before drawing conclusions from the times.

## timing a local search

run `.\.venv\Scripts\python.exe -m backend.benchmarks.pipeline` after setup and the first server start. this uses the same 150 papers per topic each time, fetching missing versions from arXiv. it runs MiniLM, ranking, extraction, the map, the reading path and the results comparison. it skips the model cache and forces Ollama even if you normally use OpenAI.

add `--live` to refresh those three searches from arXiv instead. that updates the retrieval cache on successful searches. for both runs, `total_s` includes loading the papers and models. `model_load_s` is the load time Ollama reports. `validation_failures` counts rejected outputs, including retries that also failed. `errors` groups them by stage and reason. individual claims dropped from otherwise usable notes don't count.

## local ranking speed

i wanted to know how much of a search i was spending on picking five papers. i timed the same three sets of 150 abstracts with gemma3:4b already loaded. one run per topic per setting, no cached scores or model answers. this skips live arXiv latency.

- `full` asks gemma to review up to 40 candidates in groups of five.
- `light` keeps up to 12, including surveys and early work. gemma picks up to seven in one call and gives a short reason for each.
- `minilm` takes up to seven by score, skipping near copies. gemma still reads the abstracts and builds the map.

all three aim for five papers and keep two spares. to repeat the comparison, run this in PowerShell.

```powershell
foreach ($mode in "full", "light", "minilm") {
    .\.venv\Scripts\python.exe -m backend.benchmarks.pipeline --ranking $mode --output "data/runs/$mode"
}
```

each folder gets the research responses and a metrics file per topic. use a new folder if you want to keep an earlier run.

| ranking | RAG | GNN | diffusion policy | median | median ranking time |
| --- | ---: | ---: | ---: | ---: | ---: |
| full | 194.85s | 173.63s | 185.78s | 185.78s | 110.29s |
| light | 122.55s | 89.71s | 80.88s | 89.71s | 15.34s |
| minilm | 75.51s | 84.02s | 72.18s | 75.51s | 6.62s |

i kept `full` as the default. to try a faster run, set `OHARA_LOCAL_RANKING=light` or `OHARA_LOCAL_RANKING=minilm` in `.env` and restart. this only affects local `/api/v1/research` searches. `/api/v1/ranking` still returns up to 20 papers. OpenAI keeps the full review.

all nine searches returned five papers and a five-step path. the light RAG run missed a paper when grouping the map and failed validation three times. the other eight returned maps. i changed the second retry to start with the missing paper if gemma skips it twice. rerunning just the map on the five saved RAG notes passed in 28.53s. the table keeps the original search time.

none of the three rankers put a paper from `reference.csv` in the final five on any topic. the lists are small and incomplete, but missing the original RAG paper is a real gap.

all 208 quotes matched their abstracts. for a quick check, the assistant read one claim per paper against its exact quote. first result if available, otherwise first method, otherwise first claim. a quote had to support the main assertion and the comparison without needing another sentence. full passed 13 of 15, light 11 of 15 and MiniLM 11 of 15. one GNN claim said robustness improved when its quote only described the experiment. even the full maps sometimes mentioned papers their overview didn't cite.

i also tried forcing each paper into one of two groups. all nine saved sets produced a map, but some descriptions referred to papers in the other group. i dropped that change.

these checks overlap because some papers showed up more than once. it's a small sample. it doesn't establish a quality difference across topics or prove the faster options are equivalent.

## picking a better first five

MiniLM ranked the original RAG paper 92nd. i still want to read it before i get into prompt optimization.

set `OHARA_LOCAL_RANKING=balanced` in `.env` and restart to try it. i kept `full` as the default.

`balanced` looks for an early overview, an early study, a paper with the topic before a colon in its title and an evaluation paper. those picks need every topic word in the title and at least 60% of the best MiniLM score. that's a cutoff i tried on these searches, not a confidence estimate. i fill the remaining spots by score, favoring studies over a second survey. no extra model call.

```powershell
.\.venv\Scripts\python.exe -m backend.benchmarks.pipeline --ranking balanced --output data/runs/balanced
.\.venv\Scripts\python.exe -m backend.benchmarks.precision
```

same 450 abstracts and setup as above. i also asked gemma to include surveys when grouping the papers. without the two-group instruction, it gave me five groups for five papers on every topic.

| topic | ranking | total | reference papers picked | groups |
| --- | ---: | ---: | ---: | ---: |
| RAG | 6.76s | 67.03s | 2/5 | 2 |
| GNN | 6.05s | 71.12s | 1/5 | 1 |
| diffusion policy | 6.55s | 64.66s | 2/5 | 1 |

only 13 of the 15 reference papers were in the pools. balanced picked five, up from zero with the other settings. on four smaller labeled pools, MiniLM and balanced both picked 20 relevant papers out of 20. i used those results to fix a search for small language models that picked a paper about large ones. these are regression checks now. i'll need fresh topics for a fair test.

once MiniLM scored the papers, the extra selection work took about 1–2 ms per search. the bigger swings come from generating the map and retrying rejected answers.

all three returned five papers and a five-step path. diffusion policy needed one retry on the comparison. the median was 67.03s against 75.51s for the earlier MiniLM run. that's one run per topic with a different map prompt, so i wouldn't count on saving eight seconds every time.

i'm keeping this opt-in. GNN and diffusion policy each ended up in one big group. all 67 quotes matched the abstracts, but only 9 of 15 claims passed the same spot check as above. one GNN result claimed better robustness when the quote only said the authors ran an evaluation. another claim dropped "the majority of" from a result on D4RL tasks.

## checking the claims and groups

one GNN paper said the authors wanted a more robust classifier. Ohara said they'd built one. the quote was real. the conclusion went further than the quote.

on local runs gemma now picks a sentence before writing the claim. Ohara drops some unsupported comparisons and checks the wording around numbers. if "over 30%" turns into "30%", it keeps the original sentence. same idea if five evaluation dimensions turn into five algorithms. the benchmark counts exact copies in `verbatim_summaries`.

i ran the same `balanced` command again. same 15 papers, no cached model answers or live arXiv requests.

| topic | before | after | group sizes |
| --- | ---: | ---: | --- |
| RAG | 67.03s | 61.08s | 2 + 3 |
| GNN | 71.12s | 55.46s | 2 + 3 |
| diffusion policy | 64.66s | 59.18s | 3 + 2 |

the median went from 67.03s to 59.18s. all three runs returned five reading steps with no retries. that's one timed pass per topic on this version.

all 80 quotes matched the abstracts. on the same one-claim-per-paper check, 14 of 15 had support, up from 9. two of the 14 were verbatim sentences. i counted the GNN survey as a miss because summarizing evaluation resources doesn't mean the authors supply them. this checks support, not whether gemma picked the right label. it still called an experiment setup a result.

i split the five papers into two reading groups and check that each paper appears exactly once. `group_sizes` shows the split. the labels still need work. one GNN group named after Boolean satisfiability also included a paper about communication between nodes. i wouldn't take those groups as a taxonomy of the field.

i used these same searches to tune the checks. i still want to review 50 analyses on fresh papers before calling this ready for release.

## what a search costs

local searches cost $0 in API fees. for OpenAI, i set the default budget to $0.10 per API request. planning, ranking, analysis, synthesis and the reading path all share it. change `MAX_SEARCH_COST_USD` in `.env` to adjust it. zero blocks new paid calls. a new request gets a fresh budget. the research response includes the search ID and an estimated cost in dollars.

before each call, Ohara estimates input tokens from the size of the request and sets aside enough for the maximum output. it uses [standard short-context prices](https://developers.openai.com/api/docs/pricing/) without cached-input discounts. HTTP 402 usually means the next call won't fit or Ohara doesn't know the price.

if you're checking a charge, look up the search ID in the local `api_usage` table. each attempt gets a row. divide `cost_nano_usd` by one billion to get dollars.

- `reported` uses the token counts OpenAI sent back.
- `unconfirmed` means Ohara didn't get those counts. it keeps the full estimate against the budget before retrying.

the provider invoice has the final charge.

changing the planning mode, model or planner version triggers a fresh search. even after a refresh, identical batches can reuse local scores. Ohara also reuses validated reviews when the topic, paper versions, content, order, model and prompt version match. bump the planner version when you change its prompt. the review cache already includes the full prompt and output schema.

## checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --test frontend/*.test.mjs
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

add `--llm` to compare what the same curator picks from the first 40 retrieved papers and from the local shortlist. this uses your selected provider. with OpenAI it can run up to six separately budgeted reviews. retries come out of those budgets. Ohara reuses compatible cached reviews.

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
