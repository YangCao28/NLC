import json
import os
from typing import List, Optional
from .router_types import RouterContext, ModelConfig, ClientConfig
from .mab import bandit_manager

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
BUDGET_CONFIG_FILE = os.path.join(DATA_DIR, "budget_config.json")

_BUDGET_CONFIG = None

def get_budget_config():
    global _BUDGET_CONFIG
    if _BUDGET_CONFIG is None:
        try:
            if os.path.exists(BUDGET_CONFIG_FILE):
                with open(BUDGET_CONFIG_FILE, 'r') as f:
                    _BUDGET_CONFIG = json.load(f)
            else:
                _BUDGET_CONFIG = {"tiers": []}
        except Exception as e:
            print(f"Error loading budget config: {e}")
            _BUDGET_CONFIG = {"tiers": []}
    return _BUDGET_CONFIG

def budget_filter(context: RouterContext) -> RouterContext:
    """
    Filters models based on user budget tiers (Pyramid structure).
    """
    context.add_trace("Starting budget_filter")
    
    remaining = context.user_budget
    total = context.total_user_budget
    
    allowed_models = []
    
    # 1. Tier-based Logic (if total budget is known)
    if total > 0:
        percentage = remaining / total
        context.add_trace(f"Budget Status: {remaining}/{total} ({percentage:.2%})")
        
        config = get_budget_config()
        selected_tier = None
        
        # Sort tiers by min_percentage descending to find the highest match
        tiers = sorted(config.get("tiers", []), key=lambda x: x["min_percentage"], reverse=True)
        
        for tier in tiers:
            if percentage >= tier["min_percentage"]:
                selected_tier = tier
                break
        
        if selected_tier:
            context.add_trace(f"Selected Budget Tier: {selected_tier['name']}")
            allowed_ids = set(selected_tier["allowed_models"])
            allowed_models = [m for m in context.available_models if m.model_id in allowed_ids]
        else:
            context.add_trace("No matching budget tier found.")
            
    # 2. Fallback / Legacy Logic (if no total budget or tier logic failed)
    if not allowed_models:
        if total <= 0:
            context.add_trace("Total budget unknown, falling back to simple cost limit.")
        
        # Original logic: filter by cost <= remaining
        if not remaining or remaining <= 0:
            context.add_trace("Budget is 0 or not set. Defaulting to free models.")
            # Check if ANY client offers this model for free
            allowed_models = []
            for m in context.available_models:
                # Find min cost across all clients supporting this model
                min_cost = float('inf')
                for client in context.client_registry.values():
                    if m.model_id in client.supported_models:
                        cost = client.supported_models[m.model_id]
                        if cost < min_cost:
                            min_cost = cost
                if min_cost == 0:
                    allowed_models.append(m)
        else:
            # Check if ANY client offers this model within budget
            allowed_models = []
            for m in context.available_models:
                min_cost = float('inf')
                for client in context.client_registry.values():
                    if m.model_id in client.supported_models:
                        cost = client.supported_models[m.model_id]
                        if cost < min_cost:
                            min_cost = cost
                if min_cost <= remaining:
                    allowed_models.append(m)
            
    # 3. Final Safety Net (Dummy Model)
    if not allowed_models:
        context.add_trace("Warning: No models fit budget. Falling back to dummy default model.")
        # Fallback: return dummy default model
        dummy_model = ModelConfig(
            model_id="dummy-default",
            provider="nlc-core",
            # cost_per_token=0.0, # Removed from ModelConfig
            capabilities=["fallback"]
        )
        allowed_models = [dummy_model]
    
    context.filtered_models = allowed_models
    context.add_trace(f"Budget filter kept {len(allowed_models)} models")
    return context

def task_filter(context: RouterContext) -> RouterContext:
    """
    Selects the best model(s) from the filtered set using MAB (Epsilon-Greedy).
    Supports Cold Start / A/B Testing by selecting multiple models.
    """
    context.add_trace("Starting task_filter")
    
    candidates = context.filtered_models
    if not candidates:
        context.add_trace("No candidates for task_filter")
        return context
        
    candidate_ids = [m.model_id for m in candidates]
    
    # Use MAB to select arms (k=1 by default, but MAB might override to 2 for cold start)
    selected_ids = bandit_manager.select_arms(context.task_type, candidate_ids, k=1)
    
    # Map IDs back to ModelConfig objects
    selected_models = []
    for mid in selected_ids:
        model = next((m for m in candidates if m.model_id == mid), None)
        if model:
            selected_models.append(model)
            
    context.selected_models = selected_models
    
    if selected_models:
        context.selected_model = selected_models[0] # Primary selection
        context.is_ab_test = len(selected_models) > 1
        context.add_trace(f"Task filter selected: {[m.model_id for m in selected_models]} (A/B Test: {context.is_ab_test})")
    else:
        context.add_trace("Task filter selected nothing.")
        
    return context

import httpx

CONNECTION_POOL_SERVICE_URL = "http://localhost:8003"

def get_client_pool_status(client_id: str) -> bool:
    """
    Queries the Connection Pool Service to check if a client is warm.
    Returns True if warm, False otherwise.
    """
    try:
        # In a real high-perf scenario, we might use a shared cache or keep-alive session
        # For now, we do a quick HTTP check (or assume this runs in a sidecar)
        with httpx.Client(timeout=0.5) as client:
            resp = client.get(f"{CONNECTION_POOL_SERVICE_URL}/v1/pool/status/{client_id}")
            if resp.status_code == 200:
                data = resp.json()
                return data.get("status") == "warm"
    except Exception:
        pass
    return False

def client_filter(context: RouterContext) -> RouterContext:
    """
    Resolves the Client API config for the selected model(s).
    Finds all available clients and prioritizes those with warm connections (Connection Pool).
    """
    context.add_trace("Starting client_filter")
    
    if not context.selected_models:
        context.add_trace("No selected models for client_filter")
        return context
        
    for model in context.selected_models:
        model_id = model.model_id
        
        # Handle dummy default model (Budget fallback)
        if model_id == "dummy-default":
            context.add_trace(f"Client filter: No budget available for {model_id}. Skipping.")
            continue
        
        candidates = []
        
        # Search for all clients that support this model
        for client in context.client_registry.values():
            if isinstance(client, ClientConfig) and model_id in client.supported_models:
                candidates.append(client)
        
        if candidates:
            # Sort candidates: Prioritize clients with warm connections (Connection Pool Service)
            # We fetch status for all candidates. This might be slow if many candidates, 
            # but usually there are only 1-2 providers per model.
            
            # Helper to get sort key (True/False)
            def is_warm(c: ClientConfig):
                return get_client_pool_status(c.client_id)

            candidates.sort(key=is_warm, reverse=True)
            
            context.client_choices[model_id] = candidates
            
            # Set primary client config if it's the primary model
            if context.selected_model and context.selected_model.model_id == model_id:
                context.client_selected = candidates[0]
                
            primary_client = candidates[0]
            # We don't re-fetch status here to save time, just log the ID
            context.add_trace(f"Client filter resolved for {model_id}: {primary_client.client_id} (Backups: {len(candidates)-1})")
        else:
            context.add_trace(f"Error: No client found for model {model_id}")
            
    return context
