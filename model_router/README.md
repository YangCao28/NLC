# NLC Model Router

The **NLC Model Router** is a modular, functional pipeline library designed to intelligently select the best Large Language Model (LLM) for a given user request. It combines rule-based filtering (Budget) with reinforcement learning (Multi-Armed Bandit) to optimize for both cost and performance.

## Architecture

The router operates as a synchronous **Filter Pipeline** for low-latency decision making, paired with an asynchronous **Feedback Loop** for continuous learning.

```mermaid
graph TD
    User[User Request] --> API[NLC Main API]
    
    subgraph "Context Assembly - Realtime"
        API --"1. Fetch Balance (Redis/DB)"--> DB[(User Balance)]
        DB --"2. Inject Budget"--> API
    end

    subgraph "Router Pipeline - Synchronous"
        API --"3. Run Pipeline"--> F1[Budget Filter]
        F1 --> F2[Task Filter - MAB]
        F2 --> F3[Client Filter]
    end
    
    F3 --> LLM[LLM Execution]
    LLM --> API
    API --> User
    
    subgraph "Learning Loop - Asynchronous"
        User --"Feedback - Reward"--> FB[Feedback API]
        FB --> MAB[MAB Updater]
        MAB --"Update Weights"--> State[(router_state.json)]
    end
    
    State -.->|"Read Stats"| F2
```

## Core Components

### 1. Filter Pipeline (`pipeline.py`, `filters.py`)
The pipeline executes a sequence of functional filters. Each filter transforms the `RouterContext`.

*   **Budget Filter**: 
    *   Filters out models that exceed the user's `cost_per_token` budget.
    *   **Fallback**: If no models fit the budget, it falls back to a `dummy-default` model (cost=0) to ensure the pipeline doesn't crash.
*   **Task Filter (MAB)**:
    *   Selects the best model(s) from the available candidates.
    *   **Algorithm**: Epsilon-Greedy Multi-Armed Bandit.
    *   **Cold Start / A/B Testing**: If a task type has low interaction history (<10), it automatically selects **2 models** to perform an A/B test.
*   **Client Filter**:
    *   Resolves the specific API Client configuration (API Key, Endpoint) for the selected model(s).
    *   Handles the `dummy-default` model by returning an empty client config.

### 2. Multi-Armed Bandit (`mab.py`)
*   **Strategy**: Epsilon-Greedy (Exploration vs. Exploitation).
*   **Persistence**: State (counts, rewards) is automatically saved to `data/router_state.json`.
*   **Cold Start**: Prioritizes exploration when data is scarce.

### 3. Feedback API (`feedback_server.py`)
A standalone FastAPI service to receive user feedback and update model weights.

*   **Endpoint**: `POST /v1/feedback`
*   **Payload**:
    ```json
    {
      "request_id": "req_123",
      "parent_request_id": "parent_456",
      "task_type": "code_generation",
      "model_id": "gpt-4",
      "reward": 0.8
    }
    ```

## Usage

### Using the Library (In NLC Core)

```python
from model_router.types import RouterContext, ModelConfig
from model_router.filters import budget_filter, task_filter, client_filter
from model_router.pipeline import run_pipeline

# 1. Setup Context
ctx = RouterContext(
    user_id="user_1",
    task_type="coding",
    user_budget=0.05,
    available_models=[...]
)

# 2. Run Pipeline
filters = [budget_filter, task_filter, client_filter]
result_ctx = run_pipeline(ctx, filters)

# 3. Use Result
if result_ctx.is_ab_test:
    print(f"A/B Testing: {[m.model_id for m in result_ctx.selected_models]}")
else:
    print(f"Selected: {result_ctx.selected_model.model_id}")
```

### Running the Feedback Server

```bash
# Start the feedback service on port 8002
python model_router/feedback_server.py
```

## Directory Structure

*   `pipeline.py`: Core pipeline execution logic.
*   `filters.py`: Implementation of individual filters.
*   `mab.py`: Bandit algorithms and state management.
*   `types.py`: Data classes (`RouterContext`, `ModelConfig`, etc.).
*   `feedback_server.py`: API for receiving rewards.
*   `demo.py`: Standalone demonstration script.
