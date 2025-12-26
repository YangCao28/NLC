import json
import os
from model_router.router_types import RouterContext, ModelConfig, ClientConfig
from model_router.filters import budget_filter, task_filter, client_filter
from model_router.pipeline import run_pipeline

def load_config():
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "models_config.json")
    with open(config_path, 'r') as f:
        data = json.load(f)
        
    models = [ModelConfig(**m) for m in data["models"]]
    clients = {c["client_id"]: ClientConfig(**c) for c in data["clients"]}
    return models, clients

def main():
    # 1. Load Data from JSON
    models, clients = load_config()
    
    # 2. Create Context
    ctx = RouterContext(
        user_id="user_123",
        request_id="req_001",
        task_type="code_generation",
        query="Write a python script",
        available_models=models,
        user_budget=0.02, # Remaining budget
        total_user_budget=0.1, # Total budget (20% remaining -> Frugal tier?)
        client_registry=clients
    )
    
    # 3. Define Pipeline
    filters = [budget_filter, task_filter, client_filter]
    
    # 4. Run
    result_ctx = run_pipeline(ctx, filters)
    
    # 5. Output
    print("Trace:")
    for t in result_ctx.trace:
        print(f" - {t}")
        
    if result_ctx.selected_models:
        print(f"\nSelected Models: {[m.model_id for m in result_ctx.selected_models]}")
        print(f"Is A/B Test: {result_ctx.is_ab_test}")
        
    if result_ctx.client_choices:
        print("\nClient Configs:")
        for mid, cfgs in result_ctx.client_choices.items():
            print(f" - {mid}: {[c.client_id for c in cfgs]}")

if __name__ == "__main__":
    main()
