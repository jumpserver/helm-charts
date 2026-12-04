{{- define "jumpserver.licenseName" -}}
{{- printf "%s-jdmc" (include "jumpserver.fullname" . | trunc 58 | trimSuffix "-") -}}
{{- end -}}

{{- define "jumpserver.licenseServiceAccountName" -}}
{{- printf "%s-jms-license" .Release.Name -}}
{{- end -}}

{{- define "jumpserver.licenseSecret" -}}
{{- default (include "jumpserver.licenseName" .) .Values.xpack.licenseExistingSecret -}}
{{- end -}}

{{/* The host client pins jdmc.host.internal. Resolve the ClusterIP once per
     Pod, retaining kubelet's own entries. No host network or host files. */}}
{{- define "jumpserver.licenseInit" -}}
initContainers:
  - name: jdmc-address
    image: {{ .image }}
    imagePullPolicy: {{ .root.Values.core.image.pullPolicy }}
    command: ["python", "-c"]
    args:
      - |
        import pathlib, socket
        addresses = socket.getaddrinfo("{{ include "jumpserver.licenseName" .root }}", 9898, type=socket.SOCK_STREAM)
        hosts = pathlib.Path("/etc/hosts").read_text().rstrip() + "\n"
        hosts += "".join(f"{addr[4][0]} jdmc.host.internal\n" for addr in addresses)
        pathlib.Path("/jdmc-hosts/hosts").write_text(hosts)
    securityContext:
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
      runAsNonRoot: true
      runAsUser: 65532
    volumeMounts:
      - name: jdmc-hosts
        mountPath: /jdmc-hosts
{{- end -}}

{{- define "jumpserver.licenseClientMounts" -}}
- name: jdmc-hosts
  mountPath: /etc/hosts
  subPath: hosts
  readOnly: true
- name: jdmc-core
  mountPath: /run/jdmc-core
  readOnly: true
{{- end -}}

{{- define "jumpserver.licenseClientVolumes" -}}
- name: jdmc-hosts
  emptyDir: {}
- name: jdmc-core
  secret:
    secretName: {{ include "jumpserver.licenseSecret" . }}
    items:
      - {key: node-name, path: node-name}
      - {key: port, path: port}
      - {key: enrollment-secret, path: enrollment-secret}
      - {key: callback-ca.crt, path: callback-ca.crt}
{{- end -}}
