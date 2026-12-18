<h1 align="center">JumpServer Helm Chart</h1>

<p align="center">
  <strong>English</strong> · <a href="./README.zh-hans.md">简体中文</a> · <a href="./README.zh-hant.md">繁體中文</a>
</p>

[JumpServer](https://www.jumpserver.org/) is the world's first fully open-source bastion host (PAM) and a 4A-compliant operations security audit system, licensed under GPL-3.0.

This chart deploys JumpServer on Kubernetes. The database, Redis, and persistent storage must be prepared in advance; the chart does not deploy them.

## Components

| Component | Description | Deployed by default | Default ports | Default persistence |
| --- | --- | --- | --- | --- |
| `core` | Core service: API, authentication, authorization, auditing and async tasks (celery) | Yes | `web: 8080` | 100Gi |
| `koko` | General-purpose protocol connector and proxy, with built-in guacd for graphical sessions | Yes | `web: 5000`, `ssh: 2222`, `proxy: 5001`, `kael: 8083` | 10Gi + 10Gi (Kael) |
| `ansibleExecutor` | Ansible | `ansibleExecutor.enabled` | `ssh: 2222` | 1Gi |
| `web` | Web gateway and static assets (nginx); Ingress targets this service | Yes | `web: 80` | 1Gi |
| `razor` | Enterprise RDP protocol proxy | Requires `xpack.enabled` + `razor.enabled` | `web: 8084`, `rdp: 3389`, `magnus: 5525`, `vnc: 15900` | 50Gi + 2 × 10Gi |
| `video` | Enterprise session recording transcoder | Requires `xpack.enabled` + `video.enabled` | `web: 9000` | 50Gi |
| `jdmc` | License service | `xpack.enabled` + `core.enabled` | `https: 9898` | 1Gi |
| `xrdp` | Enterprise XRDP component | Requires `xpack.enabled` + `xrdp.enabled` | `rdp: 3390` | 50Gi |

About editions:

- `xpack.enabled=false` (default): deploys `core`, `koko`, `ansibleExecutor`, and `web`.
- `xpack.enabled=true`: uses `-ee` images and deploys the enterprise components; a valid enterprise license is required.
- `razor.enabled=true`, `video.enabled=true`, `xrdp.enabled=false`
- Since v5, graphical sessions are handled by Koko and standalone Lion is no longer deployed.

### Upgrading bundled services

Core runs Web and Celery together with `start all`. Size Core for both workloads and drain outstanding jobs before upgrading. Move settings from Celery into Core after review. Do not copy a privileged worker security context to Core. Koko serves `/koko/chen/` and `/koko/lion/`. The `koko.kaelEnabled` switch controls Kael and its `/kael/` proxy. Razor now hosts Magnus and NEC. Update clients to use the Razor Service on ports 5525 and 15900. Existing Magnus and NEC claims retain their names. Back up any custom claims and move overrides to `razor.magnusPersistence` and `razor.necPersistence`. Old persistence settings take precedence while present. Standalone Chen and FaceLive data is not migrated automatically.

The internal Ansible executor uses a retained PVC for its identity. Protect this volume and use a filesystem supporting POSIX permissions. The Core container mounts only the read-only client directory. A NetworkPolicy limits inbound connections to Core when supported by the CNI. Set `ansibleExecutor.enabled=false` for an external executor and configure its endpoint and client mount under Core. This switch does not change the execution backend saved in JumpServer.

For offline installations, import matching images on each eligible node. Set `global.imageTag` without an edition suffix and use `global.imagePullPolicy=Never`. The executor uses the base tag. The single-node example disables Ingress and requires separate database, Redis and Core settings.

```bash
helm template jms ./charts/jumpserver -f site.yaml -f examples/rc13-k3s.yaml
```

## Prerequisites

- Kubernetes 1.20+
- Helm 3.0+
- PostgreSQL (default) or MySQL, reachable from the cluster
- Redis, or Redis Sentinel
- A `ReadWriteMany` capable StorageClass, or the cluster default one
- An Ingress controller or LoadBalancer for exposing the web and SSH services in production

## Installation

```bash
helm repo add jumpserver https://jumpserver.github.io/helm-charts
helm repo update
helm search repo jumpserver
```

Download the default values file and adjust it:

```bash
wget https://raw.githubusercontent.com/jumpserver/helm-charts/main/charts/jumpserver/values.yaml
```

The following values must be configured, otherwise installation fails or the services will not work:

| Value | Description | Default |
| --- | --- | --- |
| `core.config.secretKey` | Encryption key; required. Use a random string in production and keep it safe | `""` (required) |
| `core.config.bootstrapToken` | Pre-shared token for component registration; required | `""` (required) |
| `externalDatabase.host` | Database host | `localhost` |
| `externalDatabase.password` | Database password | `""` |
| `externalDatabase.database` | Database name | `jumpserver` |
| `externalRedis.host` | Redis host (when not using Sentinel) | `localhost` |
| `global.storageClass` | An RWX StorageClass available in the cluster; empty uses the cluster default StorageClass | `""` |

Install:

```bash
helm upgrade --install jms-k8s jumpserver/jumpserver \
  --namespace jumpserver --create-namespace \
  -f values.yaml
```

Check the status:

```bash
kubectl -n jumpserver get pods
```

## Access

### Ingress

Ingress is enabled by default and forwards traffic to the `web` service. Set `ingress.hosts` to your domain:

```yaml
ingress:
  enabled: true
  hosts:
    - jms.example.com
```

To enable TLS, configure `ingress.tls`:

```yaml
ingress:
  tls:
    - secretName: jms-tls
      hosts:
        - jms.example.com
```

### Port forwarding

Without Ingress, port-forward the services temporarily:

```bash
# Web
kubectl -n jumpserver port-forward svc/jms-k8s-jumpserver-jms-web 8080:80

# SSH (Koko)
kubectl -n jumpserver port-forward svc/jms-k8s-jumpserver-jms-koko 2222:2222
```

> Service names combine the release name and the chart name. The examples above assume the release name `jms-k8s`; confirm the actual names with `kubectl -n jumpserver get svc`.

The initial administrator account is `admin`. Change its password after the first login.

### About NodePort

Kubernetes allocates NodePorts by default. To pin a port, set a value such as `koko.service.ssh.nodePort=30222`.

## Parameters

### Global parameters

| Value | Description | Default |
| --- | --- | --- |
| `nameOverride` | Overrides the chart name | `""` |
| `fullnameOverride` | Overrides the full resource name | `""` |
| `global.imageRegistry` | Image registry; overrides each component's `image.registry` | `docker.io` |
| `global.imageOwner` | Image registry namespace | `jumpserver` |
| `global.imagePullSecrets` | Image pull secrets for a private registry | `[]` |
| `global.storageClass` | Global StorageClass; used by components that do not set their own `persistence.storageClassName`. Empty uses the cluster default StorageClass | `""` |

### Database

| Value | Description | Default |
| --- | --- | --- |
| `externalDatabase.engine` | Database type: `postgresql` or `mysql` | `postgresql` |
| `externalDatabase.host` | Database host | `localhost` |
| `externalDatabase.port` | Database port | `5432` |
| `externalDatabase.user` | Database user | `postgres` |
| `externalDatabase.password` | Database password | `""` |
| `externalDatabase.database` | Database name | `jumpserver` |

> When using MySQL, also change `externalDatabase.port` to `3306`.

### Redis and Sentinel

| Value | Description | Default |
| --- | --- | --- |
| `externalRedis.host` | Redis host | `localhost` |
| `externalRedis.port` | Redis port | `6379` |
| `externalRedis.password` | Redis password | `""` |
| `externalSentinel.hosts` | Sentinel host pool, in the form `mymaster/host1:26379,host2:26379` | empty |
| `externalSentinel.password` | Sentinel authentication password | empty |
| `externalSentinel.socketTimeout` | Sentinel timeout in seconds | `5` |

> When `externalSentinel.hosts` is set, Sentinel takes precedence and `externalRedis` is ignored.
>
> The Sentinel password and the Redis password are configured separately.

### Ingress

| Value | Description | Default |
| --- | --- | --- |
| `ingress.enabled` | Whether to create an Ingress | `true` |
| `ingress.className` | IngressClass name; commented out by default, so the cluster uses its default IngressClass | `nil` |
| `ingress.annotations` | Ingress annotations; body size and WebSocket settings are preconfigured for nginx | see `values.yaml` |
| `ingress.hosts` | Access domains | `["test.jumpserver.org"]` |
| `ingress.tls` | TLS configuration | `[]` |

> The Ingress backend is the `web` service, so keep `web.enabled=true`.

### ServiceAccount

**Single-node EE licensing** requires a matching JDMC image with `init-hardware`, readable node DMI identifiers and [recursive read-only mounts](https://kubernetes.io/docs/concepts/storage/volumes/#recursive-read-only-mounts) (Kubernetes 1.30+, stable in 1.33, Linux 5.12+ and a compatible runtime). The `jdmc-node-identity` init container runs as root and mounts the host's `/` recursively read-only at `/host`. This exposes sensitive files to the init image. Use only a trusted image and check your admission policies. The non-root server receives the fingerprint through a read-only memory volume. A hardware change or rescheduling to a different node can require a new license. Older machine codes are incompatible.

With `xpack.enabled=true`, deploy matching V5 images. The shared `jdmc` image starts the license server by default. The host installer extracts `/dist` separately. One license-only JDMC serves the original HTTPS/SSO flow on port 9898. Only its ServiceAccount can get the release Namespace for machine identity. Core resolves `jdmc.host.internal` in an init container. The installer needs ClusterRole and ClusterRoleBinding creation rights. Override `xpack.licenseImage` or `xpack.licenseExistingClaim` as needed. A dedicated 1 GiB PVC is retained on uninstall. Helm reuses the generated Secret on upgrade via lookup. Offline renders and GitOps should set `xpack.licenseExistingSecret` (keys: `callback-ca.crt`, `tls.crt`, `tls.key`, `session-secret`, `enrollment-secret`, `node-name`, `port`; certificate SAN `jdmc.host.internal`, port 9898).

| Value | Description | Default |
| --- | --- | --- |
| `serviceAccount.create` | Whether to create a ServiceAccount | `false` |
| `serviceAccount.name` | ServiceAccount name to use | `""` |

### Common component parameters

The following parameters apply to most components. Replace `<component>` with the component name; exceptions are noted per row.

| Value | Description | Default |
| --- | --- | --- |
| `<component>.enabled` | Deploy component | `true` (XRDP `false`) |
| `<component>.replicaCount` | Number of replicas | `1` |
| `<component>.labels` | Additional resource labels | see `values.yaml` |
| `<component>.image.registry` | Image registry; overridden by `global.imageRegistry` (`docker.io` by default) | see `values.yaml` |
| `<component>.image.pullPolicy` | Image pull policy | `IfNotPresent` |
| `<component>.config.log.level` | Log level (`web` has no `config` block) | `ERROR` |
| `<component>.env` | Additional environment variables as a `KEY: value` map | see `values.yaml` |
| `<component>.service.type` | Service type: `ClusterIP`, `LoadBalancer`, or `NodePort` | `ClusterIP` |
| `<component>.service.<port>` | Component ports; see the components table above | see `values.yaml` |
| `<component>.persistence.storageClassName` | StorageClass for persistence. Empty uses the cluster default StorageClass | `""` |
| `<component>.persistence.accessModes` | Access modes | `ReadWriteMany` |
| `<component>.persistence.size` | Storage size | see the components table above |
| `<component>.persistence.existingClaim` | Use an existing PVC; no PVC is created when set | `""` |
| `<component>.persistence.subPath` | Sub-path within the volume | `""` |
| `<component>.persistence.annotations` | PVC annotations; the PVC is retained by default | `helm.sh/resource-policy: keep` |
| `<component>.persistence.finalizers` | PVC finalizers | `kubernetes.io/pvc-protection` |
| `<component>.resources` | CPU/memory requests and limits | `{}` |
| `<component>.podSecurityContext` | Pod security context | `{}` |
| `<component>.securityContext` | Container security context; `koko` enables `privileged` by default | see `values.yaml` |
| `<component>.livenessProbe` | Liveness probe | see `values.yaml` |
| `core.minReadySeconds` | Seconds Core must stay ready before it counts as available | `5` |
| `core.preStopDelaySeconds` | Seconds Core keeps serving during termination for endpoint updates. Set to 0 to disable. | `5` |
| `core.startupProbe` | Core startup probe, up to 5 minutes by default | see `values.yaml` |
| `<component>.readinessProbe` | Readiness probe for Core, Web and Chen. Web checks Core when enabled and falls back to its local endpoint when Core is disabled. | see `values.yaml` |
| `<component>.nodeSelector` | Node selector | `{}` |
| `<component>.tolerations` | Tolerations | `[]` |
| `<component>.affinity` | Affinity rules | `{}` |
| `<component>.volumeMounts` | Additional volumeMounts | `[]` |
| `<component>.volumes` | Additional volumes | `[]` |

Environment variables use map format:

```yaml
core:
  env:
    DOMAINS: "jms.example.com"
    SESSION_EXPIRE_AT_BROWSER_CLOSE: true
```

### Component-specific parameters

`core`:

| Value | Description | Default |
| --- | --- | --- |
| `core.config.secretKey` | Encryption key; required | `""` |
| `core.config.bootstrapToken` | Pre-shared token; required | `""` |
| `core.config.debug` | Enable debug mode | `false` |
| `core.config.domains` | Extra trusted domains appended to the Ingress hosts when rendering `DOMAINS` | `[]` |
| `core.config.log.level` | Log level | `ERROR` |

`koko`:

| Value | Description | Default |
| --- | --- | --- |
| `koko.service.web.port` | Koko web/graphical session port | `5000` |
| `koko.service.ssh.port` | Koko SSH port | `2222` |
| `koko.persistence.size` | Koko data volume size | `10Gi` |

Graphical sessions are accessed through `/koko/lion/` using `koko.service.web.port` and the Koko data volume. guacd runs inside the Koko container and does not need to be deployed separately.

`web`:

| Value | Description | Default |
| --- | --- | --- |
| `web.env.CLIENT_MAX_BODY_SIZE` | nginx client request body size limit | `4096m` |
| `web.env.USE_LB` | Whether the service sits behind a load balancer; `1` uses `$remote_addr` as the client IP | `0` |
| `web.persistence.size` | Web log volume size | `1Gi` |

> `web` mounts the `core` data volume (`core.persistence`), so keep `core.enabled=true`.


## Upgrading from standalone Lion

Since v5, graphical sessions are handled by Koko and standalone Lion is no longer deployed. Use a Koko image that includes graphical sessions and guacd, and keep its version aligned with Core and Web. Graphical sessions are accessed through `/koko/lion/` using `koko.service.web.port` and the Koko data volume. guacd runs inside the Koko container and does not need to be deployed separately.

When upgrading from standalone Lion:

- Move the graphical session settings that must be preserved from `lion.env` to `koko.env`, for example `JUMPSERVER_ENABLE_FONT_SMOOTHING`. Replicas, resources, and persistence are now configured under `koko`; adjust them for the combined workload.
- `lion.*` values no longer take effect. Disabling `koko.enabled` disables both terminal and graphical sessions.
- New graphical session recordings and files are written to the Koko data volume. Old Lion PVCs carry `helm.sh/resource-policy: keep` by default and are retained after the upgrade, but they are not mounted or migrated to Koko automatically. Handle unuploaded recordings and files that must be kept before upgrading.

## Example

`values.yaml`:

```yaml
global:
  storageClass: ""

core:
  config:
    secretKey: "REPLACE_WITH_RANDOM_STRING"
    bootstrapToken: "REPLACE_WITH_RANDOM_STRING"

externalDatabase:
  engine: postgresql
  host: jms-postgresql
  port: 5432
  user: jumpserver
  password: "REPLACE_WITH_DB_PASSWORD"
  database: jumpserver

externalRedis:
  host: jms-redis
  port: 6379
  password: "REPLACE_WITH_REDIS_PASSWORD"

ingress:
  enabled: true
  hosts:
    - jms.example.com
```

Install:

```bash
helm upgrade --install jms-k8s jumpserver/jumpserver \
  --namespace jumpserver --create-namespace \
  -f values.yaml
```

You can also override values with `--set`:

```bash
helm upgrade --install jms-k8s jumpserver/jumpserver \
  --namespace jumpserver --create-namespace \
  --set core.config.secretKey="REPLACE_WITH_RANDOM_STRING" \
  --set core.config.bootstrapToken="REPLACE_WITH_RANDOM_STRING" \
  --set externalDatabase.engine=postgresql \
  --set externalDatabase.host=jms-postgresql \
  --set externalDatabase.port=5432 \
  --set externalDatabase.user=jumpserver \
  --set externalDatabase.password="REPLACE_WITH_DB_PASSWORD" \
  --set externalDatabase.database=jumpserver \
  --set externalRedis.host=jms-redis \
  --set externalRedis.port=6379 \
  --set externalRedis.password="REPLACE_WITH_REDIS_PASSWORD" \
  --set ingress.enabled=true \
  --set 'ingress.hosts[0]=jms.example.com'
```

## Uninstall

```bash
helm uninstall jms-k8s -n jumpserver
```

PVCs carry `helm.sh/resource-policy: keep` by default and are retained after uninstalling. Once the data is no longer needed, delete them manually:

```bash
kubectl -n jumpserver get pvc
kubectl -n jumpserver delete pvc <pvc-name>
```

## Credits

The initial code was contributed by [xiaomaimuchanyiyiba](https://github.com/xiaomaimuchanyiyiba). Original repository: [xiaomaimuchanyiyiba/jumpserver](https://github.com/xiaomaimuchanyiyiba/jumpserver).
