# SPDX-License-Identifier: Apache-2.0
"""Open BYOK AI 3D modeling provider adapters for Hello 3DNeko Studio.

Supports first-class multi-vendor BYOK adapters:
  - ``rodin_cli``: Hyper3D Rodin CLI (Gen-2.5 / BANG / Shell Rigging)
  - ``hunyuan3d``: Tencent Cloud Hunyuan3D OpenAPI 3.0 (TC3-HMAC-SHA256, stdlib only)
  - ``tripo3d``: Tripo3D OpenAPI v3 (multipart upload + multiview/image/text-to-model)
  - ``meshy``: Meshy OpenAPI v2 (multi-image / image / text-to-3d)
  - ``generic_http``: Open HTTP / Self-hosted 3D API (local Hunyuan3D-2 / Trellis / ComfyUI)

Strictly zero-auto-retry, idempotent external_id persistence before polling,
and secret-redacted error reporting. Pure Python stdlib + zero bpy imports.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import mimetypes
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pipeline.config import DEFAULT_HYPER3D_CMD
from pipeline.guards import PaidCallGuardError, redact_secrets

MAX_MODEL_DOWNLOAD_BYTES = 256 * 1024 * 1024


@dataclass
class ModelingRequest:
    provider: str = "rodin_cli"  # "rodin_cli" | "hunyuan3d" | "tripo3d" | "meshy" | "generic_http"
    action: str = "generate"  # provider-specific action, e.g. "generate" | "rapid" | "bang" | "rigging"
    images: list[Path] = field(default_factory=list)
    prompt: str = ""
    tier: str = "Gen-2.5-High"
    mesh_mode: str = "Raw"
    source_external_id: str = ""
    bang_strength: int = 12
    bang_instruction: str = ""
    # Optional HTTP BYOK endpoint overrides (never store raw tokens here)
    submit_url: str = ""
    poll_url_template: str = ""
    api_key_env: str = "HELLO_3DNEKO_3D_API_KEY"
    extra_params: dict[str, Any] = field(default_factory=dict)


class ModelingProvider(Protocol):
    id: str
    name: str

    def probe(self) -> dict[str, Any]: ...
    def verify_connection(self, timeout: float = 10.0) -> dict[str, Any]: ...
    def submit(self, req: ModelingRequest) -> dict[str, Any]: ...
    def poll(self, external_id: str, req: ModelingRequest) -> dict[str, Any]: ...
    def download(self, external_id: str, out_dir: Path, req: ModelingRequest) -> dict[str, Any]: ...


def _download_binary_asset(url: str, dst: Path, *, headers: dict[str, str] | None = None, timeout: int = 120) -> dict[str, Any]:
    http_req = urllib.request.Request(url, method="GET", headers=headers or {})
    try:
        with urllib.request.urlopen(http_req, timeout=timeout) as resp:
            blob = resp.read(MAX_MODEL_DOWNLOAD_BYTES + 1)
            if len(blob) > MAX_MODEL_DOWNLOAD_BYTES:
                raise PaidCallGuardError(f"Downloaded asset '{dst.name}' exceeds size limit")
    except PaidCallGuardError:
        raise
    except (urllib.error.URLError, OSError) as exc:
        raise PaidCallGuardError(redact_secrets(f"3D asset download failed: {exc}")) from None
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(blob)
    return {"name": dst.name, "path": str(dst), "bytes": dst.stat().st_size}


def _read_image_b64(img: Path) -> tuple[str, str]:
    p = Path(img).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Missing input image for 3D generation: {img}")
    mime, _ = mimetypes.guess_type(str(p))
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return mime, b64


def _build_multipart_file_body(field_name: str, file_path: Path) -> tuple[str, bytes]:
    p = Path(file_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Missing input image for upload: {file_path}")
    mime, _ = mimetypes.guess_type(str(p))
    if not mime:
        mime = "application/octet-stream"
    boundary = f"----Hello3DNekoBoundary{uuid.uuid4().hex}"
    safe_name = p.name.replace('"', "_")
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{safe_name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return f"multipart/form-data; boundary={boundary}", head + p.read_bytes() + tail


def _exec_hyper3d(cmd_name: str, args: list[str], timeout: int = 120) -> dict[str, Any]:
    prefix = ["cmd", "/c", cmd_name] if os.name == "nt" else [cmd_name]
    cmd = prefix + ["--output", "json"] + args
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        detail = redact_secrets(f"{proc.stdout[:400]} {proc.stderr[:400]}".strip())
        raise PaidCallGuardError(f"hyper3d failed ({proc.returncode}): {detail}")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise PaidCallGuardError(f"hyper3d returned non-JSON output: {exc}") from None
    if not isinstance(data, dict):
        raise PaidCallGuardError("hyper3d returned non-object JSON payload")
    return data


class RodinCliProvider:
    """Hyper3D Rodin CLI adapter reusing the repo's exact flag conventions."""

    id = "rodin_cli"
    name = "Hyper3D Rodin CLI (BYOK)"

    def __init__(self, hyper3d_cmd: str = DEFAULT_HYPER3D_CMD) -> None:
        self.hyper3d_cmd = hyper3d_cmd

    def probe(self) -> dict[str, Any]:
        found = shutil.which(self.hyper3d_cmd) or (self.hyper3d_cmd if Path(self.hyper3d_cmd).is_file() else "")
        return {
            "id": self.id,
            "name": self.name,
            "name_zh": "Hyper3D Rodin CLI",
            "name_en": "Hyper3D Rodin CLI",
            "vendor": "Hyper3D",
            "kind": "cli",
            "available": bool(found),
            "executable_label": Path(found).name if found else "not installed",
            "actions": ["generate", "bang", "rigging"],
            "supports_multiview": True,
            "env_hint": "HELLO_3DNEKO_HYPER3D_CMD (hyper3d CLI)",
            "description": "Local Hyper3D Rodin CLI (Gen-2.5 / BANG / Shell Rigging) with idempotent generation_id.",
        }

    def verify_connection(self, timeout: float = 10.0) -> dict[str, Any]:
        t0 = time.perf_counter()
        found = shutil.which(self.hyper3d_cmd) or (self.hyper3d_cmd if Path(self.hyper3d_cmd).is_file() else "")
        if not found:
            return {
                "ok": False,
                "verified": False,
                "status": "missing_credentials",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": self.hyper3d_cmd,
                "message": "未在本机 PATH 或指定路径检测到 hyper3d CLI 可执行文件。",
            }
        prefix = ["cmd", "/c", found] if os.name == "nt" else [found]
        try:
            proc = subprocess.run(
                prefix + ["--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(2.0, float(timeout)),
                check=False,
            )
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            out = redact_secrets((proc.stdout or proc.stderr or "").strip())[:160]
            if proc.returncode == 0:
                return {
                    "ok": True,
                    "verified": True,
                    "status": "ok",
                    "check_scope": "local_cli",
                    "provider": self.id,
                    "latency_ms": ms,
                    "endpoint": Path(found).name,
                    "message": f"Hyper3D CLI 可正常启动（{out or 'version ok'}；云端余额与额度在实机提交时校验）。",
                }
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "latency_ms": ms,
                "endpoint": Path(found).name,
                "message": f"Hyper3D CLI 启动异常（退出码 {proc.returncode}）：{out or '无输出'}",
            }
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": Path(found).name,
                "message": redact_secrets(f"Hyper3D CLI 探活失败：{exc}"),
            }

    def submit(self, req: ModelingRequest) -> dict[str, Any]:
        if req.action == "generate":
            if not req.images and not req.prompt.strip():
                raise ValueError("Rodin generate requires at least one image or a text prompt")
            args = [
                "generate",
                "--tier", req.tier,
                "--mesh-mode", req.mesh_mode,
                "--texture-delight",
                "--format", "glb",
            ]
            if req.prompt.strip():
                args.extend(["--prompt", req.prompt.strip()])
            for img in req.images:
                p = Path(img).resolve()
                if not p.is_file():
                    raise FileNotFoundError(f"Missing input image for 3D generation: {img}")
                args.extend(["--image", str(p)])
        elif req.action == "bang":
            if not req.source_external_id.strip():
                raise ValueError("Rodin 'bang' requires source_external_id from a completed generate job")
            args = ["bang", req.source_external_id.strip(), "--strength", str(req.bang_strength), "--format", "glb"]
            if req.bang_instruction.strip():
                args.extend(["--instruction", req.bang_instruction.strip()])
        elif req.action == "rigging":
            if not req.source_external_id.strip():
                raise ValueError("Rodin 'rigging' requires source_external_id from a completed generate job")
            args = [
                "rigging",
                req.source_external_id.strip(),
                "--bone-template", "human",
                "--skinning-method", "shell",
                "--format", "glb",
            ]
        else:
            raise ValueError(f"Unsupported Rodin action: {req.action}")

        resp = _exec_hyper3d(self.hyper3d_cmd, args, timeout=120)
        gid = str(resp.get("generation_id") or resp.get("id") or "").strip()
        if not gid:
            raise PaidCallGuardError("Rodin submit response did not include generation_id")
        return {"external_id": gid, "status": str(resp.get("status") or "queued")}

    def poll(self, external_id: str, req: ModelingRequest) -> dict[str, Any]:
        del req
        resp = _exec_hyper3d(self.hyper3d_cmd, ["poll", external_id, "--timeout", "20"], timeout=45)
        raw_status = str(resp.get("status") or "running").lower()
        if raw_status in ("completed", "succeeded", "done"):
            return {"status": "completed", "phase": "ready_to_download", "percent": 90, "detail": "Remote 3D mesh ready"}
        if raw_status in ("failed", "error", "cancelled"):
            return {"status": "failed", "phase": raw_status, "percent": 0, "detail": str(resp.get("message") or raw_status)}
        pct = resp.get("progress")
        pct_val = int(pct) if isinstance(pct, (int, float)) and 0 <= pct <= 100 else 45
        return {"status": "running", "phase": raw_status, "percent": pct_val, "detail": f"Rodin {raw_status}"}

    def download(self, external_id: str, out_dir: Path, req: ModelingRequest) -> dict[str, Any]:
        del req
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        res = _exec_hyper3d(self.hyper3d_cmd, ["result", external_id], timeout=60)
        files_out: list[dict[str, Any]] = []
        primary_asset = ""
        for item in res.get("files") or []:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            fname = Path(str(item.get("name") or "model.glb")).name
            dst = out_dir / fname
            rec = _download_binary_asset(str(item["url"]), dst, timeout=120)
            files_out.append(rec)
            if not primary_asset and fname.lower().endswith((".glb", ".gltf", ".blend")):
                primary_asset = str(dst)
        return {"files": files_out, "primary_asset": primary_asset}


def _tc3_sign_headers(
    *,
    secret_id: str,
    secret_key: str,
    service: str,
    host: str,
    action: str,
    version: str,
    region: str,
    payload_bytes: bytes,
    timestamp: int | None = None,
) -> dict[str, str]:
    """Pure-stdlib Tencent Cloud Signature v3 (TC3-HMAC-SHA256) request headers."""
    ts = int(timestamp if timestamp is not None else dt.datetime.now(dt.timezone.utc).timestamp())
    date = dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%d")
    content_type = "application/json; charset=utf-8"
    canonical_headers = f"content-type:{content_type}\nhost:{host}\nx-tc-action:{action.lower()}\n"
    signed_headers = "content-type;host;x-tc-action"
    hashed_payload = hashlib.sha256(payload_bytes).hexdigest()
    canonical_request = f"POST\n/\n\n{canonical_headers}\n{signed_headers}\n{hashed_payload}"

    credential_scope = f"{date}/{service}/tc3_request"
    string_to_sign = (
        f"TC3-HMAC-SHA256\n{ts}\n{credential_scope}\n"
        f"{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
    )

    def _hmac(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    secret_date = _hmac(f"TC3{secret_key}".encode("utf-8"), date)
    secret_service = _hmac(secret_date, service)
    secret_signing = _hmac(secret_service, "tc3_request")
    signature = hmac.new(secret_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    authorization = (
        f"TC3-HMAC-SHA256 Credential={secret_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return {
        "Authorization": authorization,
        "Content-Type": content_type,
        "Host": host,
        "X-TC-Action": action,
        "X-TC-Version": version,
        "X-TC-Timestamp": str(ts),
        "X-TC-Region": region,
    }


class Hunyuan3DProvider:
    """Tencent Cloud Hunyuan3D OpenAPI 3.0 adapter (ai3d.tencentcloudapi.com, v2025-05-13)."""

    id = "hunyuan3d"
    name = "Tencent Hunyuan3D Cloud (BYOK)"
    service = "ai3d"
    api_version = "2025-05-13"

    def _credentials(self) -> tuple[str, str]:
        sid = (
            os.environ.get("TENCENTCLOUD_SECRET_ID", "").strip()
            or os.environ.get("HUNYUAN3D_SECRET_ID", "").strip()
        )
        skey = (
            os.environ.get("TENCENTCLOUD_SECRET_KEY", "").strip()
            or os.environ.get("HUNYUAN3D_SECRET_KEY", "").strip()
        )
        return sid, skey

    def _endpoint_and_region(self, req: ModelingRequest | None = None) -> tuple[str, str, str]:
        raw = (
            (req.submit_url.strip() if req else "")
            or os.environ.get("HUNYUAN3D_ENDPOINT", "").strip()
            or "https://ai3d.tencentcloudapi.com"
        )
        if not raw.startswith(("http://", "https://")):
            raw = "https://" + raw
        parsed = urllib.parse.urlparse(raw)
        host = parsed.netloc or "ai3d.tencentcloudapi.com"
        url = f"{parsed.scheme}://{host}{parsed.path or '/'}"
        region = os.environ.get("HUNYUAN3D_REGION", "").strip() or "ap-guangzhou"
        return url, host, region

    def probe(self) -> dict[str, Any]:
        sid, skey = self._credentials()
        _, host, region = self._endpoint_and_region()
        ready = bool(sid and skey)
        return {
            "id": self.id,
            "name": self.name,
            "name_zh": "腾讯混元 3D (Hunyuan3D)",
            "name_en": "Tencent Hunyuan3D",
            "vendor": "Tencent Cloud",
            "kind": "http",
            "available": ready,
            "executable_label": f"{region}" if ready else "key not set",
            "actions": ["generate", "rapid"],
            "supports_multiview": True,
            "env_hint": "TENCENTCLOUD_SECRET_ID + TENCENTCLOUD_SECRET_KEY",
            "endpoint": host,
            "description": (
                "Tencent Cloud Hunyuan3D Pro/Rapid API (ai3d 2025-05-13, pure-stdlib TC3 signing). "
                "Supports multi-view turnaround, single image, and text-to-3D."
            ),
        }

    def verify_connection(self, timeout: float = 10.0) -> dict[str, Any]:
        """Real, non-billable TC3 auth + network verification via read-only QueryHunyuanTo3DProJob."""
        t0 = time.perf_counter()
        sid, skey = self._credentials()
        url, host, region = self._endpoint_and_region()
        if not sid or not skey:
            return {
                "ok": False,
                "verified": False,
                "status": "missing_credentials",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": host,
                "message": "尚未配置完整的腾讯云 SecretId 与 SecretKey。",
            }
        payload_bytes = json.dumps(
            {"JobId": "00000000-0000-0000-0000-000000000000"},
            separators=(",", ":"),
        ).encode("utf-8")
        headers = _tc3_sign_headers(
            secret_id=sid,
            secret_key=skey,
            service=self.service,
            host=host,
            action="QueryHunyuanTo3DProJob",
            version=self.api_version,
            region=region,
            payload_bytes=payload_bytes,
        )
        http_req = urllib.request.Request(url, data=payload_bytes, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(http_req, timeout=max(2.0, float(timeout))) as resp:
                http_status = getattr(resp, "status", 200)
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            raw = ""
            try:
                raw = redact_secrets(exc.read().decode("utf-8", errors="replace")[:200])
            except Exception:
                pass
            st = "auth_error" if exc.code in (401, 403) else "network_error"
            return {
                "ok": False,
                "verified": False,
                "status": st,
                "provider": self.id,
                "http_status": exc.code,
                "latency_ms": ms,
                "endpoint": host,
                "message": redact_secrets(f"混元 3D 接口返回 HTTP {exc.code}：{raw or exc.reason}"),
            }
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": host,
                "message": redact_secrets(f"无法连接到混元 3D 接口 ({host})：{exc}"),
            }

        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        response = data.get("Response") if isinstance(data, dict) else None
        if not isinstance(response, dict):
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "http_status": http_status,
                "latency_ms": ms,
                "endpoint": host,
                "message": "混元 3D 返回结构异常，请检查自定义接口域名配置。",
            }
        err = response.get("Error")
        if isinstance(err, dict):
            code = str(err.get("Code") or "")
            msg = redact_secrets(str(err.get("Message") or code))
            if code.startswith("AuthFailure") or code in (
                "UnauthorizedOperation",
                "FailedOperation.AccountArrears",
                "InvalidCredential",
            ):
                return {
                    "ok": False,
                    "verified": False,
                    "status": "auth_error",
                    "provider": self.id,
                    "http_status": http_status,
                    "error_code": code,
                    "latency_ms": ms,
                    "endpoint": host,
                    "message": f"混元 3D 密钥鉴权失败（{code}）：{msg}",
                }
            if code.startswith("InternalError"):
                return {
                    "ok": False,
                    "verified": False,
                    "status": "network_error",
                    "provider": self.id,
                    "http_status": http_status,
                    "error_code": code,
                    "latency_ms": ms,
                    "endpoint": host,
                    "message": f"混元 3D 服务端错误（{code}）：{msg}",
                }
            # Non-auth business errors on dummy JobId (e.g. ResourceNotFound / InvalidParameterValue)
            # prove TC3 signature & account authorization succeeded with zero billing.
            return {
                "ok": True,
                "verified": True,
                "status": "ok",
                "provider": self.id,
                "http_status": http_status,
                "latency_ms": ms,
                "endpoint": host,
                "region": region,
                "message": f"腾讯云混元 3D 实测连通（TC3 密钥鉴权通过 · 地域 {region} · 零扣费只读校验）。",
            }
        return {
            "ok": True,
            "verified": True,
            "status": "ok",
            "provider": self.id,
            "http_status": http_status,
            "latency_ms": ms,
            "endpoint": host,
            "region": region,
            "message": f"腾讯云混元 3D 实测连通（TC3 密钥鉴权通过 · 地域 {region}）。",
        }

    def _call_tc3(self, action: str, body: dict[str, Any], req: ModelingRequest, *, timeout: int = 60) -> dict[str, Any]:
        sid, skey = self._credentials()
        if not sid or not skey:
            raise PaidCallGuardError(
                "Missing Tencent Cloud credentials. Set TENCENTCLOUD_SECRET_ID and TENCENTCLOUD_SECRET_KEY."
            )
        url, host, region = self._endpoint_and_region(req)
        payload_bytes = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = _tc3_sign_headers(
            secret_id=sid,
            secret_key=skey,
            service=self.service,
            host=host,
            action=action,
            version=self.api_version,
            region=region,
            payload_bytes=payload_bytes,
        )
        http_req = urllib.request.Request(url, data=payload_bytes, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(http_req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"Hunyuan3D {action} failed (zero auto-retry): {exc}")) from None
        response = data.get("Response") if isinstance(data, dict) else None
        if not isinstance(response, dict):
            raise PaidCallGuardError(f"Hunyuan3D {action} returned unexpected response structure")
        if response.get("Error"):
            err = response["Error"]
            code = err.get("Code", "Error")
            msg = err.get("Message", str(err))
            raise PaidCallGuardError(redact_secrets(f"Hunyuan3D {action} error ({code}): {msg}"))
        return response

    def submit(self, req: ModelingRequest) -> dict[str, Any]:
        is_rapid = str(req.action or "generate").strip().lower() == "rapid"
        tc_action = "SubmitHunyuanTo3DRapidJob" if is_rapid else "SubmitHunyuanTo3DProJob"
        body: dict[str, Any] = {}
        if req.images:
            _, front_b64 = _read_image_b64(req.images[0])
            body["ImageBase64"] = front_b64
            if not is_rapid and len(req.images) >= 2:
                # Map remaining turnaround slices onto MultiViewImages (left/back/right)
                view_types = ["left", "back", "right"]
                mv_list: list[dict[str, str]] = []
                for idx, img in enumerate(req.images[1:4]):
                    _, vb64 = _read_image_b64(img)
                    mv_list.append({"ViewType": view_types[idx], "ViewImageBase64": vb64})
                body["MultiViewImages"] = mv_list
        elif req.prompt.strip():
            body["Prompt"] = req.prompt.strip()
        else:
            raise ValueError("Hunyuan3D requires at least one image or a text prompt")

        if is_rapid:
            body["ResultFormat"] = "GLB"
        else:
            body["EnablePBR"] = True
        if req.extra_params:
            body.update(req.extra_params)

        resp = self._call_tc3(tc_action, body, req, timeout=60)
        job_id = str(resp.get("JobId") or "").strip()
        if not job_id:
            raise PaidCallGuardError("Hunyuan3D submit response missing JobId")
        prefix = "rapid" if is_rapid else "pro"
        return {"external_id": f"{prefix}:{job_id}", "status": "queued"}

    def _split_job_id(self, external_id: str) -> tuple[str, str]:
        if ":" in external_id:
            prefix, raw_id = external_id.split(":", 1)
            if prefix in ("pro", "rapid") and raw_id:
                return prefix, raw_id
        return "pro", external_id

    def poll(self, external_id: str, req: ModelingRequest) -> dict[str, Any]:
        mode, raw_id = self._split_job_id(external_id)
        tc_action = "QueryHunyuanTo3DRapidJob" if mode == "rapid" else "QueryHunyuanTo3DProJob"
        resp = self._call_tc3(tc_action, {"JobId": raw_id}, req, timeout=30)
        raw_status = str(resp.get("Status") or "RUN").upper()
        if raw_status == "DONE":
            files = resp.get("ResultFile3Ds") or []
            dl_url = ""
            for item in files:
                if isinstance(item, dict) and str(item.get("Type") or "").upper() == "GLB" and item.get("Url"):
                    dl_url = str(item["Url"])
                    break
            if not dl_url and files and isinstance(files[0], dict):
                dl_url = str(files[0].get("Url") or "")
            return {
                "status": "completed",
                "phase": "ready_to_download",
                "percent": 92,
                "detail": "Hunyuan3D asset ready",
                "download_url": dl_url,
                "result_files": files,
            }
        if raw_status in ("FAIL", "FAILED"):
            detail = str(resp.get("ErrorMessage") or resp.get("ErrorCode") or raw_status)
            return {"status": "failed", "phase": "failed", "percent": 0, "detail": detail}
        pct = 25 if raw_status == "WAIT" else 55
        return {"status": "running", "phase": raw_status.lower(), "percent": pct, "detail": f"Hunyuan3D {raw_status}"}

    def download(self, external_id: str, out_dir: Path, req: ModelingRequest) -> dict[str, Any]:
        polled = self.poll(external_id, req)
        dl_url = str(polled.get("download_url") or "").strip()
        if not dl_url:
            raise PaidCallGuardError("Hunyuan3D query response did not provide a GLB download URL")
        _, raw_id = self._split_job_id(external_id)
        dst = Path(out_dir) / f"hunyuan3d_{raw_id}.glb"
        rec = _download_binary_asset(dl_url, dst, timeout=120)
        return {"files": [rec], "primary_asset": rec["path"]}


class Tripo3DProvider:
    """Tripo3D OpenAPI v3 adapter (https://openapi.tripo3d.ai/v3)."""

    id = "tripo3d"
    name = "Tripo3D API v3 (BYOK)"

    def _api_key(self) -> str:
        return (
            os.environ.get("TRIPO3D_API_KEY", "").strip()
            or os.environ.get("TRIPO_API_KEY", "").strip()
        )

    def _base_url(self, req: ModelingRequest | None = None) -> str:
        return (
            (req.submit_url.strip() if req else "")
            or os.environ.get("TRIPO3D_API_BASE", "").strip()
            or "https://openapi.tripo3d.ai/v3"
        ).rstrip("/")

    def _model_version(self) -> str:
        return os.environ.get("TRIPO3D_MODEL", "").strip() or "v3.1-20260211"

    def probe(self) -> dict[str, Any]:
        key_set = bool(self._api_key())
        return {
            "id": self.id,
            "name": self.name,
            "name_zh": "Tripo3D 开放平台 (v3)",
            "name_en": "Tripo3D OpenAPI v3",
            "vendor": "Tripo3D",
            "kind": "http",
            "available": key_set,
            "executable_label": self._model_version() if key_set else "key not set",
            "actions": ["generate"],
            "supports_multiview": True,
            "env_hint": "TRIPO3D_API_KEY",
            "endpoint": self._base_url(),
            "description": (
                "Tripo3D OpenAPI v3 (/files upload + /generation/multiview-to-model, "
                "image-to-model, text-to-model, and /tasks/{id} polling)."
            ),
        }

    def verify_connection(self, timeout: float = 10.0) -> dict[str, Any]:
        """Real, non-billable Tripo3D key verification via GET /user/balance (or dummy task lookup)."""
        t0 = time.perf_counter()
        token = self._api_key()
        base = self._base_url()
        if not token:
            return {
                "ok": False,
                "verified": False,
                "status": "missing_credentials",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": base,
                "message": "尚未配置 TRIPO3D_API_KEY。",
            }

        def _probe_get(url: str) -> tuple[int, dict[str, Any] | None, str]:
            req = urllib.request.Request(url, method="GET", headers={"Authorization": f"Bearer {token}"})
            try:
                with urllib.request.urlopen(req, timeout=max(2.0, float(timeout))) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    parsed = json.loads(raw) if raw.strip() else {}
                    return getattr(resp, "status", 200), parsed if isinstance(parsed, dict) else {}, ""
            except urllib.error.HTTPError as exc:
                raw = ""
                try:
                    raw = exc.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
                parsed_err = None
                try:
                    parsed_err = json.loads(raw) if raw.strip() else None
                except Exception:
                    parsed_err = None
                return exc.code, parsed_err if isinstance(parsed_err, dict) else None, redact_secrets(raw[:200] or str(exc.reason))

        try:
            code, body, err_text = _probe_get(f"{base}/user/balance")
            if code == 404:
                code, body, err_text = _probe_get(f"{base}/tasks/00000000-0000-0000-0000-000000000000")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": base,
                "message": redact_secrets(f"无法连接到 Tripo3D 接口 ({base})：{exc}"),
            }

        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if code in (401, 403):
            return {
                "ok": False,
                "verified": False,
                "status": "auth_error",
                "provider": self.id,
                "http_status": code,
                "latency_ms": ms,
                "endpoint": base,
                "message": f"Tripo3D API Key 无效或无权限（HTTP {code}）：{err_text}",
            }
        if 200 <= code < 300:
            bal = (body or {}).get("data", {}).get("balance") if isinstance((body or {}).get("data"), dict) else None
            bal_txt = f" · 可用余额 {bal}" if bal is not None else ""
            return {
                "ok": True,
                "verified": True,
                "status": "ok",
                "provider": self.id,
                "http_status": code,
                "latency_ms": ms,
                "endpoint": base,
                "message": f"Tripo3D 实测连通（API Key 鉴权通过{bal_txt}）。",
            }
        if code in (400, 404) and isinstance(body, dict):
            msg_low = json.dumps(body, ensure_ascii=False).lower()
            if any(tok in msg_low for tok in ("unauthorized", "invalid api", "invalid key", "token", "forbidden")):
                return {
                    "ok": False,
                    "verified": False,
                    "status": "auth_error",
                    "provider": self.id,
                    "http_status": code,
                    "latency_ms": ms,
                    "endpoint": base,
                    "message": f"Tripo3D 密钥鉴权失败（HTTP {code}）：{err_text}",
                }
            return {
                "ok": True,
                "verified": True,
                "status": "ok",
                "provider": self.id,
                "http_status": code,
                "latency_ms": ms,
                "endpoint": base,
                "message": "Tripo3D 实测连通（只读查询鉴权通过，零扣费）。",
            }
        return {
            "ok": False,
            "verified": False,
            "status": "network_error",
            "provider": self.id,
            "http_status": code,
            "latency_ms": ms,
            "endpoint": base,
            "message": f"Tripo3D 接口返回异常状态 HTTP {code}：{err_text}",
        }

    def _upload_file(self, base: str, token: str, img_path: Path) -> str:
        content_type, body = _build_multipart_file_body("file", img_path)
        http_req = urllib.request.Request(
            f"{base}/files",
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": content_type},
        )
        try:
            with urllib.request.urlopen(http_req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"Tripo3D file upload failed (zero auto-retry): {exc}")) from None
        file_token = str(((data.get("data") or {}).get("file_token") or data.get("file_token") or "")).strip()
        if not file_token:
            raise PaidCallGuardError("Tripo3D /files response missing data.file_token")
        return file_token

    def submit(self, req: ModelingRequest) -> dict[str, Any]:
        token = self._api_key()
        if not token:
            raise PaidCallGuardError("Missing Tripo3D API key. Set TRIPO3D_API_KEY.")
        base = self._base_url(req)
        model_ver = str((req.extra_params or {}).get("model") or self._model_version())

        if len(req.images) >= 2:
            tokens = [self._upload_file(base, token, img) for img in req.images[:4]]
            endpoint = f"{base}/generation/multiview-to-model"
            payload: dict[str, Any] = {
                "model": model_ver,
                "inputs": [{"file_token": ft} for ft in tokens],
                "texture": True,
                "pbr": True,
            }
        elif len(req.images) == 1:
            ft = self._upload_file(base, token, req.images[0])
            endpoint = f"{base}/generation/image-to-model"
            payload = {
                "model": model_ver,
                "input": {"type": "file_token", "file_token": ft},
                "texture": True,
                "pbr": True,
            }
        elif req.prompt.strip():
            endpoint = f"{base}/generation/text-to-model"
            payload = {
                "model": model_ver,
                "prompt": req.prompt.strip(),
                "texture": True,
                "pbr": True,
            }
        else:
            raise ValueError("Tripo3D requires at least one image or a text prompt")

        if req.extra_params:
            payload.update(req.extra_params)

        http_req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(http_req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"Tripo3D submit failed (zero auto-retry): {exc}")) from None
        task_id = str(((data.get("data") or {}).get("task_id") or data.get("task_id") or "")).strip()
        if not task_id:
            raise PaidCallGuardError("Tripo3D submit response missing data.task_id")
        return {"external_id": task_id, "status": "queued"}

    def poll(self, external_id: str, req: ModelingRequest) -> dict[str, Any]:
        token = self._api_key()
        if not token:
            raise PaidCallGuardError("Missing Tripo3D API key. Set TRIPO3D_API_KEY.")
        base = self._base_url(req)
        http_req = urllib.request.Request(
            f"{base}/tasks/{urllib.parse.quote(external_id, safe='')}",
            method="GET",
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(http_req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"Tripo3D poll failed: {exc}")) from None

        task = data.get("data") if isinstance(data.get("data"), dict) else data
        raw_status = str(task.get("status") or "running").lower()
        pct = task.get("progress")
        pct_val = int(pct) if isinstance(pct, (int, float)) and 0 <= pct <= 100 else 50
        if raw_status in ("success", "succeeded", "completed"):
            out = task.get("output") or {}
            dl_url = str(
                out.get("pbr_model")
                or out.get("model_url")
                or out.get("model")
                or out.get("base_model")
                or ""
            )
            return {
                "status": "completed",
                "phase": "ready_to_download",
                "percent": 92,
                "detail": "Tripo3D asset ready",
                "download_url": dl_url,
            }
        if raw_status in ("failed", "cancelled", "banned", "expired"):
            return {"status": "failed", "phase": raw_status, "percent": 0, "detail": str(task.get("message") or raw_status)}
        return {"status": "running", "phase": raw_status, "percent": pct_val, "detail": f"Tripo3D {raw_status}"}

    def download(self, external_id: str, out_dir: Path, req: ModelingRequest) -> dict[str, Any]:
        polled = self.poll(external_id, req)
        dl_url = str(polled.get("download_url") or "").strip()
        if not dl_url:
            raise PaidCallGuardError("Tripo3D task response did not include output.model_url")
        dst = Path(out_dir) / f"tripo3d_{external_id}.glb"
        rec = _download_binary_asset(dl_url, dst, timeout=120)
        return {"files": [rec], "primary_asset": rec["path"]}


class MeshyProvider:
    """Meshy OpenAPI v2 adapter (https://api.meshy.ai/openapi/v2)."""

    id = "meshy"
    name = "Meshy API v2 (BYOK)"

    def _api_key(self) -> str:
        return os.environ.get("MESHY_API_KEY", "").strip()

    def _headers(self, token: str) -> dict[str, str]:
        # The User-Agent names this app to Meshy instead of urllib's default.
        return {"Authorization": f"Bearer {token}", "User-Agent": "hello-3dneko"}

    def _base_url(self, req: ModelingRequest | None = None) -> str:
        return (
            (req.submit_url.strip() if req else "")
            or os.environ.get("MESHY_API_BASE", "").strip()
            or "https://api.meshy.ai"
        ).rstrip("/")

    def _ai_model(self) -> str:
        return os.environ.get("MESHY_AI_MODEL", "").strip() or "latest"

    def probe(self) -> dict[str, Any]:
        key_set = bool(self._api_key())
        return {
            "id": self.id,
            "name": self.name,
            "name_zh": "Meshy 3D (OpenAPI v2)",
            "name_en": "Meshy OpenAPI v2",
            "vendor": "Meshy",
            "kind": "http",
            "available": key_set,
            "executable_label": self._ai_model() if key_set else "key not set",
            "actions": ["generate"],
            "supports_multiview": True,
            "env_hint": "MESHY_API_KEY",
            "endpoint": self._base_url(),
            "description": "Meshy OpenAPI v2 (multi-image-to-3d, image-to-3d, and text-to-3d with PBR GLB export).",
        }

    def verify_connection(self, timeout: float = 10.0) -> dict[str, Any]:
        """Real, non-billable Meshy key verification via GET /openapi/v2/tasks?page_num=1&page_size=1."""
        t0 = time.perf_counter()
        token = self._api_key()
        base = self._base_url()
        if not token:
            return {
                "ok": False,
                "verified": False,
                "status": "missing_credentials",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": base,
                "message": "尚未配置 MESHY_API_KEY。",
            }
        url = f"{base}/openapi/v2/tasks?page_num=1&page_size=1"
        req = urllib.request.Request(url, method="GET", headers=self._headers(token))
        try:
            with urllib.request.urlopen(req, timeout=max(2.0, float(timeout))) as resp:
                code = getattr(resp, "status", 200)
                resp.read(4096)
        except urllib.error.HTTPError as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            raw = ""
            try:
                raw = redact_secrets(exc.read().decode("utf-8", errors="replace")[:200])
            except Exception:
                pass
            st = "auth_error" if exc.code in (401, 403) else "network_error"
            return {
                "ok": False,
                "verified": False,
                "status": st,
                "provider": self.id,
                "http_status": exc.code,
                "latency_ms": ms,
                "endpoint": base,
                "message": (
                    f"Meshy API Key 无效或无权限（HTTP {exc.code}）：{raw or exc.reason}"
                    if st == "auth_error"
                    else f"Meshy 接口返回 HTTP {exc.code}：{raw or exc.reason}"
                ),
            }
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": base,
                "message": redact_secrets(f"无法连接到 Meshy 接口 ({base})：{exc}"),
            }
        return {
            "ok": True,
            "verified": True,
            "status": "ok",
            "provider": self.id,
            "http_status": code,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "endpoint": base,
            "message": "Meshy 实测连通（API Key 鉴权通过，零扣费只读校验）。",
        }

    def submit(self, req: ModelingRequest) -> dict[str, Any]:
        token = self._api_key()
        if not token:
            raise PaidCallGuardError("Missing Meshy API key. Set MESHY_API_KEY.")
        base = self._base_url(req)
        ai_model = str((req.extra_params or {}).get("ai_model") or self._ai_model())

        if len(req.images) >= 2:
            route = "multi-image-to-3d"
            uris = []
            for img in req.images[:4]:
                mime, b64 = _read_image_b64(img)
                uris.append(f"data:{mime};base64,{b64}")
            payload: dict[str, Any] = {
                "image_urls": uris,
                "ai_model": ai_model,
                "should_texture": True,
                "texture_model": "meshy-7",
                "enable_pbr": True,
            }
        elif len(req.images) == 1:
            route = "image-to-3d"
            mime, b64 = _read_image_b64(req.images[0])
            payload = {
                "image_url": f"data:{mime};base64,{b64}",
                "ai_model": ai_model,
                "should_texture": True,
                "texture_model": "meshy-7",
                "enable_pbr": True,
            }
        elif req.prompt.strip():
            route = "text-to-3d"
            payload = {
                "prompt": req.prompt.strip(),
                "ai_model": ai_model,
                "should_texture": True,
                "texture_model": "meshy-7",
                "enable_pbr": True,
            }
        else:
            raise ValueError("Meshy requires at least one image or a text prompt")

        if req.extra_params:
            payload.update(req.extra_params)

        http_req = urllib.request.Request(
            f"{base}/openapi/v2/{route}",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={**self._headers(token), "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(http_req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"Meshy submit failed (zero auto-retry): {exc}")) from None
        task_id = str(data.get("result") or data.get("id") or data.get("task_id") or "").strip()
        if not task_id:
            raise PaidCallGuardError("Meshy submit response missing result task id")
        return {"external_id": f"{route}:{task_id}", "status": "queued"}

    def _split_route_id(self, external_id: str) -> tuple[str, str]:
        if ":" in external_id:
            route, raw_id = external_id.split(":", 1)
            if route in ("multi-image-to-3d", "image-to-3d", "text-to-3d") and raw_id:
                return route, raw_id
        return "image-to-3d", external_id

    def poll(self, external_id: str, req: ModelingRequest) -> dict[str, Any]:
        token = self._api_key()
        if not token:
            raise PaidCallGuardError("Missing Meshy API key. Set MESHY_API_KEY.")
        base = self._base_url(req)
        _, raw_id = self._split_route_id(external_id)
        http_req = urllib.request.Request(
            f"{base}/openapi/v2/tasks/{urllib.parse.quote(raw_id, safe='')}",
            method="GET",
            headers=self._headers(token),
        )
        try:
            with urllib.request.urlopen(http_req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"Meshy poll failed: {exc}")) from None

        raw_status = str(data.get("status") or "IN_PROGRESS").upper()
        pct = data.get("progress")
        pct_val = int(pct) if isinstance(pct, (int, float)) and 0 <= pct <= 100 else 50
        if raw_status == "SUCCEEDED":
            model_urls = (data.get("output") or {}).get("model_urls") or {}
            dl_url = str(model_urls.get("glb") or model_urls.get("fbx") or "")
            return {
                "status": "completed",
                "phase": "ready_to_download",
                "percent": 92,
                "detail": "Meshy 3D asset ready",
                "download_url": dl_url,
            }
        if raw_status in ("FAILED", "EXPIRED", "CANCELED", "CANCELLED"):
            err = data.get("task_error")
            detail = str((err.get("message") if isinstance(err, dict) else err) or raw_status)
            return {"status": "failed", "phase": raw_status.lower(), "percent": 0, "detail": detail}
        return {"status": "running", "phase": raw_status.lower(), "percent": pct_val, "detail": f"Meshy {raw_status}"}

    def download(self, external_id: str, out_dir: Path, req: ModelingRequest) -> dict[str, Any]:
        polled = self.poll(external_id, req)
        dl_url = str(polled.get("download_url") or "").strip()
        if not dl_url:
            raise PaidCallGuardError("Meshy task response did not include output.model_urls.glb")
        _, raw_id = self._split_route_id(external_id)
        dst = Path(out_dir) / f"meshy_{raw_id}.glb"
        rec = _download_binary_asset(dl_url, dst, timeout=120)
        return {"files": [rec], "primary_asset": rec["path"]}


class GenericHttp3DProvider:
    """Open BYOK HTTP adapter for self-hosted Hunyuan3D-2 / Trellis / ComfyUI 3D services."""

    id = "generic_http"
    name = "Open HTTP / Self-Hosted 3D API"

    def probe(self) -> dict[str, Any]:
        submit_url = os.environ.get("HELLO_3DNEKO_3D_SUBMIT_URL", "").strip()
        poll_tpl = os.environ.get("HELLO_3DNEKO_3D_POLL_URL", "").strip()
        key_set = bool(os.environ.get("HELLO_3DNEKO_3D_API_KEY", "").strip())
        return {
            "id": self.id,
            "name": self.name,
            "name_zh": "自建 / 开放 HTTP 3D 接口",
            "name_en": "Open HTTP / Local 3D API",
            "vendor": "Custom HTTP",
            "kind": "http",
            "available": bool(submit_url),
            "executable_label": "configured" if submit_url else "env not set",
            "actions": ["generate"],
            "supports_multiview": True,
            "env_hint": "HELLO_3DNEKO_3D_SUBMIT_URL + POLL_URL",
            "key_configured": key_set,
            "poll_configured": bool(poll_tpl),
            "description": (
                "Generic JSON HTTP adapter for local Hunyuan3D-2, Trellis, or custom 3D servers. "
                "Set HELLO_3DNEKO_3D_SUBMIT_URL, HELLO_3DNEKO_3D_POLL_URL (with {id}), and HELLO_3DNEKO_3D_API_KEY."
            ),
        }

    def verify_connection(self, timeout: float = 10.0) -> dict[str, Any]:
        """Real, non-billable connectivity & auth probe against custom HTTP 3D endpoint (never POSTs submit_url)."""
        t0 = time.perf_counter()
        submit_url = os.environ.get("HELLO_3DNEKO_3D_SUBMIT_URL", "").strip()
        if not submit_url:
            return {
                "ok": False,
                "verified": False,
                "status": "missing_credentials",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": "",
                "message": "尚未配置 HELLO_3DNEKO_3D_SUBMIT_URL。",
            }
        headers: dict[str, str] = {}
        token = os.environ.get("HELLO_3DNEKO_3D_API_KEY", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"

        parsed = urllib.parse.urlparse(submit_url)
        health_url = f"{parsed.scheme}://{parsed.netloc}/health" if parsed.scheme and parsed.netloc else submit_url

        def _try_req(url: str, method: str) -> tuple[int, str]:
            req = urllib.request.Request(url, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=max(2.0, float(timeout))) as resp:
                    resp.read(1024)
                    return getattr(resp, "status", 200), ""
            except urllib.error.HTTPError as exc:
                raw = ""
                try:
                    raw = redact_secrets(exc.read().decode("utf-8", errors="replace")[:160])
                except Exception:
                    pass
                return exc.code, raw or str(exc.reason)

        try:
            code, err_text = _try_req(submit_url, "HEAD")
            if code in (404, 405, 501) and health_url != submit_url:
                h_code, h_err = _try_req(health_url, "GET")
                if h_code in (401, 403) or (200 <= h_code < 400):
                    code, err_text = h_code, h_err
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return {
                "ok": False,
                "verified": False,
                "status": "network_error",
                "provider": self.id,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "endpoint": redact_secrets(submit_url),
                "message": redact_secrets(f"无法连接到自建 HTTP 3D 服务 ({submit_url})：{exc}"),
            }

        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if code in (401, 403):
            return {
                "ok": False,
                "verified": False,
                "status": "auth_error",
                "provider": self.id,
                "http_status": code,
                "latency_ms": ms,
                "endpoint": redact_secrets(submit_url),
                "message": f"自建 HTTP 3D 接口鉴权失败（HTTP {code}）：{err_text}",
            }
        if 200 <= code < 400 or code == 405:
            return {
                "ok": True,
                "verified": True,
                "status": "ok",
                "provider": self.id,
                "http_status": code,
                "latency_ms": ms,
                "endpoint": redact_secrets(submit_url),
                "message": f"自建 HTTP 3D 服务实测连通（HTTP {code}，未触发付费生成）。",
            }
        return {
            "ok": False,
            "verified": False,
            "status": "network_error",
            "provider": self.id,
            "http_status": code,
            "latency_ms": ms,
            "endpoint": redact_secrets(submit_url),
            "message": f"自建 HTTP 3D 服务返回 HTTP {code}：{err_text}",
        }

    def _headers(self, req: ModelingRequest) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key_env = req.api_key_env.strip() or "HELLO_3DNEKO_3D_API_KEY"
        token = os.environ.get(key_env, "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def submit(self, req: ModelingRequest) -> dict[str, Any]:
        url = req.submit_url.strip() or os.environ.get("HELLO_3DNEKO_3D_SUBMIT_URL", "").strip()
        if not url:
            raise ValueError("Missing submit_url or HELLO_3DNEKO_3D_SUBMIT_URL for generic_http provider")
        encoded_images: list[str] = []
        for img in req.images:
            mime, b64 = _read_image_b64(img)
            encoded_images.append(f"data:{mime};base64,{b64}")
        payload = {
            "action": req.action,
            "prompt": req.prompt,
            "images": encoded_images,
            "format": "glb",
            **req.extra_params,
        }
        http_req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers=self._headers(req),
        )
        try:
            with urllib.request.urlopen(http_req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"3D HTTP submit failed (zero auto-retry): {exc}")) from None
        ext_id = str(data.get("id") or data.get("task_id") or data.get("generation_id") or "").strip()
        if not ext_id:
            raise PaidCallGuardError("3D HTTP submit response missing id/task_id/generation_id")
        return {"external_id": ext_id, "status": str(data.get("status") or "queued")}

    def poll(self, external_id: str, req: ModelingRequest) -> dict[str, Any]:
        tpl = req.poll_url_template.strip() or os.environ.get("HELLO_3DNEKO_3D_POLL_URL", "").strip()
        if not tpl:
            raise ValueError("Missing poll_url_template or HELLO_3DNEKO_3D_POLL_URL")
        url = tpl.replace("{id}", external_id)
        http_req = urllib.request.Request(url, method="GET", headers=self._headers(req))
        try:
            with urllib.request.urlopen(http_req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise PaidCallGuardError(redact_secrets(f"3D HTTP poll failed: {exc}")) from None

        raw_status = str(data.get("status") or "running").lower()
        pct = data.get("progress")
        pct_val = int(pct) if isinstance(pct, (int, float)) and 0 <= pct <= 100 else 50
        if raw_status in ("completed", "succeeded", "done"):
            return {
                "status": "completed",
                "phase": "ready_to_download",
                "percent": 92,
                "detail": "Remote 3D asset ready",
                "download_url": str(data.get("glb_url") or data.get("model_url") or data.get("download_url") or ""),
            }
        if raw_status in ("failed", "error", "cancelled"):
            return {"status": "failed", "phase": raw_status, "percent": 0, "detail": str(data.get("error") or raw_status)}
        return {"status": "running", "phase": raw_status, "percent": pct_val, "detail": str(data.get("detail") or raw_status)}

    def download(self, external_id: str, out_dir: Path, req: ModelingRequest) -> dict[str, Any]:
        polled = self.poll(external_id, req)
        dl_url = str(polled.get("download_url") or "").strip()
        if not dl_url:
            raise PaidCallGuardError("3D HTTP poll response did not provide glb_url/model_url/download_url")
        dst = Path(out_dir) / f"{external_id}.glb"
        rec = _download_binary_asset(dl_url, dst, timeout=120)
        return {"files": [rec], "primary_asset": rec["path"]}


_PROVIDER_ALIASES: dict[str, str] = {
    "rodin": "rodin_cli",
    "hyper3d": "rodin_cli",
    "rodin_cli": "rodin_cli",
    "hunyuan": "hunyuan3d",
    "hunyuan3d": "hunyuan3d",
    "tencent": "hunyuan3d",
    "tripo": "tripo3d",
    "tripo3d": "tripo3d",
    "meshy": "meshy",
    "meshy3d": "meshy",
    "generic_http": "generic_http",
    "http": "generic_http",
    "local": "generic_http",
}


def get_modeling_provider(provider_id: str, *, hyper3d_cmd: str = DEFAULT_HYPER3D_CMD) -> ModelingProvider:
    raw = str(provider_id or "rodin_cli").strip().lower()
    pid = _PROVIDER_ALIASES.get(raw, raw)
    if pid == "rodin_cli":
        return RodinCliProvider(hyper3d_cmd=hyper3d_cmd)
    if pid == "hunyuan3d":
        return Hunyuan3DProvider()
    if pid == "tripo3d":
        return Tripo3DProvider()
    if pid == "meshy":
        return MeshyProvider()
    if pid == "generic_http":
        return GenericHttp3DProvider()
    raise ValueError(
        f"Unsupported 3D modeling provider '{provider_id}'. "
        "Supported: rodin_cli, hunyuan3d, tripo3d, meshy, generic_http."
    )


def probe_modeling_providers(*, hyper3d_cmd: str = DEFAULT_HYPER3D_CMD) -> list[dict[str, Any]]:
    return [
        Hunyuan3DProvider().probe(),
        Tripo3DProvider().probe(),
        MeshyProvider().probe(),
        RodinCliProvider(hyper3d_cmd=hyper3d_cmd).probe(),
        GenericHttp3DProvider().probe(),
    ]


def verify_modeling_provider(
    provider_id: str,
    *,
    hyper3d_cmd: str = DEFAULT_HYPER3D_CMD,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Perform a real, non-billable connectivity & auth check against the selected BYOK provider."""
    provider = get_modeling_provider(provider_id, hyper3d_cmd=hyper3d_cmd)
    return provider.verify_connection(timeout=timeout)
