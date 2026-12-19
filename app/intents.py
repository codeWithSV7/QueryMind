"""Small, transparent TF-IDF nearest-example model for paraphrases of demo questions."""

from collections import Counter
from math import log, sqrt
import re

EXAMPLES = {
    "monthly revenue": [
        "monthly turnover",
        "how much did we earn each month",
        "how much money came in every month",
        "show a month by month breakdown of income",
        "track monthly earnings",
        "how did revenue change over time",
    ],
    "revenue by city": [
        "which cities bring in the most money",
        "which city earned the most",
        "break down income by location",
        "what are our earnings per city",
        "where do we earn the most money",
    ],
    "top products by revenue": [
        "which items make the most money",
        "which items generate the most income",
        "our biggest earners by product",
        "rank items by sales",
        "which products brought in the most money",
    ],
    "best selling products by quantity": [
        "which items sell the most units",
        "what are our best sellers",
        "which items sold most often",
        "rank items by number sold",
        "what is the most popular product",
    ],
    "customers who never ordered": [
        "who has never bought anything",
        "which customers have yet to purchase",
        "people who have not placed any orders",
        "buyers with zero purchases",
        "people who have never shopped with us",
    ],
    "average salary by department": [
        "which teams pay the most on average",
        "mean pay per team",
        "how much does each team earn on average",
        "compare average pay across teams",
        "compare wages by department",
    ],
    "count employees by department": [
        "headcount per team",
        "how many people work in each team",
        "team sizes",
        "which team is the largest",
        "compare the size of the teams",
    ],
}


def features(q):
    tokens = re.findall(r"[a-z]+", q.lower())
    return Counter(tokens + [a + " " + b for a, b in zip(tokens, tokens[1:])])


class IntentIndex:
    def __init__(self):
        docs = [
            (intent, features(text)) for intent, examples in EXAMPLES.items() for text in examples
        ]
        counts = Counter(term for _, doc in docs for term in doc)
        self.idf = {k: 1 + log((1 + len(docs)) / (v + 1)) for k, v in counts.items()}
        self.vectors = [(intent, self.vector(doc)) for intent, doc in docs]

    def vector(self, doc):
        weighted = {k: (1 + log(v)) * self.idf.get(k, 3) for k, v in doc.items()}
        norm = sqrt(sum(v * v for v in weighted.values())) or 1
        return {k: v / norm for k, v in weighted.items()}

    def predict(self, text):
        if re.search(
            r"\b(except|excluding|below|above|before|after|only|without|from|less|over|under|between|pending|cancelled|not|never|where|more than)\b|[<>=$₹]",
            text,
        ) and not re.search("never (bought|shopped)|not placed any orders|where do we earn", text):
            return None
        q = self.vector(features(text))
        scores = Counter()
        for intent, vector in self.vectors:
            scores[intent] = max(scores[intent], sum(q[k] * vector.get(k, 0) for k in q))
        (best, score), (_, other) = scores.most_common(2)
        return best if score >= 0.71 and score - other > 0.12 else None


index = IntentIndex()
