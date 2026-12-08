from model_api import CostLedger, GatewayTraceEvent, Metrics, ModelPrice, TokenUsage


def event(status="ok", prompt=1000, completion=500, total_ms=100.0, trace_id="t1"):
    return GatewayTraceEvent(
        trace_id=trace_id,
        provider="deepseek",
        model="deepseek-chat",
        attempt=1,
        status=status,
        error_code=None if status == "ok" else "rate_limited",
        usage=TokenUsage(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion,
        ),
        total_ms=total_ms,
    )


def test_cost_ledger_calculates_and_sums_cost():
    ledger = CostLedger()
    price = ModelPrice(input_per_million=2.0, output_per_million=4.0)
    ledger.record(event(prompt=1000, completion=500), price)
    ledger.record(event(prompt=2000, completion=1000, trace_id="t2"), price)
    assert ledger.entries[0].cost == 0.004
    assert ledger.total() == 0.012


def test_metrics_success_rate_and_p95():
    metrics = Metrics()
    metrics.record(event(total_ms=100))
    metrics.record(event(total_ms=200))
    metrics.record(event(status="failed", total_ms=300))
    metrics.record(event(total_ms=400))
    assert metrics.success == 3 and metrics.failure == 1
    assert metrics.success_rate == 0.75
    assert metrics.p95_latency_ms == 400
