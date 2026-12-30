# Other Ways to Run awsemu

awsemu is built around the [AWS Emulator](https://github.com/aws/aws-emulator), but it's not limited to Docker. This guide covers the alternative ways to run the emulator and awsemu.

## Podman

awsemu works with [Podman](https://podman.io/) as a drop-in replacement for Docker. Podman is daemonless and rootless, which makes it a good fit for CI and shared environments.

```bash
# Build the emulator image with Podman
podman build -t aws-emulator -f Dockerfile .

# Run the emulator with Podman
podman run -p 9297:9297 aws-emulator

# Point awsemu at it
export AWSEMU_BINARY=/path/to/aws-emulator
export AWS_ENDPOINT_URL=http://127.0.0.1:9297
awsemu start --native --port 9297
```

Or use `awsemu image build` with Podman:

```bash
DOCKER_HOST=unix:///run/user/1000/podman/podman.sock awsemu image build --tag aws-emulator
```

## Remote Emulator

You can run the emulator on one machine and connect to it from another. This is useful for shared development environments or CI.

### On the emulator machine

```bash
# Start the emulator on all interfaces
awsemu start --docker --host 0.0.0.0 --port 9297
```

### On the client machine

```bash
# Point awsemu at the remote emulator
awsemu --port 9297 --endpoint-url http://remote-host:9297 status
awsemu --port 9297 --endpoint-url http://remote-host:9297 s3 ls
```

Or set the environment variables:

```bash
export AWS_ENDPOINT_URL=http://remote-host:9297
export AWSEMU_PORT=9297
awsemu s3 ls
```

**Note:** The emulator's certificate is valid for `127.0.0.1` and `localhost`. For remote access, you'll need to either:
- Use `--no-auth` and skip certificate verification, or
- Add the emulator's CA to your trust store, or
- Use `NO_PROXY` and `AWS_CA_BUNDLE` appropriately.

## Helm Chart

For Kubernetes, awsemu provides a Helm chart to run the emulator as a Deployment.

```bash
# Add the Helm repo
helm repo add awsemu https://charts.awsemu.io
helm repo update

# Install
helm install aws-emulator awsemu/aws-emulator \
  --set emulator.version=1.0.1024 \
  --set service.port=9297 \
  --set persistence.enabled=true
```

The chart includes:
- A Deployment running the emulator
- A Service exposing port 9297
- An optional PersistentVolumeClaim for state (note: the emulator is in-memory, so persistence is for seeds and snapshots only)
- A ServiceAccount with minimal RBAC

```bash
# Port-forward for local access
kubectl port-forward service/aws-emulator 9297:9297

# Use awsemu locally
awsemu --port 9297 s3 ls
```

## kind (Kubernetes IN Docker)

For local Kubernetes development with [kind](https://kind.sigs.k8s.io/):

```bash
# Create a kind cluster
kind create cluster --name awsemu

# Build and load the emulator image
awsemu image build --tag aws-emulator:local
kind load docker-image aws-emulator:local --name awsemu

# Apply the Helm chart or Kubernetes manifests
helm install aws-emulator awsemu/aws-emulator \
  --set image.tag=local \
  --set image.pullPolicy=Never

# Port-forward
kubectl port-forward service/aws-emulator 9297:9297

# Use awsemu
awsemu --port 9297 s3 ls
```

### kind with multiple regions

The emulator supports one region per instance. Run multiple instances for multi-region testing:

```yaml
# awsemu-multi-region.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: aws-emulator-us-east-1
spec:
  replicas: 1
  selector:
    matchLabels:
      app: aws-emulator-us-east-1
  template:
    metadata:
      labels:
        app: aws-emulator-us-east-1
    spec:
      containers:
      - name: emulator
        image: aws-emulator:local
        args: ["--region", "us-east-1", "--port", "9297"]
        ports:
        - containerPort: 9297
---
apiVersion: v1
kind: Service
metadata:
  name: aws-emulator-us-east-1
spec:
  selector:
    app: aws-emulator-us-east-1
  ports:
  - port: 9297
    targetPort: 9297
```

## Choosing a Mode

| Mode | Best For |
|------|----------|
| `awsemu start --native` | Local development on Linux/macOS/Windows with the emulator binary |
| `awsemu start --docker` | CI/CD, consistent environments, no binary installation |
| Podman | Rootless containers, shared hosts, CI without Docker daemon |
| Remote emulator | Shared dev environments, team access to a central emulator |
| Helm / kind | Kubernetes, GitOps, multi-region testing |

## Environment Variables

| Variable | Purpose |
|----------|---------|
| `AWSEMU_PORT` | Port of the emulator instance |
| `AWS_ENDPOINT_URL` | Point SDKs/CLI at the emulator |
| `AWSEMU_BINARY` | Path to the `aws-emulator` binary |
| `AWSEMU_PLAIN=1` | Plain text output (no colors) |
| `NO_COLOR` | Disable ANSI colors |
| `AWS_CA_BUNDLE` | Custom CA bundle for the emulator's certificate |
| `AWS_CONFIG_FILE` | Alternate AWS config file |