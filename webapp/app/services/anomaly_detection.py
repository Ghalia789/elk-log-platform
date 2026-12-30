"""Isolation Forest detection for non-empty Elasticsearch time buckets."""

from sklearn.ensemble import IsolationForest


MIN_BUCKETS = 50


def detect_anomalies(buckets: list[dict]) -> dict[str, object]:
	observations = []
	for bucket in buckets:
		count = int(bucket["doc_count"])
		if count == 0:
			continue
		error_rate = bucket["errors"]["doc_count"] / count
		observations.append({
			"timestamp": bucket["key_as_string"],
			"count": count,
			"error_rate": error_rate,
		})

	if len(observations) < MIN_BUCKETS:
		raise ValueError(
			f"At least {MIN_BUCKETS} non-empty 5-minute buckets are required; "
			f"found {len(observations)}."
		)

	features = [[item["count"], item["error_rate"]] for item in observations]
	model = IsolationForest(contamination=0.02, random_state=42)
	predictions = model.fit_predict(features)
	scores = model.decision_function(features)
	flagged = [
		{
			**item,
			"score": float(-scores[index]),
		}
		for index, item in enumerate(observations)
		if predictions[index] == -1
	]
	return {"bucket_count": len(observations), "anomalies": flagged}
