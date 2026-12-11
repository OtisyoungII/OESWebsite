# AMD Instinct qualification (preflight)

This branch contains a non-production benchmark harness and a research plan. No cloud instance is provisioned by these files. Do not put API keys, customer conversations, or production environment files in this directory.

## Run only after founder approval and credit checks

1. Record the exact model digest/revision, quantization, context length, image, ROCm/runtime version, GPU SKU, available credits, expiration, and hourly rate in a private run manifest.
2. Use a single MI300X, with no paid volume, backup, snapshot, or extra service. Confirm an automatic destroy mechanism and a manual destroy fallback. Powered-off VMs can still bill.
3. Start a loopback-only Ollama or vLLM endpoint in the isolated VM. Copy only this folder and public model weights. Never copy `.env`, credentials, financial records, or production logs.
4. Run `python qualification/benchmark.py --config qualification/config.example.json --output run.json`. Set `--endpoint` to the loopback API if needed. The example model is a placeholder: pin the same model artifact and settings on each platform before claiming a direct comparison.
5. Collect GPU telemetry separately at 1-second intervals (`rocm-smi` on AMD, `nvidia-smi` on NVIDIA). Record startup/load and idle intervals. Sanitize hostnames, IP addresses, usernames, paths, and tokens before committing evidence.
6. Destroy the instance, then verify that the cloud console shows it absent and that credit consumption stopped.

The harness measures HTTP stream latency and throughput. It reports server token counts only when supplied by the API. It does not infer token counts from words. Run at least three repeats per case and retain failed cases. Eyeball application evaluation must also be run separately against the same model through `ChatService`; raw model throughput alone is not an Eyeball quality result.

