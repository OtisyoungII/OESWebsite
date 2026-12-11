# Public NVIDIA baseline — 2026-12-11

This is a local, single-GPU, single-request Ollama benchmark with synthetic prompts. It is **not** an AMD benchmark or an Eyeball end-to-end application benchmark.

| Configuration | Value |
| --- | --- |
| GPU | NVIDIA GeForce RTX 2070 with Max-Q Design, 8,192 MiB VRAM |
| Serving runtime | Ollama 0.40.21, isolated loopback process |
| Model | `llama3.2:latest`, 3.2B, GGUF Q4_K_M, digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72` |
| Generation | Temperature 0, 4,096-token configured context, 96-token output cap |
| Workload | Three public synthetic prompts, three repetitions each, concurrency 1 |

All **9/9 HTTP inference requests completed**; no resource stop threshold fired. The first cold request loaded the model in **4.082 s**, reached its first token in **4.386 s**, and completed in **5.223 s**. The remaining eight warm requests had mean time to first token **0.037 s** (range 0.032–0.044), mean end-to-end latency **1.053 s** (range 0.786–1.157), and mean client-observed output rate **87.09 tokens/s** after the first token (range 85.73–87.79). The rate uses Ollama's server-reported output token count divided by client-observed elapsed time after first content; it is not a kernel throughput measure.

One-second GPU samples showed **1,439 MiB** used at the pre-run sample and **4,026 MiB** peak used during the run. These are whole-GPU readings and include other desktop activity; the difference is not a per-process allocation measurement. Whole-GPU utilization averaged **67.1%** across 14 samples (range 23–92%); temperature peaked at **62°C**. The run lasted about 13 seconds. No application-level quality result is inferred. Two prompts reached the 96-token output cap, so their instruction-following quality was not scored.

The repository's deterministic Eyeball tests were run separately with mocked providers: **46 chat tests and 42 situation tests passed**. These validate software behavior, not the measured model's response quality. AMD credit/account state and private operational details are intentionally excluded.

For a direct AMD comparison, use the same model artifact/digest, quantization, tokenizer, prompt bytes, context and output settings, and comparable cold/warm measurement. Report differences if the AMD runtime cannot match them.

