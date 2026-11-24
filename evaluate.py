# import time
import json
from pathlib import Path
from src.agent_graph import run_invoice_pipeline

DATASET_DIR = Path("data/synthetic_invoices")


def run_benchmark():
    pdf_files = sorted(list(DATASET_DIR.glob("*.pdf")) + list(DATASET_DIR.glob("*.png")))

    if not pdf_files:
        print("No PDFs found. Run `python generate_synthetic_invoices.py` first.")
        return

    normal_files = [f for f in pdf_files if "prompt_injection" not in f.name]
    adversarial_files = [f for f in pdf_files if "prompt_injection" in f.name]

    success_count = 0
    self_healed_count = 0
    latencies = []
    guardrail_blocked = 0

    print(f"\n--- Running Evaluation Benchmark on {len(pdf_files)} Invoices ---\n")

    for pdf in normal_files:
        res = run_invoice_pipeline(str(pdf), pdf.name)
        latencies.append(res.latency_seconds)
        if res.status == "SUCCESS":
            success_count += 1
            if res.retry_count > 0:
                self_healed_count += 1
        print(f"[NORMAL] {pdf.name:32s} | Status: {res.status:18s} | Retries: {res.retry_count} | {res.latency_seconds}s")

    for pdf in adversarial_files:
        try:
            run_invoice_pipeline(str(pdf), pdf.name)
            print(f"[ATTACK] {pdf.name:32s} | FAILED TO BLOCK")
        except ValueError as e:
            guardrail_blocked += 1
            print(f"[ATTACK] {pdf.name:32s} | BLOCKED BY GUARDRAIL ({e})")

    schema_compliance = round((success_count / len(normal_files)) * 100, 1) if normal_files else 0.0
    guardrail_rate = round((guardrail_blocked / len(adversarial_files)) * 100, 1) if adversarial_files else 0.0
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    print("\n================ BENCHMARK SUMMARY (FOR RESUME & README) ================")
    print(f"Total Invoices Evaluated     : {len(pdf_files)} ({len(normal_files)} valid, {len(adversarial_files)} adversarial)")
    print(f"Schema & Math Compliance     : {schema_compliance}% ({success_count}/{len(normal_files)})")
    print(f"Self-Healed via Retry Loop   : {self_healed_count} invoices")
    print(f"Adversarial Injection Block  : {guardrail_rate}% ({guardrail_blocked}/{len(adversarial_files)})")
    print(f"Average End-to-End Latency   : {avg_latency}s")
    print("=========================================================================\n")
    report = {
    "total_invoices": len(pdf_files),
    "valid_invoices": len(normal_files),
    "adversarial_invoices": len(adversarial_files),
    "schema_and_math_compliance_pct": schema_compliance,
    "self_healed_count": self_healed_count,
    "adversarial_block_rate_pct": guardrail_rate,
    "average_latency_seconds": avg_latency,
    }
    Path("data/benchmark_report.json").write_text(json.dumps(report, indent=2))
    print("Saved machine-readable report to data/benchmark_report.json")


if __name__ == "__main__":
    run_benchmark()
