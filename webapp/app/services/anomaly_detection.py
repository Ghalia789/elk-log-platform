"""Isolation Forest detection for sufficiently populated time buckets."""

from statistics import median

from sklearn.ensemble import IsolationForest


MIN_BUCKETS = 50
MIN_LOG_COUNT = 10


def detect_anomalies(buckets: list[dict]) -> dict[str, object]:
	observations = []
	for bucket in buckets:
		count = int(bucket["doc_count"])
		if count < MIN_LOG_COUNT:
			continue
		error_rate = bucket["errors"]["doc_count"] / count
		observations.append({
			"timestamp": bucket["key_as_string"],
			"count": count,
			"error_rate": error_rate,
		})

	if len(observations) < MIN_BUCKETS:
		raise ValueError(
			f"At least {MIN_BUCKETS} 5-minute buckets with {MIN_LOG_COUNT} or more logs are required; "
			f"found {len(observations)}."
		)

	median_count = median(item["count"] for item in observations)
	median_error_rate = median(item["error_rate"] for item in observations)
	features = [[item["count"], item["error_rate"]] for item in observations]
	model = IsolationForest(contamination=0.01, random_state=42)
	predictions = model.fit_predict(features)
	scores = model.decision_function(features)
	flagged = sorted(
		[
			{**item, "score": float(-scores[index])}
			for index, item in enumerate(observations)
			if predictions[index] == -1
			and (
				item["count"] > median_count
				or item["error_rate"] > median_error_rate
			)
		],
		key=lambda item: item["score"],
		reverse=True,
	)
	anomalies = []
	for rank, item in enumerate(flagged):
		severity_rank = min(2, rank * 3 // len(flagged))
		reasons = []
		if item["count"] > median_count:
			reasons.append(
				f"Traffic spike: {item['count']} logs (typical {median_count:g})"
			)
		if item["error_rate"] > median_error_rate:
			reasons.append(
				f"Error rate {item['error_rate']:.0%} "
				f"(typical {median_error_rate:.0%})"
			)
		anomalies.append({
			**item,
			"severity": ("High", "Medium", "Low")[severity_rank],
			"reason": "; ".join(reasons),
		})
	return {"bucket_count": len(observations), "anomalies": anomalies}
