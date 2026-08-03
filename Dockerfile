# syntax=docker/dockerfile:1

FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src

COPY nuget.config Directory.Build.props ./
COPY src/UserManagement.Api/UserManagement.Api.csproj src/UserManagement.Api/
COPY src/UserManagement.Core/UserManagement.Core.csproj src/UserManagement.Core/
COPY src/UserManagement.Infrastructure/UserManagement.Infrastructure.csproj src/UserManagement.Infrastructure/

RUN dotnet restore src/UserManagement.Api/UserManagement.Api.csproj

COPY src/ src/
RUN dotnet publish src/UserManagement.Api/UserManagement.Api.csproj \
    --configuration Release \
    --output /app/publish \
    --no-restore \
    /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:8.0 AS runtime
WORKDIR /app

ENV ASPNETCORE_ENVIRONMENT=Production
ENV ASPNETCORE_URLS=http://+:8080

COPY --from=build /app/publish .

RUN mkdir -p /app/data /app/logs && chown -R app:app /app
USER app

EXPOSE 8080
ENTRYPOINT ["dotnet", "UserManagement.Api.dll"]
