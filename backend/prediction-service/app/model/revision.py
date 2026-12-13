import joblib, json, torch
cm = joblib.load("artifacts/cluster_model.joblib")
meta = json.load(open("artifacts/meta.json"))
print(type(cm), getattr(cm, "cluster_centers_", None) is not None)
print("meta keys:", list(meta.keys()))
print("n_labels:", len(meta.get("labels", {})))
print("scale_n:", meta.get("scale_n"))