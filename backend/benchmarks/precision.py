import csv
from collections import defaultdict
from pathlib import Path

import arxiv

from backend.curator import direct_picks
from backend.ranking import semantic_order, shortlist
from backend.retrieval import client, normalize


def precision_at(ids, labels, k):
    # empty slots count as misses so returning one easy paper cannot score 100%.
    return sum(labels[key] for key in ids[:k]) / k


def main():
    pools = defaultdict(dict)
    with Path(__file__).with_name("relevance.csv").open() as file:
        for row in csv.DictReader(file):
            pools[row["split"], row["topic"]][row["version_id"]] = int(row["relevant"])

    for (split, topic), labels in pools.items():
        items = client.results(arxiv.Search(id_list=list(labels)))
        papers = {item.get_short_id(): normalize(item) for item in items}
        if papers.keys() != labels.keys() or not all(papers.values()):
            raise SystemExit(f"incomplete pool for {topic}")
        ranked = semantic_order(topic, [papers[key] for key in labels])
        for method, candidates, k in [
            ("minilm", ranked, 20),
            ("diversified", shortlist(ranked), 20),
            ("minilm", direct_picks(topic, ranked, balanced=False), 5),
            ("balanced", direct_picks(topic, ranked, balanced=True), 5),
        ]:
            ids = [c.paper.url.split("/abs/")[1] for c in candidates]
            value = precision_at(ids, labels, k)
            print(f"{split} | {topic} | {method} | precision@{k} {value:.0%}")


if __name__ == "__main__":
    main()
