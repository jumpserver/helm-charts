"""Run with Python 3, PyYAML and Helm 3. No cluster or registry required."""
from pathlib import Path
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "charts/jumpserver"
TAG = "v5.3.0-rc13"


def render(*flags):
    cmd = ["helm", "template", "sample", str(CHART), "--set",
           "core.config.secretKey=fixture,core.config.bootstrapToken=fixture", *flags]
    docs = [d for d in yaml.safe_load_all(subprocess.check_output(cmd)) if d]
    objects = {(d["kind"], d["metadata"]["name"]): d for d in docs}
    assert len(objects) == len(docs)
    pods = [d["spec"]["template"] for d in docs if d["kind"] == "Deployment"]
    for d in docs:
        if d["kind"] == "Service":
            spec = d["spec"]
            matches = [p for p in pods if spec["selector"].items() <= p["metadata"]["labels"].items()]
            assert len(matches) == 1, d["metadata"]["name"]
            ports = matches[0]["spec"]["containers"][0].get("ports", [])
            for port in spec["ports"]:
                if isinstance(port.get("targetPort"), str):
                    assert any(p["name"] == port["targetPort"] for p in ports), port
    for pod in pods:
        spec = pod["spec"]
        volumes = {v["name"]: v for v in spec.get("volumes", [])}
        for c in spec.get("initContainers", []) + spec["containers"]:
            assert all(m["name"] in volumes for m in c.get("volumeMounts", []))
            env = [e["name"] for e in c.get("env") or []]
            assert len(set(env)) == len(env), (c["name"], env)
    return objects


def pod(objects, name):
    return objects["Deployment", "sample-jumpserver-" + name]["spec"]["template"]["spec"]


def probe_handlers(probe):
    return [handler for handler in ("httpGet", "tcpSocket", "exec", "grpc") if handler in probe]


def nginx(objects):
    return objects["ConfigMap", "sample-jumpserver-jms-web"]["data"]["default.conf"]


def images(objects):
    return {c["image"] for (kind, _), obj in objects.items() if kind in ("Deployment", "Job")
            for key in ("initContainers", "containers") for c in obj["spec"]["template"]["spec"].get(key, [])}


ce = render()
assert not any("hostPath" in v for (kind, _), obj in ce.items() if kind == "Deployment"
               for v in obj["spec"]["template"]["spec"].get("volumes", []))
assert {s.split("/")[-1].split(":")[0] for s in images(ce)} == {"core", "koko", "web", "ansible-executor"}
assert "/jdmc/" not in nginx(ce) and "/kael/" in nginx(ce)
ee = render("--kube-version", "1.20.0", "-f", str(ROOT / "examples/rc13-k3s.yaml"))
expected = {f"docker.io/jumpserver/{app}:{TAG}-ee" for app in
            ("core", "koko", "web", "razor", "jdmc", "video-worker")}
assert images(ee) == expected | {f"docker.io/jumpserver/ansible-executor:{TAG}"}
assert sum(k == "Deployment" for k, _ in ee) == 7
assert all(s not in nginx(ee) for s in ["jms-chen", "jms-facelive", "location /chen/"])
assert all(s in nginx(ee) for s in ["/koko/", "/kael/", "/jdmc/", "/razor/"])
for (kind, name), obj in ee.items():
    if kind == "PersistentVolumeClaim":
        assert obj["spec"]["accessModes"] == ["ReadWriteOnce"]
        assert obj["spec"]["storageClassName"] == "local-path"
    if kind in ("Deployment", "Job"):
        spec = obj["spec"]["template"]["spec"]
        for c in spec.get("initContainers", []) + spec["containers"]:
            assert c["imagePullPolicy"] == "Never"
        for v in spec.get("volumes", []):
            if "persistentVolumeClaim" in v:
                assert ("PersistentVolumeClaim", v["persistentVolumeClaim"]["claimName"]) in ee
core = pod(ee, "jms-core")
assert core["containers"][0]["args"] == ["start", "all"]
assert "check_celery.sh" in str(core["containers"][0]["livenessProbe"])
assert [c["name"] for c in core["initContainers"]] == ["wait-executor", "jdmc-address"]
jdmc = pod(ee, "jdmc")
assert not jdmc.get("initContainers")
server, = jdmc["containers"]
assert jdmc["securityContext"]["runAsNonRoot"] and jdmc["securityContext"]["runAsUser"] == 65532
sc = server["securityContext"]
assert sc["readOnlyRootFilesystem"] and not sc["allowPrivilegeEscalation"]
assert sc["capabilities"] == {"drop": ["ALL"]}
assert {v["name"] for v in jdmc["volumes"]} == {"license", "identity"}
assert {m["name"] for m in server["volumeMounts"]} == {"license", "identity"}
assert jdmc["automountServiceAccountToken"]
account = jdmc["serviceAccountName"]
assert ("ServiceAccount", account) in ee
assert ee["ClusterRole", account + ".default"]["rules"] == [
    {"apiGroups": [""], "resources": ["namespaces"], "resourceNames": ["default"], "verbs": ["get"]}
]
assert not any("hostPath" in v for (kind, _), obj in ee.items() if kind == "Deployment"
               for v in obj["spec"]["template"]["spec"].get("volumes", []))
assert ("NetworkPolicy", "sample-jumpserver-executor") in ee
assert "keys/client" not in str(pod(ee, "executor")["containers"])
assert "keys/server" not in str(core)
for svc, ports in [("koko", {2222, 5000, 5001, 8083}), ("razor", {3389, 5525, 15900, 8084})]:
    assert {p["port"] for p in ee["Service", "sample-jumpserver-jms-" + svc]["spec"]["ports"]} == ports
custom = render("--set", "xpack.enabled=true,xrdp.enabled=true,razor.enabled=false,video.enabled=false,"
                "ansibleExecutor.enabled=false,koko.kaelEnabled=false,global.imageRegistry=mirror.test,"
                "xpack.licenseImage=mirror.test/custom-jdmc:fixture,"
                "global.imagePullSecrets[0].name=pull,global.imagePullSecrets[1].name=backup,serviceAccount.create=true")
assert pod(custom, "jdmc")["containers"][0]["image"] == "mirror.test/custom-jdmc:fixture"
assert all(img.startswith("mirror.test/") for img in images(custom))
assert pod(custom, "jms-xrdp") and "/razor/" not in nginx(custom) and "/kael/" not in nginx(custom)
assert all(not name.endswith(("-executor", "-razor", "-video", "-kael-data", "-nec-data", "-magnus-data"))
           for _, name in custom)
for objects, component, handler in [
    (ce, "jms-koko", "httpGet"),
    (ee, "jms-razor", "httpGet"),
    (ee, "jms-video", "httpGet"),
    (custom, "jms-xrdp", "tcpSocket"),
]:
    container = pod(objects, component)["containers"][0]
    assert probe_handlers(container["livenessProbe"]) == [handler], component
    assert probe_handlers(container["readinessProbe"]) == [handler], component
    assert container["readinessProbe"] == container["livenessProbe"], component
probes = render("--set", "xpack.enabled=true,xrdp.enabled=true,"
                "koko.livenessProbe.tcpSocket.port=web,"
                "razor.livenessProbe.tcpSocket.port=web,"
                "video.livenessProbe.tcpSocket.port=web,"
                "xrdp.livenessProbe.httpGet.path=/healthz,xrdp.livenessProbe.httpGet.port=rdp")
for component, handler in [
    ("jms-koko", "tcpSocket"),
    ("jms-razor", "tcpSocket"),
    ("jms-video", "tcpSocket"),
    ("jms-xrdp", "httpGet"),
]:
    container = pod(probes, component)["containers"][0]
    for probe_name in ("livenessProbe", "readinessProbe"):
        assert probe_handlers(container[probe_name]) == [handler], (component, probe_name)
        assert container[probe_name]["initialDelaySeconds"] == 10, (component, probe_name)
    assert container["readinessProbe"] == container["livenessProbe"], component
assert pod(probes, "jms-xrdp")["containers"][0]["livenessProbe"]["httpGet"]["path"] == "/healthz"
other_handlers = render("--set", "xpack.enabled=true,xrdp.enabled=true,"
                        "koko.livenessProbe.grpc.port=50051,"
                        "xrdp.livenessProbe.exec.command[0]=/bin/true")
for component, handler in [("jms-koko", "grpc"), ("jms-xrdp", "exec")]:
    container = pod(other_handlers, component)["containers"][0]
    assert probe_handlers(container["livenessProbe"]) == [handler], component
    assert probe_handlers(container["readinessProbe"]) == [handler], component
single_web = render("--set", "core.enabled=false")
web = pod(single_web, "jms-web")["containers"][0]
assert web["livenessProbe"]["httpGet"]["path"] == "/web/health/"
assert web["readinessProbe"]["httpGet"]["path"] == "/web/health/"
web_override = render("--set", "core.enabled=false,web.readinessProbe.tcpSocket.port=web")
assert probe_handlers(pod(web_override, "jms-web")["containers"][0]["readinessProbe"]) == ["tcpSocket"]
old = render("--set", "xpack.enabled=true,magnus.persistence.existingClaim=old-magnus,nec.persistence.subPath=old,"
             "core.livenessProbe.tcpSocket.port=web,ansibleExecutor.persistence.existingClaim=identity")
assert "old-magnus" in str(pod(old, "jms-razor")["volumes"])
assert ("PersistentVolumeClaim", "sample-jumpserver-jms-magnus-data") not in old
assert "exec" not in pod(old, "jms-core")["containers"][0]["livenessProbe"]
assert "identity" in str(pod(old, "jms-core")["volumes"])
init_job = ce["Job", "sample-jumpserver-jms-init-db"]["spec"]["template"]["spec"]
assert init_job["containers"][0]["command"] == ["/bin/bash", "-c", "./jms prepare"]
assert not init_job["containers"][0].get("volumeMounts")
assert not init_job.get("volumes")
assert not any(e["name"] == "SKIP_PREPARE" for e in pod(ce, "jms-core")["containers"][0]["env"])
fresh_skip = render("--set", "core.skipPrepare=true,core.env.SKIP_PREPARE=false")
fresh_skip_env = [e for e in pod(fresh_skip, "jms-core")["containers"][0]["env"] if e["name"] == "SKIP_PREPARE"]
assert fresh_skip_env == [{"name": "SKIP_PREPARE", "value": "false"}], fresh_skip_env
upgrade_skip = render("--is-upgrade", "--set", "core.skipPrepare=true,core.env.SKIP_PREPARE=false")
upgrade_job = upgrade_skip["Job", "sample-jumpserver-jms-init-db"]["spec"]["template"]["spec"]
assert any(m["mountPath"] == "/opt/jumpserver/data" and m["name"] == "jms-core-data"
           for m in upgrade_job["containers"][0]["volumeMounts"])
assert any(v["name"] == "jms-core-data" and v["persistentVolumeClaim"]["claimName"] == "sample-jumpserver-jms-core-data"
           for v in upgrade_job["volumes"])
assert [e for e in pod(upgrade_skip, "jms-core")["containers"][0]["env"] if e["name"] == "SKIP_PREPARE"] == [
    {"name": "SKIP_PREPARE", "value": "true"}
]
existing_skip = render("--set", "core.persistence.existingClaim=shared-core-data,core.skipPrepare=true,core.env.SKIP_PREPARE=false")
existing_job = existing_skip["Job", "sample-jumpserver-jms-init-db"]["spec"]["template"]["spec"]
assert any(v["name"] == "jms-core-data" and v["persistentVolumeClaim"]["claimName"] == "shared-core-data"
           for v in existing_job["volumes"])
assert [e for e in pod(existing_skip, "jms-core")["containers"][0]["env"] if e["name"] == "SKIP_PREPARE"] == [
    {"name": "SKIP_PREPARE", "value": "true"}
]
print("CE, offline EE, component switches and upgrade overrides passed")
