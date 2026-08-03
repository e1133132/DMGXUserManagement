using UserManagement.LoadTests.Reporting;

namespace UserManagement.LoadTests;

public class LoadTestHost : IDisposable
{
    public LoadWebAppFactory Factory { get; } = new();
    public LoadReportCollector Reports { get; } = new();

    public void Dispose()
    {
        Reports.Dispose();
        Factory.Dispose();
    }
}
