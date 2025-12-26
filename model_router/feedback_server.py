from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn
import sys
import os

# Ensure we can import from the project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from model_router.mab import bandit_manager

app = FastAPI(title="NLC Model Router Feedback API")

class FeedbackRequest(BaseModel):
    request_id: str
    parent_request_id: str
    task_type: str
    model_id: str
    reward: float

@app.post("/v1/feedback")
async def submit_feedback(feedback: FeedbackRequest):
    """
    Update model weights based on user feedback (reward).
    Reward should be a float, typically between 0.0 and 1.0.
    """
    try:
        bandit_manager.update(
            task_type=feedback.task_type,
            model_id=feedback.model_id,
            reward=feedback.reward
        )
        
        # Get updated stats for verification
        stats = bandit_manager.get_stats(feedback.task_type, feedback.model_id)
        
        return {
            "status": "success", 
            "message": "Model weights updated",
            "current_stats": {
                "count": stats.count,
                "avg_reward": stats.avg_reward
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    print("Starting Feedback API on port 8002...")
    uvicorn.run(app, host="0.0.0.0", port=8002)
