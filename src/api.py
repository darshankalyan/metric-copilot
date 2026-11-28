"""HTTP API for the metric copilot: a small web page at /, and POST /ask for answers."""
import pathlib
import time

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from rag import answer_question

STATIC = pathlib.Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="CX Metric Copilot")


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Source(BaseModel):
    file: str
    score: float


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    latency_ms: int


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    start = time.time()
    try:
        answer, hits, _ = answer_question(req.question)
    except Exception:
        raise HTTPException(status_code=502, detail="Model call failed, try again")
    return AskResponse(
        answer=answer,
        sources=[Source(file=h["source"], score=round(h["score"], 3)) for h in hits],
        latency_ms=int((time.time() - start) * 1000),
    )