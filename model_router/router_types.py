from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Set

@dataclass
class ModelConfig:
    model_id: str
    provider: str
    # cost_per_token removed, now in ClientConfig
    capabilities: List[str] = field(default_factory=list)

@dataclass
class ClientConfig:
    client_id: str
    api_key: str
    endpoint: str
    supported_models: Dict[str, float] # model_id -> cost_per_token

@dataclass
class RouterContext:
    # Request Info
    user_id: str
    request_id: str
    task_type: str
    query: str
    
    # Pipeline State
    available_models: List[ModelConfig] = field(default_factory=list)
    filtered_models: List[ModelConfig] = field(default_factory=list)
    
    # Selection Results
    selected_model: Optional[ModelConfig] = None # Primary selection
    selected_models: List[ModelConfig] = field(default_factory=list) # All selections (including A/B test)
    is_ab_test: bool = False
    
    # Client Resolution
    client_selected: Optional[ClientConfig] = None # Primary client
    client_choices: Dict[str, List[ClientConfig]] = field(default_factory=dict) # Map model_id -> List[ClientConfig] (Primary + Backups)
    
    # External Data (Injected or fetched)
    user_budget: float = 0.0 # Remaining budget
    total_user_budget: float = 0.0 # Total allocated budget (for percentage calc)
    client_registry: Dict[str, ClientConfig] = field(default_factory=dict)
    
    # Metadata
    trace: List[str] = field(default_factory=list)

    def add_trace(self, message: str):
        self.trace.append(message)
