from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from starlette.background import BackgroundTask
from src.models import UnitedRequest
from src.services import infra
from model_router.router_types import RouterContext, ModelConfig, ClientConfig
from model_router.pipeline import run_pipeline
from model_router.filters import budget_filter, task_filter, client_filter
import uvicorn
import asyncio
import json
import time
import httpx

app = FastAPI(
    title="Nexus LLM Core (NLC) United API",
    description="Unified API for interacting with NexusOS LLM services",
    version="1.0.0"
)

@app.get("/")
async def root():
    return {"status": "online", "service": "NLC United API"}

def get_nested_value(data, path):
    try:
        for key in path:
            if isinstance(data, list) and isinstance(key, int):
                if key < len(data):
                    data = data[key]
                else:
                    return None
            elif isinstance(data, dict):
                data = data.get(key)
            else:
                return None
        return data
    except Exception:
        return None

def build_request_params(template: dict, client: ClientConfig, model: ModelConfig, query: str, stream: bool):
    # 1. URL
    url = client.endpoint.rstrip("/") + template.get("url_suffix", "")
    
    # 2. Headers
    headers = template.get("headers", {}).copy()
    for k, v in headers.items():
        if isinstance(v, str):
            headers[k] = v.format(api_key=client.api_key)
            
    # 3. Body
    body_template = template.get("body", {})
    # Recursive format would be better, but for now flat replacement or specific structure
    # We assume simple structure for demo
    body = {}
    for k, v in body_template.items():
        if isinstance(v, str):
            # Handle boolean conversion for 'stream'
            if k == "stream" and v == "{stream}":
                body[k] = stream
            else:
                body[k] = v.format(model_id=model.model_id, query=query, stream=stream)
        elif isinstance(v, list):
            # Handle messages list specially
            new_list = []
            for item in v:
                if isinstance(item, dict):
                    new_item = {}
                    for ik, iv in item.items():
                        new_item[ik] = iv.format(query=query)
                    new_list.append(new_item)
                else:
                    new_list.append(item)
            body[k] = new_list
        else:
            body[k] = v
            
    return url, headers, body

CONNECTION_POOL_SERVICE_URL = "http://localhost:8003"

async def report_connection_status(client_id: str, success: bool, latency_ms: int = 0):
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{CONNECTION_POOL_SERVICE_URL}/v1/pool/report/{client_id}",
                params={"success": success, "latency": latency_ms}
            )
    except Exception:
        pass

async def stream_generator(model: ModelConfig, query: str, clients: list, templates: dict):
    """
    Streaming response generator with Retry Logic using JSON-configured templates.
    """
    template = templates.get(model.provider)
    if not template:
        yield f"data: {json.dumps({'error': f'No template for provider {model.provider}'})}\n\n"
        return

    for client in clients:
        start_time = time.time()
        try:
            print(f"Attempting connection to {client.client_id}...")
            url, headers, body = build_request_params(template, client, model, query, stream=True)
            
            # Explicit timeout configuration
            timeout = httpx.Timeout(60.0, connect=10.0)
            
            async with httpx.AsyncClient(timeout=timeout) as c:
                try:
                    async with c.stream("POST", url, json=body, headers=headers) as response:
                        response.raise_for_status()
                        
                        # Report success (latency is time to first byte)
                        latency = int((time.time() - start_time) * 1000)
                        asyncio.create_task(report_connection_status(client.client_id, True, latency))
                        
                        stream_prefix = template.get("stream_prefix", "data: ")
                        stream_path = template.get("stream_path", [])
                        stream_end = template.get("stream_end", "[DONE]")
                        
                        async for line in response.aiter_lines():
                            if not line.strip():
                                continue
                            if line.startswith(stream_prefix):
                                data_str = line[len(stream_prefix):].strip()
                                if data_str == stream_end:
                                    yield "data: [DONE]\n\n"
                                    return
                                
                                try:
                                    data_json = json.loads(data_str)
                                    content = get_nested_value(data_json, stream_path)
                                    if content:
                                        yield f"data: {json.dumps({'content': content})}\n\n"
                                except Exception:
                                    pass
                except httpx.TimeoutException as e:
                    raise TimeoutError(f"Connection timed out after {timeout.read}s") from e
                except httpx.HTTPStatusError as e:
                    raise ValueError(f"HTTP {e.response.status_code} error") from e
                except Exception as e:
                    raise RuntimeError(f"Network error: {str(e)}") from e
                    
            return # Success
            
        except Exception as e:
            print(f"Client {client.client_id} failed: {type(e).__name__} - {e}. Trying next...")
            asyncio.create_task(report_connection_status(client.client_id, False))
            continue
            
    # If all fail
    yield f"data: {json.dumps({'error': 'All providers failed'})}\n\n"

async def fetch_completion(model: ModelConfig, query: str, clients: list, templates: dict) -> str:
    """
    Fetch full completion with Retry Logic using JSON-configured templates.
    """
    template = templates.get(model.provider)
    if not template:
        raise HTTPException(status_code=500, detail=f"No template for provider {model.provider}")

    for client in clients:
        start_time = time.time()
        try:
            print(f"Attempting connection to {client.client_id} ({client.endpoint})...")
            url, headers, body = build_request_params(template, client, model, query, stream=False)
            
            # Explicit timeout configuration
            timeout = httpx.Timeout(60.0, connect=10.0)
            
            async with httpx.AsyncClient(timeout=timeout) as c:
                try:
                    response = await c.post(url, json=body, headers=headers)
                    response.raise_for_status()
                except httpx.TimeoutException as e:
                    raise TimeoutError(f"Connection timed out after {timeout.read}s") from e
                except httpx.HTTPStatusError as e:
                    raise ValueError(f"HTTP {e.response.status_code} error") from e
                except Exception as e:
                    raise RuntimeError(f"Network error: {str(e)}") from e
                
                # Report success
                latency = int((time.time() - start_time) * 1000)
                asyncio.create_task(report_connection_status(client.client_id, True, latency))
                
                data = response.json()
                
                content = get_nested_value(data, template.get("response_path", []))
                if content is None:
                    raise ValueError("Could not parse response content")
                return content

        except Exception as e:
            print(f"Client {client.client_id} failed: {type(e).__name__} - {e}. Trying next...")
            asyncio.create_task(report_connection_status(client.client_id, False))
            continue
            
    raise HTTPException(status_code=502, detail="All providers failed to return a response")


@app.post("/v1/nlc/backend/completions")
async def chat_completions(request: UnitedRequest):
    """
    Process a United Request for LLM completion.
    """
    user_req = request.unitedRequest.userRequest
    user_id = user_req.user_id
    
    # 1. Fetch Budget (Redis -> DB)
    budget, total_budget = await infra.get_budget(user_id)
    
    # 2. Load Config
    models, clients, templates = infra.load_config()
    
    # 3. Construct Router Context
    ctx = RouterContext(
        user_id=user_id,
        request_id=request.unitedRequest.request_id_nlc,
        task_type=request.unitedRequest.task_type,
        query=user_req.query,
        available_models=models,
        client_registry=clients,
        user_budget=budget,
        total_user_budget=total_budget
    )
    
    # 4. Run Pipeline (Synchronous Logic)
    # Filters: Budget -> Task (MAB) -> Client
    filters = [budget_filter, task_filter, client_filter]
    final_ctx = run_pipeline(ctx, filters)
    
    # 5. Execute LLM Request (Real Logic)
    
    # Validate Router Selection
    if not final_ctx.client_selected or not final_ctx.selected_model:
        raise HTTPException(status_code=500, detail="No model or client selected by router")
        
    selected_model = final_ctx.selected_model
    
    # Get the prioritized list of clients (Primary + Backups)
    # The router has already sorted these by connection health (warmest first)
    candidate_clients = final_ctx.client_choices.get(selected_model.model_id, [])
    
    if not candidate_clients:
         raise HTTPException(status_code=500, detail="No clients available for selected model")
         
    # cost_per_token is now dependent on the client used.
    # For simplicity in this demo, we take the cost from the first candidate client.
    # In a real scenario, we should track which client actually succeeded and use that cost.
    # Since we have retry logic inside stream_generator/fetch_completion, we need to pass cost handling there or return the used client.
    # For now, we assume the first one is the primary choice and use its cost as an estimate.
    cost_per_token = candidate_clients[0].supported_models.get(selected_model.model_id, 0.0)
    
    # 6. Return Response (Stream or JSON)
    is_streaming = request.unitedRequest.task_type in ["coding", "chat", "code_generation"]
    
    if is_streaming:
        # For streaming, we need to wrap the generator to count tokens on the fly
        async def cost_tracking_generator(generator, user_id, cost_per_token):
            total_tokens = 0
            try:
                async for chunk in generator:
                    # Handle [DONE] message
                    if "[DONE]" in chunk:
                        yield chunk
                        continue
                        
                    # Simple estimation: 1 char ~= 0.25 tokens (very rough)
                    try:
                        content = json.loads(chunk.replace("data: ", "").strip())
                        if "content" in content:
                            total_tokens += len(content["content"]) // 4 
                    except json.JSONDecodeError:
                        pass # Ignore parse errors for non-json chunks
                        
                    yield chunk
            except Exception as e:
                # Log error, maybe refund?
                print(f"Stream error: {e}")
                raise e
            finally:
                # After stream ends (or fails), update budget
                if total_tokens > 0:
                    total_cost = total_tokens * cost_per_token
                    try:
                        await infra.update_budget(user_id, total_cost)
                    except Exception as e:
                        print(f"Failed to update budget after stream: {e}")
                        # We can't change response status here as stream is done/broken

        # Pass the whole list of candidates to the generator
        # The generator should implement the retry logic (Try Client A -> Fail -> Try Client B)
        raw_stream = stream_generator(selected_model, user_req.query, candidate_clients, templates)
        
        return StreamingResponse(
            cost_tracking_generator(raw_stream, user_id, cost_per_token),
            media_type="text/event-stream"
        )
    else:
        # Non-streaming: Get full response
        # Execute real request with retry logic
        response_content = await fetch_completion(selected_model, user_req.query, candidate_clients, templates)
        
        completion_tokens = len(response_content) // 4
        prompt_tokens = len(user_req.query) // 4
        total_tokens = prompt_tokens + completion_tokens
        total_cost = total_tokens * cost_per_token
        
        # Update budget synchronously to ensure atomicity (DB success -> Response success)
        # If DB update fails, this will raise an exception and return 500 Error
        await infra.update_budget(user_id, total_cost)
        
        return JSONResponse(
            content={
                "id": f"chatcmpl-{ctx.request_id}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": selected_model.model_id,
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": response_content
                        },
                        "finish_reason": "stop"
                    }
                ],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens
                }
            }
        )

if __name__ == "__main__":
    uvicorn.run("src.main:app", host="0.0.0.0", port=8000, reload=True)
