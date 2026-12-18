<h1 align="center">JumpServer Helm Chart</h1>

<p align="center">
  <a href="./README.md">English</a> · <strong>简体中文</strong> · <a href="./README.zh-hant.md">繁體中文</a>
</p>

[JumpServer](https://www.jumpserver.org/) 是全球首款完全开源的堡垒机（PAM），是符合 4A 规范的运维安全审计系统，使用 GPL-3.0 开源协议。

本 Chart 用于在 Kubernetes 上部署 JumpServer。数据库、Redis 与持久化存储需要提前准备，Chart 不会自动部署。

## 组件

| 组件 | 说明 | 默认部署 | 默认端口 | 默认持久化 |
| --- | --- | --- | --- | --- |
| `core` | 核心服务：API、认证、授权、审计与异步任务（celery） | 是 | `web: 8080` | 100Gi |
| `koko` | 通用协议连接与代理组件，并内置 guacd 提供图形会话 | 是 | `web: 5000`、`ssh: 2222`, `proxy: 5001`, `kael: 8083` | 10Gi + 10Gi (Kael) |
| `ansibleExecutor` | Ansible | `ansibleExecutor.enabled` | `ssh: 2222` | 1Gi |
| `web` | Web 网关与静态资源（nginx），Ingress 指向该服务 | 是 | `web: 80` | 1Gi |
| `razor` | 企业版 RDP 协议代理 | 需 `xpack.enabled` + `razor.enabled` | `web: 8084`、`rdp: 3389`, `magnus: 5525`, `vnc: 15900` | 50Gi + 2 × 10Gi |
| `video` | 企业版会话录像转码 | 需 `xpack.enabled` + `video.enabled` | `web: 9000` | 50Gi |
| `jdmc` | 授权服务 | `xpack.enabled` + `core.enabled` | `https: 9898` | 1Gi |
| `xrdp` | 企业版 XRDP 组件 | 需 `xpack.enabled` + `xrdp.enabled` | `rdp: 3390` | 50Gi |

关于版本类型：

- `xpack.enabled=false`（默认）：部署 `core`、`koko`、`ansibleExecutor`、`web`。
- `xpack.enabled=true`：使用 `-ee` 镜像，并部署企业版组件，需要有效的企业版许可证。
- `razor.enabled=true`, `video.enabled=true`, `xrdp.enabled=false`
- 从 v5 起，图形会话已合并到 Koko，不再部署独立 Lion。

### 合并组件升级说明

Core 使用 `start all` 同时运行 Web 和 Celery。升级前请等待任务结束，按合并后的负载分配资源。核对后将 Celery 配置迁到 Core，避免把旧 Worker 的特权配置带给 Web。Koko 提供 `/koko/chen/` 和 `/koko/lion/`，`koko.kaelEnabled` 控制 Kael 和 `/kael/` 代理。Magnus 和 NEC 已并入 Razor，请将客户端调整为 Razor Service 的 5525 和 15900 端口。二者沿用原 PVC 名称。升级前备份自定义卷，将配置迁到 `razor.magnusPersistence` 和 `razor.necPersistence`。如保留旧的持久化配置，旧值优先。独立 Chen 和 FaceLive 卷中的数据不会自动迁移。

内置 Ansible 执行器使用保留的 PVC 保存身份文件。请保护该卷，并使用支持 POSIX 权限的存储。Core 只读挂载客户端目录。集群网络插件支持 NetworkPolicy 时，仅允许 Core 访问执行器。使用外部执行器时设置 `ansibleExecutor.enabled=false`，另在 Core 配置地址和客户端挂载。该开关不会改变 JumpServer 页面中保存的执行后端。

离线安装前，在每个候选节点导入镜像。`global.imageTag` 填不含版本类型后缀的标签，执行器直接使用此标签。设置 `global.imagePullPolicy=Never` 可禁止拉取。单节点示例关闭了 Ingress，数据库、Redis 和 Core 参数需另外提供。

```bash
helm template jms ./charts/jumpserver -f site.yaml -f examples/rc13-k3s.yaml
```

## 环境要求

- Kubernetes 1.20+
- Helm 3.0+
- PostgreSQL（默认）或 MySQL，需可被集群访问
- Redis，或 Redis Sentinel
- 支持 `ReadWriteMany` 的 StorageClass，未指定时使用集群默认 StorageClass
- 生产环境建议使用 Ingress Controller 或 LoadBalancer 暴露 Web 与 SSH 服务

## 安装

```bash
helm repo add jumpserver https://jumpserver.github.io/helm-charts
helm repo update
helm search repo jumpserver
```

下载默认参数文件并按需修改：

```bash
wget https://raw.githubusercontent.com/jumpserver/helm-charts/main/charts/jumpserver/values.yaml
```

至少需要设置以下参数，否则安装会失败或服务不可用：

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `core.config.secretKey` | 加密密钥，必须设置；生产环境请使用随机字符串并妥善保管 | `""`（必填） |
| `core.config.bootstrapToken` | 组件注册使用的预共享 Token，必须设置 | `""`（必填） |
| `externalDatabase.host` | 数据库地址 | `localhost` |
| `externalDatabase.password` | 数据库密码 | `""` |
| `externalDatabase.database` | 数据库名称 | `jumpserver` |
| `externalRedis.host` | Redis 地址（未使用 Sentinel 时） | `localhost` |
| `global.storageClass` | 集群中可用的 RWX StorageClass；留空使用集群默认 StorageClass | `""` |

安装：

```bash
helm upgrade --install jms-k8s jumpserver/jumpserver \
  --namespace jumpserver --create-namespace \
  -f values.yaml
```

查看状态：

```bash
kubectl -n jumpserver get pods
```

## 访问

### Ingress

默认启用 Ingress，并将流量转发到 `web` 服务。将 `ingress.hosts` 修改为实际域名：

```yaml
ingress:
  enabled: true
  hosts:
    - jms.example.com
```

如需 TLS，配置 `ingress.tls`：

```yaml
ingress:
  tls:
    - secretName: jms-tls
      hosts:
        - jms.example.com
```

### 端口转发

未配置 Ingress 时，可以临时转发服务：

```bash
# Web
kubectl -n jumpserver port-forward svc/jms-k8s-jumpserver-jms-web 8080:80

# SSH（Koko）
kubectl -n jumpserver port-forward svc/jms-k8s-jumpserver-jms-koko 2222:2222
```

> Service 名称由 release 名和 Chart 名组成，以上示例基于 release 名 `jms-k8s`，请通过 `kubectl -n jumpserver get svc` 确认。

初始管理员账号为 `admin`，首次登录后请及时修改密码。

### 关于 NodePort

由 Kubernetes 自动分配 NodePort。需要固定端口时可以设置 `koko.service.ssh.nodePort=30222`.

## 参数

### 全局参数

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `nameOverride` | 覆盖 Chart 名称 | `""` |
| `fullnameOverride` | 覆盖资源全名 | `""` |
| `global.imageRegistry` | 镜像仓库地址，设置后覆盖各组件的 `image.registry` | `docker.io` |
| `global.imageOwner` | 镜像仓库命名空间 | `jumpserver` |
| `global.imagePullSecrets` | 私有仓库拉取凭据列表 | `[]` |
| `global.storageClass` | 全局 StorageClass，供未单独指定 `persistence.storageClassName` 的组件使用；留空使用集群默认 StorageClass | `""` |

### 数据库

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `externalDatabase.engine` | 数据库类型，支持 `postgresql`、`mysql` | `postgresql` |
| `externalDatabase.host` | 数据库地址 | `localhost` |
| `externalDatabase.port` | 数据库端口 | `5432` |
| `externalDatabase.user` | 数据库用户名 | `postgres` |
| `externalDatabase.password` | 数据库密码 | `""` |
| `externalDatabase.database` | 数据库名称 | `jumpserver` |

> 使用 MySQL 时，请同时将 `externalDatabase.port` 改为 `3306`。

### Redis 与 Sentinel

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `externalRedis.host` | Redis 地址 | `localhost` |
| `externalRedis.port` | Redis 端口 | `6379` |
| `externalRedis.password` | Redis 密码 | `""` |
| `externalSentinel.hosts` | Sentinel 地址池，格式为 `mymaster/host1:26379,host2:26379` | 空 |
| `externalSentinel.password` | Sentinel 认证密码 | 空 |
| `externalSentinel.socketTimeout` | Sentinel 超时时间（秒） | `5` |

> 配置 `externalSentinel.hosts` 后将优先使用 Sentinel，`externalRedis` 不再生效。
>
> Sentinel 密码与 Redis 密码需要分别配置。

### Ingress

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `ingress.enabled` | 是否启用 Ingress | `true` |
| `ingress.className` | IngressClass 名称；默认注释掉，由集群选择默认 IngressClass | `nil` |
| `ingress.annotations` | Ingress 注解，默认包含 nginx 的请求体大小与 WebSocket 配置 | 见 `values.yaml` |
| `ingress.hosts` | 访问域名列表 | `["test.jumpserver.org"]` |
| `ingress.tls` | TLS 配置 | `[]` |

> Ingress 的 backend 为 `web` 服务，因此需要保持 `web.enabled=true`。

### ServiceAccount

**单节点企业版授权**需要包含 `init-hardware` 的配套 JDMC 镜像、可读的节点 DMI 标识和[递归只读挂载](https://kubernetes.io/docs/concepts/storage/volumes/#recursive-read-only-mounts)支持（Kubernetes 1.30 起提供，1.33 起稳定，需 Linux 5.12 及以上和配套运行时）。`jdmc-node-identity` 初始化容器以 root 运行，将宿主机 `/` 递归只读挂载到 `/host`。该容器仍可读取主机敏感文件，请使用可信镜像并检查集群准入策略。常驻服务以非 root 身份通过只读内存卷读取指纹。旧机器码不兼容，更换硬件或调度到其他节点后可能需要重新签发许可证。

启用 `xpack.enabled=true` 时请部署配套 V5 镜像。宿主机安装器从共用的 `jdmc` 镜像提取 `/dist`，K8s 使用镜像默认入口启动授权服务。独立的 JDMC 授权容器通过 HTTPS 9898 提供原有单点登录和授权功能。仅 JDMC 的专用 ServiceAccount 读取当前 Namespace。安装者需要创建 ClusterRole 和 ClusterRoleBinding 的权限。Core 的初始化容器解析 `jdmc.host.internal`。可设置 `xpack.licenseImage` 和 `xpack.licenseExistingClaim`。默认创建 1 GiB 独立卷，卸载后保留。Helm 升级时通过 lookup 复用原 Secret。离线渲染及 GitOps 请配置 `xpack.licenseExistingSecret`，包含 `callback-ca.crt`、`tls.crt`、`tls.key`、`session-secret`、`enrollment-secret`、`node-name`、`port`，证书 SAN 为 `jdmc.host.internal`，端口为 9898。

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `serviceAccount.create` | 是否创建 ServiceAccount | `false` |
| `serviceAccount.name` | 使用的 ServiceAccount 名称 | `""` |

### 组件通用参数

以下参数对大多数组件适用，将 `<component>` 替换为组件名即可；个别例外已在对应行说明。

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `<component>.enabled` | 部署组件 | `true` (XRDP `false`) |
| `<component>.replicaCount` | 副本数 | `1` |
| `<component>.labels` | 附加到资源的标签 | 见 `values.yaml` |
| `<component>.image.registry` | 镜像仓库，会被 `global.imageRegistry` 覆盖（后者默认 `docker.io`） | 见 `values.yaml` |
| `<component>.image.pullPolicy` | 镜像拉取策略 | `IfNotPresent` |
| `<component>.config.log.level` | 日志级别（`web` 没有 `config` 配置块） | `ERROR` |
| `<component>.env` | 附加环境变量，使用 `KEY: value` 键值对 | 见 `values.yaml` |
| `<component>.service.type` | Service 类型，支持 `ClusterIP`、`LoadBalancer`、`NodePort` | `ClusterIP` |
| `<component>.service.<port>` | 组件端口，详见上方组件表 | 见 `values.yaml` |
| `<component>.persistence.storageClassName` | 持久化 StorageClass，留空使用集群默认 StorageClass | `""` |
| `<component>.persistence.accessModes` | 访问模式 | `ReadWriteMany` |
| `<component>.persistence.size` | 存储容量 | 见上方组件表 |
| `<component>.persistence.existingClaim` | 使用已有 PVC；设置后不再创建 PVC | `""` |
| `<component>.persistence.subPath` | 数据卷子路径 | `""` |
| `<component>.persistence.annotations` | PVC 注解，默认保留 PVC | `helm.sh/resource-policy: keep` |
| `<component>.persistence.finalizers` | PVC finalizers | `kubernetes.io/pvc-protection` |
| `<component>.resources` | CPU/内存 requests 与 limits | `{}` |
| `<component>.podSecurityContext` | Pod 安全上下文 | `{}` |
| `<component>.securityContext` | 容器安全上下文；`koko` 默认开启 `privileged` | 见 `values.yaml` |
| `<component>.livenessProbe` | 存活探针 | 见 `values.yaml` |
| `core.minReadySeconds` | Core 持续就绪多少秒后计为可用 | `5` |
| `core.preStopDelaySeconds` | Core 退出前继续服务的秒数，供 Service 更新端点。设为 0 可关闭。 | `5` |
| `core.startupProbe` | Core 启动探针，默认最多等待 5 分钟 | 见 `values.yaml` |
| `<component>.readinessProbe` | Core、Web 和 Chen 默认配置就绪探针。Web 在启用 Core 时检查 Core，关闭 Core 时检查本地接口。 | 见 `values.yaml` |
| `<component>.nodeSelector` | 节点选择器 | `{}` |
| `<component>.tolerations` | 污点容忍 | `[]` |
| `<component>.affinity` | 亲和性配置 | `{}` |
| `<component>.volumeMounts` | 附加 volumeMounts | `[]` |
| `<component>.volumes` | 附加 volumes | `[]` |

环境变量使用映射（map）格式，例如：

```yaml
core:
  env:
    DOMAINS: "jms.example.com"
    SESSION_EXPIRE_AT_BROWSER_CLOSE: true
```

### 组件专属参数

`core`：

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `core.config.secretKey` | 加密密钥，必填 | `""` |
| `core.config.bootstrapToken` | 预共享 Token，必填 | `""` |
| `core.config.debug` | 是否开启调试模式 | `false` |
| `core.config.domains` | 追加到 Ingress 域名的额外信任域名，用于生成 `DOMAINS` | `[]` |
| `core.config.log.level` | 日志级别 | `ERROR` |

`koko`：

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `koko.service.web.port` | Koko Web/图形会话端口 | `5000` |
| `koko.service.ssh.port` | Koko SSH 端口 | `2222` |
| `koko.persistence.size` | Koko 数据卷容量 | `10Gi` |

图形会话通过 `/koko/lion/` 访问，使用 `koko.service.web.port` 和 Koko 数据卷；guacd 在 Koko 容器内运行，无需单独部署。

`web`：

| 参数 | 描述 | 默认值 |
| --- | --- | --- |
| `web.env.CLIENT_MAX_BODY_SIZE` | nginx 客户端请求体大小限制 | `4096m` |
| `web.env.USE_LB` | 是否位于负载均衡之后；`1` 时使用 `$remote_addr` 作为客户端 IP | `0` |
| `web.persistence.size` | Web 日志卷容量 | `1Gi` |

> `web` 会挂载 `core` 的数据卷（`core.persistence`），请保持 `core.enabled=true`。


## 从独立 Lion 升级

v5 起图形会话已合并到 Koko，不再部署独立 Lion。请使用包含图形会话和 guacd 的 Koko 镜像，并与 Core、Web 的版本保持一致。图形会话通过 `/koko/lion/` 访问，使用 `koko.service.web.port` 和 Koko 数据卷；guacd 在 Koko 容器内运行，无需单独部署。

从独立 Lion 升级时：

- 将原 `lion.env` 中需要保留的图形会话配置移到 `koko.env`，例如 `JUMPSERVER_ENABLE_FONT_SMOOTHING`。副本数、资源和持久化容量统一由 `koko` 配置，需要按合并后的负载调整。
- `lion.*` 参数不再生效；关闭 `koko.enabled` 会同时关闭终端和图形会话。
- 新的图形会话录像和文件写入 Koko 数据卷。旧 Lion PVC 默认带有 `helm.sh/resource-policy: keep`，升级后保留，但不会自动挂载或迁移到 Koko；升级前应处理未上传的录像及需要保留的文件。

## 示例

`values.yaml`：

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

安装：

```bash
helm upgrade --install jms-k8s jumpserver/jumpserver \
  --namespace jumpserver --create-namespace \
  -f values.yaml
```

也可以直接使用 `--set` 覆盖参数：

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

## 卸载

```bash
helm uninstall jms-k8s -n jumpserver
```

PVC 默认带有 `helm.sh/resource-policy: keep`，卸载后会被保留。确认数据不再需要后，可手动删除：

```bash
kubectl -n jumpserver get pvc
kubectl -n jumpserver delete pvc <pvc-name>
```

## 鸣谢

本项目初始代码由 [xiaomaimuchanyiyiba](https://github.com/xiaomaimuchanyiyiba) 贡献，原仓库地址：[xiaomaimuchanyiyiba/jumpserver](https://github.com/xiaomaimuchanyiyiba/jumpserver)。
