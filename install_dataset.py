from datasets import load_dataset

print("Loading FLEURS Romanian test split...")
ds = load_dataset(
    "google/fleurs",
    "ro_ro",
    split="test",
    trust_remote_code=True,
)
print(ds)
print(ds[0].keys())
print(ds[0])
