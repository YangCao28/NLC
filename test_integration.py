import requests
import json
import time
import sys

def test_main_service():
    url = "http://localhost:8000/v1/nlc/backend/completions"
    
    payload = {
        "unitedRequest": {
            "userRequest": {
                "user_id": "1001",
                "query": "Hello, world! This is a test query.",
                "timestamp": "2023-10-27T10:00:00Z"
            },
            "globalContext": "<root>Global Context</root>",
            "panelContext": "<root>Panel Context</root>",
            "request_id_nlc": f"req-{int(time.time())}",
            "task_type": "chat"
        }
    }
    
    print(f"Sending request to {url}...")
    print(f"Payload: {json.dumps(payload, indent=2)}")
    
    try:
        response = requests.post(url, json=payload)
        print(f"\nStatus Code: {response.status_code}")
        
        if response.status_code == 200:
            print("Response Body:")
            print(json.dumps(response.json(), indent=2))
            print("\nSUCCESS: Received valid response.")
        else:
            print("Response Body:")
            print(response.text)
            print("\nFAILURE: Request failed.")
            
    except Exception as e:
        print(f"\nEXCEPTION: {e}")
        print("Make sure the docker services are running (docker-compose up).")

if __name__ == "__main__":
    test_main_service()
