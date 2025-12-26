# NLC United API Implementation

This is a reference implementation of the NLC United API using Python and FastAPI.

## Prerequisites

- Python 3.8+

## Installation

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Running the Server

Start the development server:

```bash
python src/main.py
```

Or using uvicorn directly:

```bash
uvicorn src.main:app --reload
```

The API will be available at `http://localhost:8000`.

## API Documentation

Once running, visit `http://localhost:8000/docs` for the interactive Swagger UI documentation.

## Endpoint

### POST /v1/nlc/backend/completions

Accepts the `UnitedRequest` JSON structure defined in `06_nlc_united_api.md`.

**Example Payload:**

```json
{
  "unitedRequest": {
    "userRequest": {
      "query": "Explain this code",
      "timestamp": "2025-12-16T10:00:00Z"
    },
    "globalContext": "<GlobalContext><ProjectRoot>/path/to/project</ProjectRoot><OS>Windows</OS></GlobalContext>",
    "panelContext": "<PanelContext type=\"TextEditor\"><FileContext><Path>src/main.py</Path></FileContext></PanelContext>",
    "request_id_nlc": "req_123",
    "task_type": "explanation"
  }
}
```
