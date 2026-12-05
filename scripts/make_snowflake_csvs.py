# scripts/make_snowflake_csvs.py
# Builds the CSVs for the Snowflake lab (Path B) and checks them locally first.
import csv, json, sys, time, pathlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lab import embed                      # my existing Gemini embedding helper

OUT = ROOT / "snowflake_export"
OUT.mkdir(exist_ok=True)
csv.field_size_limit(10**8)

# ---------- 1. docs.csv ----------
DOC_DIR_CANDIDATES = ["data/docs", "docs/metrics", "data", "corpus", "docs"]
docs_dir = next((ROOT / d for d in DOC_DIR_CANDIDATES
                 if (ROOT / d).is_dir() and any((ROOT / d).glob("*.md"))), None)
if docs_dir is None:
    sys.exit("Docs folder not found. Open src/ingest.py, find the docs path, add it to DOC_DIR_CANDIDATES.")
md_files = sorted(p for p in docs_dir.glob("*.md") if p.name.lower() != "readme.md")
print(f"[docs] folder = {docs_dir.relative_to(ROOT)} | files = {len(md_files)}")
with open(OUT / "docs.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, quoting=csv.QUOTE_ALL)
    w.writerow(["file_name", "content"])
    for p in md_files:
        w.writerow([p.name, p.read_text(encoding="utf-8")])

# ---------- 2. doc_vectors.csv (reuse the existing index) ----------
vecs = np.load(ROOT / "index" / "vectors.npy")
chunks = json.load(open(ROOT / "index" / "chunks.json", encoding="utf-8"))
first = chunks[0]
print(f"[index] vectors = {vecs.shape} | chunk keys = {list(first.keys()) if isinstance(first, dict) else type(first)}")

def source_of(c):
    if isinstance(c, dict):
        for k in ["source", "file", "file_name", "filename", "doc", "path"]:
            if k in c:
                return pathlib.Path(str(c[k])).name
        meta = c.get("metadata", {})
        for k in ["source", "file", "file_name", "filename"]:
            if k in meta:
                return pathlib.Path(str(meta[k])).name
    sys.exit(f"Can't find a file name in chunk: {str(c)[:200]}")

doc_names = [source_of(c) for c in chunks]
print(f"[index] doc names = {doc_names}")
with open(OUT / "doc_vectors.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, quoting=csv.QUOTE_ALL)
    w.writerow(["file_name", "emb"])
    for name, v in zip(doc_names, vecs):
        w.writerow([name, json.dumps([float(x) for x in v])])

# ---------- 3. eval_vectors.csv (22 Gemini calls) ----------
def pick(cols, options, what):
    for o in options:
        if o in cols:
            return o
    sys.exit(f"No {what} column. Columns are: {cols}. Add the right name to the list.")

def embed_one(text):
    try:
        v = np.asarray(embed([text]), dtype=float)
    except Exception:
        v = np.asarray(embed(text), dtype=float)
    if v.ndim == 2:
        v = v[0]
    return v

rows = []
for path, split in [("eval/eval.csv", "easy"), ("eval/eval_hard.csv", "hard")]:
    df = pd.read_csv(ROOT / path)
    qcol = pick(list(df.columns), ["question", "query", "q"], "question")
    ecol = pick(list(df.columns), ["expected_doc", "expected", "expected_source", "gold_doc", "source", "doc"], "expected-doc")
    print(f"[eval] {path}: {len(df)} rows | question='{qcol}' | expected='{ecol}'")
    for _, r in df.iterrows():
        v = embed_one(str(r[qcol]))
        assert v.shape[0] == vecs.shape[1], f"dimension mismatch {v.shape[0]} vs {vecs.shape[1]}"
        rows.append((split, str(r[qcol]), str(r[ecol]).strip(), v))
        time.sleep(1)                     # free-tier pause

with open(OUT / "eval_vectors.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, quoting=csv.QUOTE_ALL)
    w.writerow(["split", "question", "expected_doc", "emb"])
    for split, q, exp, v in rows:
        w.writerow([split, q, exp, json.dumps([float(x) for x in v])])

# ---------- 4. Local check: must match my known results ----------
M = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
for split in ["easy", "hard"]:
    sub = [r for r in rows if r[0] == split and r[2].upper() != "NONE"]
    hits = 0
    for _, q, exp, v in sub:
        top = doc_names[int(np.argmax(M @ (v / np.linalg.norm(v))))]
        hits += (top == pathlib.Path(exp).name)
    print(f"[check] {split}: hit@1 = {hits}/{len(sub)}")
print(f"\nDone → {OUT.relative_to(ROOT)}  (expect easy 10/10, hard 8/9)")