from pydantic import BaseModel, Field
from typing import Any, Optional

class Finding(BaseModel):
    node_id: str
    finding: str
    evidence: str = ""
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    tokens_in: int = 0
    tokens_out: int = 0

class NodeContract(BaseModel):
    input_schema: str = "text"
    output_schema: str = "finding"
    requires_verification: bool = False
