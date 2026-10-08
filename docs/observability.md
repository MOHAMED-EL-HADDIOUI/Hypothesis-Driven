# Observability

- **Logs**: structlog JSON (`timestamp, level, event, correlation_id`,
  `run_id/task_id/agent_id`, `model/provider`, latency, outcome, error code).
  Secret fields (`password/api_key/token/...`) are scrubbed by a processor
  before rendering (tested). No secret ever reaches a log record.
- **Metrics** (`GET /metrics`, Prometheus): `tasks_created_total`,
  `bids_submitted_total`, `auctions_total/failed`, `settlements_total{outcome}`,
  `judge_runs_total{tier}`, `judge_disagreements_total`, `provider_errors_total{kind}`,
  `budget_exhaustions_total`, `rate_limit_hits_total`, latency histograms
  (request/provider/judge), `estimated/actual_cost_total`.
- **Tracing**: OTel spans at HTTP/auction/provider/judge/settlement/DB/MCP
  boundaries when the SDK is present, no-op context otherwise; correlation IDs
  join operational events to research runs.
- **Dashboards**: the Market Observatory replays the same event stream an
  operator would query; experiment comparison reads run manifests.
