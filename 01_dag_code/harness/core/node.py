from __future__ import annotations
from pydantic import BaseModel, Field
from typing import List, Optional

class Node(BaseModel):
    id: str
    description: str = ""
    task_type: str = "research"  # extraction|classification|summarization|reasoning|verification|synthesis|coding
    department: str = ""         # research | data | build | qa | editorial
    dependencies: List[str] = Field(default_factory=list)
    model_policy: str = "auto"  # auto | cheap | medium | strong | lead | swarm | model-name
    model_assigned: Optional[str] = None
    estimated_difficulty: float = Field(default=0.5, ge=0.0, le=1.0)
    optional: bool = False
    skip_policy: str = "expected_value"
    verification_required: bool = False
    timeout: int = 60
    max_retries: int = 1
    provides: List[str] = Field(default_factory=list)
    requires: List[str] = Field(default_factory=list)
    intent_relevance: float = Field(default=1.0, ge=0.0, le=1.0)
    qa_critique: Optional[str] = None
    headcount: int = 1

    def model_dump_dict(self):
        return self.model_dump()
