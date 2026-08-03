namespace UserManagement.LoadTests.Reporting;

public sealed record LoadScenarioResult(
    string Scenario,
    bool Passed,
    int Workers,
    int DurationSeconds,
    int TotalRequests,
    int SuccessfulRequests,
    double SuccessRatePercent,
    double RequestsPerSecond,
    double AvgLatencyMs,
    double P50LatencyMs,
    double P95LatencyMs,
    double P99LatencyMs,
    double MaxLatencyMs,
    string? Message = null);
