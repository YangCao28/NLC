from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field
from datetime import datetime

class UserRequest(BaseModel):
    user_id: str = Field(..., description="Unique identifier for the user")
    query: str = Field(..., description="The natural language input from the user")
    intent: Optional[str] = Field(None, description="Pre-classified intent")
    attachments: List[str] = Field(default_factory=list, description="List of file paths or content identifiers attached")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="ISO 8601 timestamp")

class UnitedRequestData(BaseModel):
    userRequest: UserRequest
    globalContext: str = Field(..., description="XML string containing global context")
    panelContext: str = Field(..., description="XML string containing panel context")
    request_id_nlc: str = Field(..., description="Unique ID for the NLC request")
    task_type: str = Field(..., description="Type of task (e.g., coding, writing)")

class UnitedRequest(BaseModel):
    unitedRequest: UnitedRequestData
