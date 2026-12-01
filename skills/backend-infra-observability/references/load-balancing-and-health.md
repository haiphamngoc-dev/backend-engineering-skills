# Load Balancing, Health Probes & Graceful Shutdown — Reference

Load when configuring load balancers, Kubernetes probes, or deployment shutdowns.

## 1. L4 vs L7 Load Balancing

| Aspect | L4 (NLB, HAProxy TCP, IPVS) | L7 (ALB, Nginx, Envoy, Kong) |
| --- | --- | --- |
| Operates on | IP + TCP/UDP port | HTTP headers, path, method, cookies, gRPC |
| Balances per | Connection | Request / stream |
| TLS termination | Passthrough (or TLS at NLB) | Terminated at LB (can re-encrypt to backend) |
| Latency / throughput | Ultra-low overhead, millions of conns | Slight HTTP parsing overhead |
| gRPC / HTTP2 pitfall | **Skews heavily** (1 conn = many streams) | **Use L7** (HTTP/2-aware) or client-side LB |

## 2. Routing Algorithms

| Algorithm | Best for | Watch out for |
| --- | --- | --- |
| Round Robin | Uniform request cost, uniform nodes | Piles up on slow nodes when cost varies |
| Least Connections | Varying request duration | Multiple LBs can herd onto the same "least" node |
| Power of Two Choices (P2C) | Multi-LB fleets, varying latency | Default in Envoy; avoids herding |
| Consistent Hashing | Local cache affinity (key = tenant/user) | Hot keys still overload one node (use virtual nodes) |

## 3. Kubernetes Probes & Graceful Shutdown

```yaml
# Example deployment spec alignment
spec:
  terminationGracePeriodSeconds: 45
  containers:
    - name: api
      ports:
        - containerPort: 8080
      startupProbe:
        httpGet: { path: /health/live, port: 8080 }
        failureThreshold: 30
        periodSeconds: 2            # up to 60s to boot
      livenessProbe:
        httpGet: { path: /health/live, port: 8080 }
        periodSeconds: 10
        timeoutSeconds: 2
        failureThreshold: 3         # NEVER check DB/Redis here
      readinessProbe:
        httpGet: { path: /health/ready, port: 8080 }
        periodSeconds: 5
        timeoutSeconds: 2
        failureThreshold: 2
      lifecycle:
        preStop:
          exec:
            command: ["sh", "-c", "sleep 5"]   # wait for kube-proxy/LB endpoint removal
```

**Shutdown sequence inside the app:**

```text
1. Receive SIGTERM
2. Set ready = false (so /health/ready returns 503)
3. Wait drain delay (e.g. 5s, or rely on preStop sleep) so LB stops sending new traffic
4. Stop accepting new connections / HTTP server.Shutdown(ctx) with deadline (e.g. 25s)
5. Wait for in-flight HTTP requests and queue workers to finish
6. Flush OTel spans/metrics and async log buffers
7. Close DB connection pools and broker connections
8. Exit 0
```

## 4. Trusted Proxy Headers

- Strip or overwrite `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Real-IP` at the edge LB so
  clients cannot spoof their IP.
- Configure the app framework's `trusted_proxies` to match only the internal LB CIDR.
