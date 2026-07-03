"""
Example: how client machines call the DeepSeek Q&A proxy.

This demonstrates all supported access patterns:
1. Standard requests (OpenAI-compatible format)
2. Streaming with iter_lines()
3. Simplified /chat endpoint
4. OpenAI Python SDK compatibility
"""
import requests
import json

# ── Configuration ────────────────────────────────────────────────────
PROXY_URL = "http://localhost:8000"       # Change to your proxy's IP:port
PROXY_API_KEY = "your-proxy-api-key-here" # Same as PROXY_API_KEY in .env

# ── Example 1: Standard Chat Completion ─────────────────────────────
def example_standard():
    """Standard OpenAI-compatible chat completion."""
    print("=== Example 1: Standard Chat Completion ===")
    resp = requests.post(
        f"{PROXY_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {PROXY_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "用一句话介绍Python"},
            ],
            "temperature": 0.7,
            "stream": False,
        },
        timeout=60,
    )
    if resp.status_code == 200:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        print(f"Response: {content}")
        print(f"Model: {data.get('model')}, Tokens: {data.get('usage', {})}")
    else:
        print(f"Error {resp.status_code}: {resp.text}")


# ── Example 2: Streaming (SSE) ───────────────────────────────────────
def example_streaming():
    """Streaming response with SSE chunks."""
    print("\n=== Example 2: Streaming (SSE) ===")
    resp = requests.post(
        f"{PROXY_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {PROXY_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": "数1到10"}],
            "stream": True,
        },
        stream=True,
        timeout=60,
    )
    if resp.status_code == 200:
        print("Streaming chunks:", end=" ")
        for line in resp.iter_lines():
            if line:
                line_str = line.decode("utf-8")
                if line_str.startswith("data: ") and line_str != "data: [DONE]":
                    try:
                        chunk = json.loads(line_str[6:])
                        delta = chunk.get("choices", [{}])[0].get("delta", {})
                        if "content" in delta:
                            print(delta["content"], end="", flush=True)
                    except json.JSONDecodeError:
                        pass
        print()  # newline
    else:
        print(f"Error {resp.status_code}: {resp.text}")


# ── Example 3: Simplified /chat Endpoint ─────────────────────────────
def example_simple():
    """Simplified endpoint — just a prompt string."""
    print("\n=== Example 3: Simplified /chat Endpoint ===")
    resp = requests.post(
        f"{PROXY_URL}/chat",
        headers={
            "X-API-Key": PROXY_API_KEY,  # Alternative auth method
            "Content-Type": "application/json",
        },
        json={
            "prompt": "What is 2+2?",
            "model": "deepseek-chat",
            "system": "Answer in one sentence.",
        },
        timeout=30,
    )
    if resp.status_code == 200:
        data = resp.json()
        print(f"Response: {data['response']}")
        print(f"Model: {data['model']}")
    else:
        print(f"Error {resp.status_code}: {resp.text}")


# ── Example 4: OpenAI SDK Compatibility ──────────────────────────────
def example_openai_sdk():
    """Use the official OpenAI Python SDK pointed at this proxy."""
    print("\n=== Example 4: OpenAI SDK Compatibility ===")
    try:
        import openai
    except ImportError:
        print("Skipped: openai package not installed on this client")
        return

    openai.api_key = PROXY_API_KEY
    openai.api_base = f"{PROXY_URL}/v1"

    resp = openai.ChatCompletion.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": "Say hello in 3 words"}],
        temperature=0.5,
    )
    print(f"Response: {resp.choices[0].message.content}")
    print(f"Model: {resp.model}")


# ── Example 5: Concurrent Requests ───────────────────────────────────
def example_concurrent():
    """Simulate multiple concurrent requests (using threads for simplicity)."""
    print("\n=== Example 5: Concurrent Requests ===")
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def make_request(i: int) -> dict:
        try:
            resp = requests.post(
                f"{PROXY_URL}/chat",
                headers={"X-API-Key": PROXY_API_KEY},
                json={"prompt": f"Say the number {i}"},
                timeout=30,
            )
            return {"i": i, "status": resp.status_code, "ok": resp.status_code == 200}
        except Exception as e:
            return {"i": i, "status": 0, "ok": False, "error": str(e)}

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(make_request, i) for i in range(10)]
        results = []
        for future in as_completed(futures):
            results.append(future.result())

    success = sum(1 for r in results if r["ok"])
    print(f"Results: {success}/{len(results)} successful")
    for r in sorted(results, key=lambda x: x["i"]):
        status = "OK" if r["ok"] else f"FAIL ({r.get('error', r['status'])})"
        print(f"  Request {r['i']}: {status}")


# ── Main ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("DeepSeek Q&A Proxy — Client Examples")
    print(f"Proxy URL: {PROXY_URL}")
    print(f"API Key: {'***' + PROXY_API_KEY[-4:] if len(PROXY_API_KEY) > 4 else '***'}")
    print()

    # Quick health check first
    try:
        health = requests.get(f"{PROXY_URL}/health", timeout=5)
        if health.status_code == 200:
            print(f"Proxy is online: {health.json()}\n")
        else:
            print(f"Proxy health check failed: {health.status_code}")
            exit(1)
    except requests.ConnectionError:
        print(f"ERROR: Cannot connect to {PROXY_URL}")
        print("Make sure the proxy is running: python main.py")
        exit(1)

    # Run examples
    example_standard()
    example_streaming()
    example_simple()
    example_openai_sdk()
    example_concurrent()

    print("\nAll examples completed!")
