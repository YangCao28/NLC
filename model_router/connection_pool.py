from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Dict, List
import uvicorn
import random

app = FastAPI(title="NLC Connection Pool Service")

# In-memory state of connection pools
# This tracks active TCP connections, health checks, latency stats
pool_state: Dict[str, Dict] = {}

class PoolStatus(BaseModel):
    client_id: str
    status: str # warm, cold, down
    active_connections: int
    latency_ms: int

@app.get("/v1/pool/status/{client_id}", response_model=PoolStatus)
async def get_pool_status(client_id: str):
    if client_id not in pool_state:
        # Default to cold if unknown
        return PoolStatus(client_id=client_id, status="cold", active_connections=0, latency_ms=0)
    
    data = pool_state[client_id]
    return PoolStatus(client_id=client_id, **data)

@app.post("/v1/pool/report/{client_id}")
async def report_connection(client_id: str, success: bool, latency: int):
    """
    Report connection result to update pool stats
    """
    if client_id not in pool_state:
        pool_state[client_id] = {"active_connections": 0, "status": "cold", "latency_ms": 0}
        
    state = pool_state[client_id]
    if success:
        state["status"] = "warm"
        state["active_connections"] += 1
        # Simple moving average for latency
        if state["latency_ms"] == 0:
            state["latency_ms"] = latency
        else:
            state["latency_ms"] = int((state["latency_ms"] * 0.8) + (latency * 0.2))
    else:
        # If failed, maybe mark as down or cold?
        state["active_connections"] = max(0, state["active_connections"] - 1)
        
    return {"status": "updated", "current_state": state}

if __name__ == "__main__":
    print("Starting Connection Pool Service on port 8003...")
    uvicorn.run(app, host="0.0.0.0", port=8003)
