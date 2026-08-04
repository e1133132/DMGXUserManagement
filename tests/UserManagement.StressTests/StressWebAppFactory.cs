using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using UserManagement.Infrastructure.Data;

namespace UserManagement.StressTests;

public class StressWebAppFactory : WebApplicationFactory<Program>
{
    private SqliteConnection? _keepAliveConnection;

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");

        builder.ConfigureServices(services =>
        {
            var descriptor = services.SingleOrDefault(d => d.ServiceType == typeof(DbContextOptions<AppDbContext>));
            if (descriptor is not null)
            {
                services.Remove(descriptor);
            }

            // Keep one connection open so the shared in-memory DB stays alive,
            // but let each request open its own connection (thread-safe under load).
            var dbName = $"UserManagementStressTests-{Guid.NewGuid():N}";
            var connectionString = $"Data Source=file:{dbName}?mode=memory&cache=shared";
            _keepAliveConnection = new SqliteConnection(connectionString);
            _keepAliveConnection.Open();

            services.AddDbContext<AppDbContext>(options =>
                options.UseSqlite(connectionString));
        });
    }

    protected override void ConfigureClient(HttpClient client)
    {
        using var scope = Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        db.Database.EnsureCreated();
        base.ConfigureClient(client);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            try
            {
                _keepAliveConnection?.Dispose();
            }
            catch
            {
                // Ignore dispose races during test teardown.
            }

            _keepAliveConnection = null;
        }

        base.Dispose(disposing);
    }
}
