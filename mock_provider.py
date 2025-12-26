from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
import uvicorn
import json
import asyncio

app = FastAPI()

async def openai_stream_generator(model: str):
    chunks = ["Mock ", "OpenAI ", "Streaming ", "Response ", "for ", model]
    for chunk in chunks:
        data = {
            "id": "mock-stream-123",
            "object": "chat.completion.chunk",
            "created": 1677652288,
            "model": model,
            "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}]
        }
        yield f"data: {json.dumps(data)}\n\n"
        await asyncio.sleep(0.1)
    yield "data: [DONE]\n\n"

@app.post("/chat/completions")
async def openai_mock_no_v1(request: Request):
    return await openai_mock(request)

@app.post("/v1/chat/completions")
async def openai_mock(request: Request):
    body = await request.json()
    print(f"Received OpenAI request: {body}")
    
    if body.get("stream"):
        return StreamingResponse(openai_stream_generator(body.get("model", "gpt-3.5-turbo")), media_type="text/event-stream")

    return {
        "id": "mock-openai-123",
        "object": "chat.completion",
        "created": 1677652288,
        "model": body.get("model", "gpt-3.5-turbo"),
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": f"Mock OpenAI response for model {body.get('model')}. Query was processed."
                },
                "finish_reason": "stop"
            }
        ],
        "usage": {
            "prompt_tokens": 10,
            "completion_tokens": 10,
            "total_tokens": 20
        }
    }

async def anthropic_stream_generator(model: str):
    chunks = ["Mock ", "Anthropic ", "Streaming ", "Response ", "for ", model]
    for chunk in chunks:
        data = {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": chunk}
        }
        yield f"data: {json.dumps(data)}\n\n"
        await asyncio.sleep(0.1)
    # Matching the provider_templates.json expectation for stream_end might be tricky
    # Template says: "stream_end": "event: message_stop"
    # But main.py expects line.startswith("data: ") and then content == stream_end
    # So we send:
    yield "data: event: message_stop\n\n" 

@app.post("/v1/messages")
async def anthropic_mock(request: Request):
    body = await request.json()
    print(f"Received Anthropic request: {body}")
    
    if body.get("stream"):
        return StreamingResponse(anthropic_stream_generator(body.get("model", "claude-3-sonnet")), media_type="text/event-stream")

    return {
        "id": "mock-anthropic-123",
        "type": "message",
        "role": "assistant",
        "content": [
            {
                "type": "text",
                "text": f"Mock Anthropic response for model {body.get('model')}. Query was processed."
            }
        ],
        "model": body.get("model", "claude-3-sonnet"),
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 10,
            "output_tokens": 10
        }
    }

if __name__ == "__main__":
    print("Starting Mock Provider on port 8001...")
    uvicorn.run(app, host="0.0.0.0", port=8001)
