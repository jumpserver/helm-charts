# JumpServer Helm Chart 部署指引

适用版本：chart v5.3.x（JumpServer V5）

---

## 0. 前置条件

| 项目                 | 要求                                                 |
| ------------------ | -------------------------------------------------- |
| Kubernetes         | 1.24 及以上                                           |
| Helm               | 3.10 及以上                                           |
| Ingress Controller | nginx 或等价实现，且集群已配置默认 IngressClass                  |
| StorageClass       | 支持 `ReadWriteMany`，且已设为集群默认（或后续显式指定）               |
| PostgreSQL         | **必须自备**，版本 14 及以上                                 |
| Redis / Sentinel   | **必须自备**，Redis 6 及以上                               |
| 资源                 | 至少 8 vCPU / 16 GiB 可用；Core 数据盘建议 100 Gi，Koko 10 Gi |

> Chart 里**不包含**数据库和 Redis，只负责部署 JumpServer 自身的组件。数据库和 Redis 需要你提前准备好，并把连接信息填进 values。

---

## 1. 生成密钥并单独保存

`secretKey` 用于加密数据库中的敏感字段（资产密码、密钥等）。**部署前生成一次并长期保留，之后不要修改**：换掉会导致已保存的资产凭证无法解密。

下面的命令会生成密钥、写入独立的 `values-secrets.yaml`，并直接完成安装。`umask 077` 单独一行、先于重定向执行，这样生成的文件只有当前用户可读写：

```bash
cat > values-secrets.yaml <<EOF
core:
  config:
    secretKey: "$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 50)"
    bootstrapToken: "$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24)"
EOF
```

密钥文件与业务配置（`values.yaml`）分开，且**不要提交到 Git**。请务必备份 `values-secrets.yaml`（密码管理器、密封信封或 KMS 都可以），建议和数据库备份放在一起。以后每次升级都要带上这个文件。

---

## 2. 数据库与 Redis

这两项**必须**提前准备好。Chart 不包含数据库和 Redis，只负责部署 JumpServer 自身的组件。

```yaml
externalDatabase:
  engine: postgresql
  host: postgres.example.internal
  port: 5432
  user: jumpserver
  password: "<数据库密码>"
  database: jumpserver

# Redis 与 Sentinel 二选一，配置其中一个即可
externalRedis:
  host: redis.example.internal
  port: 6379
  password: "<Redis 密码>"

# 或者走 Sentinel：
# externalSentinel:
#   hosts: mymaster/10.0.0.11:26379,10.0.0.12:26379
#   password: "<Sentinel 密码>"
#   socketTimeout: 5
```

准备数据库时执行：

```sql
CREATE DATABASE jumpserver ENCODING 'UTF8';
CREATE USER jumpserver WITH PASSWORD '<数据库密码>';
GRANT ALL PRIVILEGES ON DATABASE jumpserver TO jumpserver;
```

如果用的是 RDS 类托管数据库，通常还需要单独授权 schema 权限：

```sql
\c jumpserver
GRANT ALL ON SCHEMA public TO jumpserver;
```

---

## 3. StorageClass 与 IngressClass

### 3.1 默认行为

`global.storageClass` 默认为空字符串，`ingress.className` 默认不定义。**两者都不指定即为“使用集群的默认 StorageClass / IngressClass”**，对应字段不会写进 manifest，由 API server 补默认值。

确认集群当前的默认值：

```bash
kubectl get storageclass
# 关注带 (default) 标记的那一行

kubectl get ingressclass
# 关注带 (default) 标记的那一行
```

### 3.2 访问模式

Core、Koko、Razor、Video、Web、XRDP 的数据卷默认都是 `ReadWriteMany`：

```yaml
core:
  persistence:
    storageClassName: ""      # 空 = 集群默认
    accessModes:
      - ReadWriteMany
```

**部署前先确认所用的 StorageClass 支持 RWX**。只支持 RWO 的常见存储有 `local-path`、`hostPath`、大多数云厂商的标准块存储（如 EBS gp3、云硬盘）。把 RWX 的 PVC 提交给它们，PVC 会一直卡在 `Pending`，事件里会看到：

```
no persistent volumes available for this claim and no storage class is set
```

或

```
PersistentVolume "..." is not compatible with the claim's accessModes
```

按存储能力选择：

| 存储类型                     | 典型支持  | 说明                   |
| ------------------------ | ----- | -------------------- |
| NFS / CephFS / GlusterFS | RWX   | 最稳妥                  |
| 阿里云 NAS、腾讯云 CFS、华为云 SFS  | RWX   | 托管 NAS 类             |
| Longhorn（配置 RWX）         | RWX   | 需要额外配置 share manager |
| 云盘 / EBS / 本地盘           | 仅 RWO | 不能用于默认配置             |

如果你的环境只有 RWO 存储，两个选择：换一个 RWX 型 StorageClass，或者显式指定并接受单副本约束（Core、Koko 等组件此时不能扩副本，滚动更新也会卡住）。

### 3.3 显式指定

集群默认值不满足要求时再显式指定，**不要为了“看起来清楚”而填一个和默认相同的名字**：

```yaml
global:
  storageClass: "cephfs-sc"        # 所有未单独指定的组件都用这个

ingress:
  className: "nginx"               # 控制器不是集群默认时才需要
```

需要某个组件用不同的存储时，在组件下单独指定即可，**组件级配置优先于 `global.storageClass`**：

```yaml
global:
  storageClass: "cephfs-sc"

core:
  persistence:
    storageClassName: "ssd-sc"     # Core 用高速盘，其余组件仍用 cephfs-sc
```

### 3.4 升级时的注意事项

`spec.storageClassName` 在 PVC 绑定后**不可修改**。Chart 在升级时会自动读取现有 PVC 已绑定的 StorageClass 并沿用，所以你不需要为了升级而保留旧参数。

但反过来：**已存在的 PVC 无法通过改 values 换存储**。要换存储必须删掉 PVC 重建（数据会丢），或者做数据迁移。

---

## 4. 配置 Ingress 域名

默认值是占位域名 `test.jumpserver.org`，**部署前必须改成你自己的域名**。

```yaml
ingress:
  enabled: true
  hosts:
    - jms.example.com
  tls:
    - secretName: jms-example-tls
      hosts:
        - jms.example.com
```

`core` 的 `DOMAINS`（CSRF 受信来源）会自动从 `ingress.hosts` 派生，不需要另外配。只有下面这些情况才需要补 `core.config.domains`：

- 通过 NodePort 直接访问（`IP:port`）
- 加了额外的 CNAME
- 有内网域名也要访问

```yaml
core:
  config:
    domains:
      - "10.0.0.10:30080"
```

---

## 5. 企业版（XPack）开关

社区版保持默认 `xpack.enabled: false`。

需要 Razor（RDP 代理）、Video（录像转码）、XRDP 或 JDMC 授权服务时，改为 `true`：

```yaml
xpack:
  enabled: true

razor:
  enabled: true

video:
  enabled: true

xrdp:
  enabled: false      # 需要 RDP 接入时才开
```

打开后：

- 所有镜像自动切换为 `-ee` 后缀，需要能拉到企业版镜像
- 额外部署 `jdmc` 授权服务（HTTPS 9898）和一个 1 Gi 的 PVC
- 必须有有效的企业版 License
- JDMC 需要创建 ClusterRole / ClusterRoleBinding 的权限

如果镜像从私有仓库拉，记得配 `global.imagePullSecrets`。

---

## 6. 完整示例

`values.yaml`：

```yaml
global:
  storageClass: ""                 # 用集群默认
  imageRegistry: docker.io

externalDatabase:
  engine: postgresql
  host: postgres.example.internal
  port: 5432
  user: jumpserver
  password: "<数据库密码>"
  database: jumpserver

externalRedis:
  host: redis.example.internal
  port: 6379
  password: "<Redis 密码>"

ingress:
  enabled: true
  hosts:
    - jms.example.com
  tls:
    - secretName: jms-example-tls
      hosts:
        - jms.example.com

xpack:
  enabled: false
```

`values-secrets.yaml`（用 [第 1 节](#1-生成密钥并单独保存) 的命令生成，单独存放、妥善备份）：

```yaml
core:
  config:
    secretKey: "<50 位>"
    bootstrapToken: "<24 位>"
```

安装：

```bash
helm upgrade --install jms-k8s jumpserver/jumpserver \
  -n jumpserver --create-namespace -f values.yaml -f values-secrets.yaml
```

---

## 7. 部署后检查

```bash
# Pod 是否都 Running
kubectl -n jumpserver get pods

# PVC 是否都已 Bound（卡 Pending 多半是 RWX 不支持）
kubectl -n jumpserver get pvc

# Ingress 是否拿到了地址
kubectl -n jumpserver get ingress

# DOMAINS 是否包含你的域名
kubectl -n jumpserver get deploy jms-k8s-jumpserver-jms-core \
  -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="DOMAINS")].value}'
```

数据库和 Redis 连不上时，最直接的排查手段是看 Core 日志：

```bash
kubectl -n jumpserver logs deploy/jms-k8s-jumpserver-jms-core --tail=100
```

常见报错：`could not connect to server`（数据库地址/密码错）、`Error connecting to Redis`（Redis 配置错）、`relation "..." does not exist`（数据库权限不足，见第 2 节）。
