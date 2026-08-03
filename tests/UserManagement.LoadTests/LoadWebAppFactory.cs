using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using UserManagement.Infrastructure.Data;

namespace UserManagement.LoadTests;

public class LoadWebAppFactory : WebApplicationFactory<Program>
{
    private SqliteConnection? _connection;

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

            // Unique shared-cache DB per factory instance avoids cross-run collisions.
            var dbName = $"UserManagementLoadTests-{Guid.NewGuid():N}";
            _connection = new SqliteConnection($"Data Source=file:{dbName}?mode=memory&cache=shared");
            _connection.Open();

            services.AddDbContext<AppDbContext>(options =>
                options.UseSqlite(_connection));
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
                _connection?.Dispose();
            }
            catch
            {
                // Ignore dispose races during test teardown.
            }

            _connection = null;
        }

        base.Dispose(disposing);
    }
}
