using System.Diagnostics;
using System.Net.Http.Json;
using UserManagement.Core.DTOs;
using UserManagement.LoadTests.Reporting;

namespace UserManagement.LoadTests;

public class ApiLoadTests : IClassFixture<LoadTestHost>
{
    private readonly LoadTestHost _host;
    private readonly LoadReportCollector _reports;

    public ApiLoadTests(LoadTestHost host)
    {
        _host = host;
        _reports = host.Reports;
    }

    [Fact]
    public async Task HealthEndpoint_SustainedLoad_MeetsLatencyAndThroughput()
    {
        const int workers = 10;
        const int durationSeconds = 8;
        const double minSuccessRate = 99.0;
        const double maxP95Ms = 2000;
        const double minRps = 20;

        using var client = _host.Factory.CreateClient();
        var result = await RunLoadAsync(
            scenario: nameof(HealthEndpoint_SustainedLoad_MeetsLatencyAndThroughput),
            workers: workers,
            durationSeconds: durationSeconds,
            sendRequest: ct => client.GetAsync("/health", ct));

        try
        {
            Assert.True(result.SuccessRatePercent >= minSuccessRate,
                $"Success rate {result.SuccessRatePercent:F1}% below {minSuccessRate}%");
            Assert.True(result.P95LatencyMs <= maxP95Ms,
                $"p95 latency {result.P95LatencyMs:F1}ms above {maxP95Ms}ms");
            Assert.True(result.RequestsPerSecond >= minRps,
                $"RPS {result.RequestsPerSecond:F1} below {minRps}");

            _reports.Add(result with { Passed = true });
        }
        catch (Exception ex)
        {
            _reports.Add(result with { Passed = false, Message = ex.Message });
            throw;
        }
    }

    [Fact]
    public async Task UsersApi_SustainedReadLoad_MeetsSuccessThreshold()
    {
        const int workers = 4;
        const int durationSeconds = 8;
        const double minSuccessRate = 90.0;
        const double maxP95Ms = 3000;

        using var client = _host.Factory.CreateClient();

        for (var i = 0; i < 10; i++)
        {
            var response = await client.PostAsJsonAsync(
                "/api/users",
                new CreateUserRequest($"seed{i}-{Guid.NewGuid():N}@load.test", $"Seed {i}"));
            response.EnsureSuccessStatusCode();
        }

        var result = await RunLoadAsync(
            scenario: nameof(UsersApi_SustainedReadLoad_MeetsSuccessThreshold),
            workers: workers,
            durationSeconds: durationSeconds,
            sendRequest: ct => client.GetAsync("/api/users", ct));

        try
        {
            Assert.True(result.SuccessRatePercent >= minSuccessRate,
                $"Success rate {result.SuccessRatePercent:F1}% below {minSuccessRate}% (errors={result.ErrorCount})");
            Assert.True(result.P95LatencyMs <= maxP95Ms,
                $"p95 latency {result.P95LatencyMs:F1}ms above {maxP95Ms}ms");
            Assert.True(result.TotalRequests > 0, "Expected at least one request");

            _reports.Add(result with { Passed = true });
        }
        catch (Exception ex)
        {
            _reports.Add(result with { Passed = false, Message = ex.Message });
            throw;
        }
    }

    private static async Task<LoadScenarioResult> RunLoadAsync(
        string scenario,
        int workers,
        int durationSeconds,
        Func<CancellationToken, Task<HttpResponseMessage>> sendRequest)
    {
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(durationSeconds));
        var latencies = new List<double>();
        var successes = 0;
        var total = 0;
        var errors = 0;
        var sync = new object();
        var sw = Stopwatch.StartNew();

        var tasks = Enumerable.Range(0, workers).Select(async _ =>
        {
            while (!cts.IsCancellationRequested)
            {
                var requestSw = Stopwatch.StartNew();
                HttpResponseMessage? response = null;
                try
                {
                    response = await sendRequest(cts.Token);
                    requestSw.Stop();
                    var ok = response.IsSuccessStatusCode
                        || response.StatusCode == System.Net.HttpStatusCode.Conflict;

                    lock (sync)
                    {
                        total++;
                        if (ok)
                        {
                            successes++;
                        }
                        else
                        {
                            errors++;
                        }

                        latencies.Add(requestSw.Elapsed.TotalMilliseconds);
                    }
                }
                catch (OperationCanceledException) when (cts.IsCancellationRequested)
                {
                    // End of load window — do not count as a failed request.
                    break;
                }
                catch
                {
                    requestSw.Stop();
                    lock (sync)
                    {
                        total++;
                        errors++;
                        latencies.Add(requestSw.Elapsed.TotalMilliseconds);
                    }
                }
                finally
                {
                    response?.Dispose();
                }
            }
        });

        await Task.WhenAll(tasks);
        sw.Stop();

        double[] sorted;
        lock (sync)
        {
            sorted = latencies.OrderBy(x => x).ToArray();
        }

        var elapsedSeconds = Math.Max(sw.Elapsed.TotalSeconds, 0.001);
        var successRate = total == 0 ? 0 : successes * 100.0 / total;

        return new LoadScenarioResult(
            Scenario: scenario,
            Passed: false,
            Workers: workers,
            DurationSeconds: durationSeconds,
            TotalRequests: total,
            SuccessfulRequests: successes,
            SuccessRatePercent: successRate,
            RequestsPerSecond: total / elapsedSeconds,
            AvgLatencyMs: sorted.Length == 0 ? 0 : sorted.Average(),
            P50LatencyMs: Percentile(sorted, 0.50),
            P95LatencyMs: Percentile(sorted, 0.95),
            P99LatencyMs: Percentile(sorted, 0.99),
            MaxLatencyMs: sorted.Length == 0 ? 0 : sorted[^1],
            ErrorCount: errors);
    }

    private static double Percentile(IReadOnlyList<double> sortedAscending, double percentile)
    {
        if (sortedAscending.Count == 0)
        {
            return 0;
        }

        var index = (int)Math.Ceiling(percentile * sortedAscending.Count) - 1;
        index = Math.Clamp(index, 0, sortedAscending.Count - 1);
        return sortedAscending[index];
    }
}
