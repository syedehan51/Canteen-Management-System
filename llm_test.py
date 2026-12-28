import os, requests

r = requests.post(
    "https://api.groq.com/openai/v1/chat/completions",
    headers={"Authorization": "Bearer " + os.environ["LLM_API_KEY"]},
    json={"model": "openai/gpt-oss-20b",
          "messages": [{"role": "user", "content": "Say hello in one short sentence."}]},
    timeout=20,
)
print(r.status_code)
print(r.json())