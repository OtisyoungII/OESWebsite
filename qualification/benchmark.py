"""Small, dependency-free, loopback inference benchmark. No cloud provisioning."""

import argparse
import concurrent.futures
import json
import pathlib
import time
import urllib.request


def run_one(config, prompt, endpoint):
    provider = config["provider"]
    if provider == "ollama":
        url = endpoint.rstrip("/") + "/api/generate"
        payload = {"model": config["model"], "prompt": prompt, "stream": True,
                   "options": {"num_ctx": config["context_length"],
                               "num_predict": config["max_output_tokens"],
                               "temperature": config["temperature"]}}
    elif provider == "openai_compatible":
        url = endpoint.rstrip("/") + "/v1/chat/completions"
        payload = {"model": config["model"], "messages": [{"role": "user", "content": prompt}],
                   "stream": True, "stream_options": {"include_usage": True},
                   "max_tokens": config["max_output_tokens"],
                   "temperature": config["temperature"]}
    else:
        raise ValueError("provider must be ollama or openai_compatible")
    request = urllib.request.Request(url, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    start = time.perf_counter()
    first = None
    pieces = []
    usage = {}
    with urllib.request.urlopen(request, timeout=180) as response:
        for raw in response:
            line = raw.decode("utf-8").strip()
            if not line:
                continue
            if provider == "openai_compatible":
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                item = json.loads(line[6:])
                token = (item.get("choices") or [{}])[0].get("delta", {}).get("content") or ""
                usage = item.get("usage") or usage
            else:
                item = json.loads(line)
                token = item.get("response") or ""
                if item.get("done"):
                    usage = {"completion_tokens": item.get("eval_count"),
                             "load_duration_ns": item.get("load_duration"),
                             "prompt_eval_count": item.get("prompt_eval_count")}
            if token:
                if first is None:
                    first = time.perf_counter()
                pieces.append(token)
    end = time.perf_counter()
    count = usage.get("completion_tokens")
    return {"ok": True, "ttft_s": None if first is None else round(first-start, 4),
            "latency_s": round(end-start, 4),
            "output_tokens": count,
            "tokens_per_s_after_first": (round(count/(end-first), 3)
                                          if count and first and end > first else None),
            "load_s": (round(usage["load_duration_ns"]/1e9, 4)
                       if usage.get("load_duration_ns") is not None else None),
            "prompt_tokens": usage.get("prompt_tokens", usage.get("prompt_eval_count")),
            "response": "".join(pieces)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--endpoint")
    args = parser.parse_args()
    config = json.loads(pathlib.Path(args.config).read_text(encoding="utf-8"))
    endpoint = args.endpoint or config["endpoint"]
    if not endpoint.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise SystemExit("Endpoint must be loopback; tunnel remote services separately")
    cases = []
    for concurrency in config["concurrency"]:
        for repeat in range(config["repeats"]):
            for offset in range(0, len(config["prompts"]), concurrency):
                batch = config["prompts"][offset:offset + concurrency]
                with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
                    futures = [pool.submit(run_one, config, p, endpoint) for p in batch]
                    for index, future in enumerate(futures):
                        try:
                            result = future.result()
                        except Exception as exc:
                            result = {"ok": False, "error": type(exc).__name__ + ": " + str(exc)}
                        cases.append({"concurrency": concurrency, "repeat": repeat,
                                      "prompt_index": offset + index, **result})
    report = {"provider": config["provider"], "model": config["model"],
              "context_length": config["context_length"], "cases": cases}
    pathlib.Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {len(cases)} cases to {args.output}")


if __name__ == "__main__":
    main()

