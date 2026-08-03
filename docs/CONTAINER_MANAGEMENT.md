# Container Management

This project can be packaged and operated as a Docker container. The commands below map directly to the container management evidence usually expected in a DevOps submission.

## Building and Saving Images

Build the API image:

```bash
docker build -t dmgx-user-management:local .
```

Save the image as a portable archive:

```bash
mkdir -p artifacts
docker save dmgx-user-management:local -o artifacts/dmgx-user-management.tar
```

Optional verification:

```bash
docker images dmgx-user-management
ls -lh artifacts/dmgx-user-management.tar
```

## Image Security

Scan the built image with Trivy:

```bash
trivy image --severity HIGH,CRITICAL dmgx-user-management:local
```

Generate machine-readable and human-readable scan evidence:

```bash
mkdir -p SecurityResults/container
trivy image --format table --output SecurityResults/container/trivy-report.txt dmgx-user-management:local
trivy image --format sarif --output SecurityResults/container/trivy-report.sarif dmgx-user-management:local
```

## Interact and Inspect Containers

Start the container with Docker Compose:

```bash
docker compose up -d --build
```

Check that the API is healthy:

```bash
curl http://localhost:8080/health
```

Inspect the running container:

```bash
docker ps
docker inspect dmgx-user-management-api
docker exec -it dmgx-user-management-api /bin/sh
```

Stop and remove the container:

```bash
docker compose down
```

Remove the container and its SQLite data volume:

```bash
docker compose down -v
```

## Container Logs

View container logs:

```bash
docker logs dmgx-user-management-api
docker logs -f dmgx-user-management-api
```

With Docker Compose:

```bash
docker compose logs api
docker compose logs -f api
```
