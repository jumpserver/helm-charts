{{/* vim: set filetype=mustache: */}}
{{/*
Expand the name of the chart.
*/}}
{{- define "jumpserver.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Create a default fully qualified app name.
We truncate at 63 chars because some Kubernetes name fields are limited to this (by the DNS naming spec).
If release name contains chart name it will be used as a full name.
*/}}
{{- define "jumpserver.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "jumpserver.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Common labels
*/}}
{{- define "jumpserver.labels" -}}
app.kubernetes.io/name: {{ include "jumpserver.name" . }}
helm.sh/chart: {{ include "jumpserver.chart" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ include "jumpserver.imageTag" . | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{/*
Create the name of the service account to use
*/}}
{{- define "jumpserver.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{ default (include "jumpserver.fullname" .) .Values.serviceAccount.name }}
{{- else -}}
{{ default "default" .Values.serviceAccount.name }}
{{- end -}}
{{- end -}}

{{/*
Define JumpServer database.
*/}}

{{- define "jumpserver.mysql.fullname" -}}
{{- $name := default "mysql" .Values.mysql.nameOverride -}}
{{- printf "%s-%s-master" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "jumpserver.database.host" -}}
{{- .Values.externalDatabase.host -}}
{{- end -}}

{{- define "jumpserver.database.port" -}}
{{- .Values.externalDatabase.port -}}
{{- end -}}

{{- define "jumpserver.database.user" -}}
{{- .Values.externalDatabase.user -}}
{{- end -}}

{{- define "jumpserver.database.password" -}}
{{- .Values.externalDatabase.password -}}
{{- end -}}

{{- define "jumpserver.database.engine" -}}
{{- .Values.externalDatabase.engine -}}
{{- end -}}

{{- define "jumpserver.database.database" -}}
{{- .Values.externalDatabase.database -}}
{{- end -}}

{{/*
Define JumpServer sentinel.
*/}}

{{- define "jumpserver.sentinel.hosts" -}}
{{- if .Values.externalSentinel.hosts -}}
{{- .Values.externalSentinel.hosts -}}
{{- end -}}
{{- end -}}

{{- define "jumpserver.sentinel.password" -}}
{{- if .Values.externalSentinel.password -}}
{{- .Values.externalSentinel.password -}}
{{- end -}}
{{- end -}}

{{- define "jumpserver.sentinel.socketTimeout" -}}
{{- if .Values.externalSentinel.socketTimeout -}}
{{- .Values.externalSentinel.socketTimeout -}}
{{- end -}}
{{- end -}}

{{/*
Define JumpServer redis.
*/}}

{{- define "jumpserver.redis.fullname" -}}
{{- $name := default "redis" .Values.redis.nameOverride -}}
{{- printf "%s-%s-master" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "jumpserver.redis.host" -}}
{{- if .Values.externalRedis.host -}}
{{- .Values.externalRedis.host -}}
{{- end -}}
{{- end -}}

{{- define "jumpserver.redis.port" -}}
{{- if .Values.externalRedis.port -}}
{{- .Values.externalRedis.port -}}
{{- end -}}
{{- end -}}

{{- define "jumpserver.redis.password" -}}
{{- if .Values.externalRedis.password -}}
{{- .Values.externalRedis.password -}}
{{- end -}}
{{- end -}}

{{/*
Resolve the StorageClass of a PersistentVolumeClaim.

The helper returns "" when the field should be left out of the manifest, so the
cluster default StorageClass applies to new claims.

Order of precedence:
1. An explicitly configured class: the component's persistence.storageClassName
   wins over global.storageClass, so a component can opt out of the global
   value;
2. Otherwise, the class a pre-existing claim of the same name is already bound
   with. spec.storageClassName is immutable after creation, so keeping the old
   value is the only way to upgrade a release installed before the default
   became empty. lookup returns nothing outside a live cluster (helm template,
   helm lint, some GitOps renderers), which is fine: a dry run then renders the
   manifest a fresh install would produce.

Input: a dict with "root" (the top-level context), "claim" (the PVC name) and
optionally "persistence" (the component's persistence values).
*/}}
{{- define "jumpserver.storageClass" -}}
{{- $persistence := default dict .persistence -}}
{{- $configured := $persistence.storageClassName | default .root.Values.global.storageClass -}}
{{- if $configured -}}
{{- $configured | trim -}}
{{- else -}}
{{- $existing := lookup "v1" "PersistentVolumeClaim" .root.Release.Namespace .claim -}}
{{- with $existing -}}
{{- with .spec -}}
{{- .storageClassName -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
Trusted domains for Core. The Ingress hosts are always included so that
CSRF checks pass for the URLs users actually visit; core.config.domains and
the legacy core.env.DOMAINS entry are appended for anything else.
*/}}
{{- define "jumpserver.domains" -}}
{{- $domains := list -}}
{{- if .Values.ingress.enabled -}}
{{- range .Values.ingress.hosts -}}
{{- $domains = append $domains (trim (toString .)) -}}
{{- end -}}
{{- end -}}
{{- $extra := .Values.core.config.domains -}}
{{- if kindIs "slice" $extra -}}
{{- range $extra -}}
{{- $domains = append $domains (trim (toString .)) -}}
{{- end -}}
{{- else if $extra -}}
{{- range splitList "," (toString $extra) -}}
{{- $domains = append $domains (trim .) -}}
{{- end -}}
{{- end -}}
{{- $legacy := get (default dict .Values.core.env) "DOMAINS" -}}
{{- if $legacy -}}
{{- range splitList "," (toString $legacy) -}}
{{- $domains = append $domains (trim .) -}}
{{- end -}}
{{- end -}}
{{- join "," (compact (uniq $domains)) -}}
{{- end -}}

{{/* A custom handler replaces the default handler when Helm merges values. */}}
{{- define "jumpserver.healthProbe" -}}
{{- $probe := deepCopy .probe -}}
{{- $defaultHandler := default "httpGet" .defaultHandler -}}
{{- $customHandlers := list -}}
{{- range $handler := list "httpGet" "tcpSocket" "exec" "grpc" -}}
  {{- if and $probe (ne $handler $defaultHandler) (index $probe $handler) -}}
    {{- $customHandlers = append $customHandlers $handler -}}
  {{- end -}}
{{- end -}}
{{- if $customHandlers -}}
  {{- $_ := unset $probe $defaultHandler -}}
{{- end -}}
{{- if and .localOnly $probe.httpGet (eq $probe.httpGet.path "/api/health/") -}}
  {{- $_ := set $probe.httpGet "path" "/web/health/" -}}
{{- end -}}
{{- toYaml $probe -}}
{{- end -}}


{{/* Keep appVersion as the default, including for the pre-install Job. */}}
{{- define "jumpserver.imageTag" -}}
{{- default .Chart.AppVersion .Values.global.imageTag | trimSuffix "-ee" | trimSuffix "-ce" -}}
{{- end -}}

{{- define "jumpserver.executorName" -}}
{{- printf "%s-executor" (include "jumpserver.fullname" . | trunc 54 | trimSuffix "-") -}}
{{- end -}}

{{- define "jumpserver.imagePullSecrets" -}}
{{- with .Values.global.imagePullSecrets }}
imagePullSecrets:
{{- range . }}
  - name: {{ if kindIs "string" . }}{{ . | quote }}{{ else }}{{ .name | quote }}{{ end }}
{{- end }}
{{- end }}
{{- end -}}

{{/* Honor existing independent claim overrides when upgrading older releases. */}}
{{- define "jumpserver.bundledPersistence" -}}
{{- $parent := index .root.Values .parent -}}
{{- $p := index $parent (printf "%sPersistence" .id) | deepCopy -}}
{{- $legacy := index .root.Values .id | default dict -}}
{{- if and (eq .parent "razor") $legacy.persistence -}}
  {{- $p = mergeOverwrite $p $legacy.persistence -}}
{{- end -}}
{{- toYaml $p -}}
{{- end -}}
