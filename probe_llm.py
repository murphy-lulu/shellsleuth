"""Step 2 check: one round-trip to the LLM API. Run: .venv\\Scripts\\python.exe probe_llm.py"""
from openai import OpenAI

from config import load_settings


def main() -> None:
    s = load_settings()
    client = OpenAI(api_key=s.api_key, base_url=s.base_url)
    resp = client.chat.completions.create(
        model=s.model,
        messages=[
            {"role": "system", "content": "You are a terse assistant."},
            {"role": "user", "content": "Reply with exactly: API_OK"},
        ],
        temperature=0,
    )
    print("model:", resp.model)
    print("reply:", resp.choices[0].message.content)
    print("usage:", resp.usage)


if __name__ == "__main__":
    main()
