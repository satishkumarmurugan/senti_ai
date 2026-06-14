"""Pydantic request models for the FastAPI backend."""
try:
    from pydantic import BaseModel

    class AskRequest(BaseModel):
        question: str

    class RunRequest(BaseModel):
        entity_id: str

    class IntervalRequest(BaseModel):
        seconds: int
except ImportError:        # pydantic absent (dev_server path doesn't need it)
    AskRequest = RunRequest = IntervalRequest = None
