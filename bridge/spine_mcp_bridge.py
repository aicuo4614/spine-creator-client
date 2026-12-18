#!/usr/bin/env python3
"""Zero-dependency local stdio MCP Bridge & one-click setup wizard for Spine Creator.

Compatible with Antigravity, Codex, and any standard MCP client.
Can run either as a standalone Windows binary (`spine-mcp-bridge.exe`, zero Python needed)
or directly via Python (`python spine_mcp_bridge.py`).

Contains zero internal assets, models, or core algorithms; it only:
  1. Forwards authenticated requests to the company's internal Spine Creator server
  2. Uploads local portrait / parts / hand-edited .spine files
  3. Downloads generated preview PNGs, keyframe strips, compare GIFs, and final exports
     into the colleague's local workspace folder for direct visual inspection.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx

try:
    from mcp.server.mcpserver import MCPServer as _MCPServerCls  # mcp >= 2.0
except ImportError:
    from mcp.server.fastmcp import FastMCP as _MCPServerCls  # mcp 1.x fallback


def _get_bridge_paths() -> tuple[Path, Path]:
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        bridge_dir = exe_path.parent
    else:
        exe_path = Path(__file__).resolve()
        bridge_dir = exe_path.parent
    client_root = bridge_dir.parent if bridge_dir.name.lower() == "bridge" else bridge_dir
    return bridge_dir, client_root


BRIDGE_DIR, CLIENT_ROOT = _get_bridge_paths()


def _load_client_config(explicit_path: str | None = None) -> dict[str, Any]:
    candidates = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    env_cfg = os.environ.get("SPINE_CLIENT_CONFIG", "").strip()
    if env_cfg:
        candidates.append(Path(env_cfg))
    candidates.extend([CLIENT_ROOT / "config.json", BRIDGE_DIR / "config.json"])

    cfg: dict[str, Any] = {}
    for p in candidates:
        if p.is_file():
            cfg = json.loads(p.read_text(encoding="utf-8-sig"))
            break

    server_url = os.environ.get("SPINE_SERVER_URL", cfg.get("server_url", "http://192.168.233.48:8765")).rstrip("/")
    token = os.environ.get("SPINE_CLIENT_TOKEN", cfg.get("token", "")).strip()
    local_dir = os.environ.get(
        "SPINE_CLIENT_WORK_DIR",
        cfg.get("local_work_dir", str(CLIENT_ROOT / "work")),
    )
    timeout_sec = float(cfg.get("http_timeout_sec", 120))
    return {
        "server_url": server_url,
        "token": token,
        "local_work_dir": Path(local_dir).expanduser().resolve(),
        "http_timeout_sec": timeout_sec,
    }


class BackendClient:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.base_url: str = cfg["server_url"]
        self.token: str = cfg["token"]
        self.local_work_dir: Path = cfg["local_work_dir"]
        self.local_work_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = cfg["http_timeout_sec"]

    def _headers(self) -> dict[str, str]:
        if not self.token:
            raise RuntimeError("Missing client token. Run 一键安装配置.bat or set 'token' in config.json.")
        return {"Authorization": f"Bearer {self.token}"}

    def _check_json(self, resp: httpx.Response) -> dict[str, Any]:
        try:
            data = resp.json()
        except Exception:
            resp.raise_for_status()
            raise RuntimeError(f"Non-JSON response ({resp.status_code}): {resp.text[:400]}")
        if resp.status_code >= 400 or data.get("ok") is False:
            raise RuntimeError(f"Server error ({resp.status_code}): {data.get('error') or data}")
        return data

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.request(
                method,
                f"{self.base_url}{path}",
                headers=self._headers(),
                json=json_body,
                params=params,
            )
            return self._check_json(resp)

    def sync_previews(self, project_id: str, preview_files: list[str] | None, local_dir: str | None = None) -> dict[str, str]:
        if not preview_files:
            return {}
        base_out = Path(local_dir).expanduser().resolve() if local_dir else (self.local_work_dir / project_id)
        preview_root = base_out / "preview"
        preview_root.mkdir(parents=True, exist_ok=True)

        synced: dict[str, str] = {}
        with httpx.Client(timeout=self.timeout) as client:
            for key in preview_files:
                fname = Path(key).name
                dest = preview_root / fname
                resp = client.get(
                    f"{self.base_url}/api/v1/projects/{project_id}/files/{key}",
                    headers=self._headers(),
                )
                if resp.status_code == 200:
                    dest.write_bytes(resp.content)
                    synced[key] = str(dest)
        return synced

    def wait_job(self, job_id: str, project_id: str, wait_timeout_sec: int = 180, local_dir: str | None = None) -> dict[str, Any]:
        deadline = time.time() + max(5, wait_timeout_sec)
        last: dict[str, Any] = {}
        while time.time() < deadline:
            data = self.request_json("GET", f"/api/v1/jobs/{job_id}")
            job = data.get("job") or {}
            last = job
            status = job.get("status")
            if status == "succeeded":
                res = job.get("result") or {}
                synced = self.sync_previews(project_id, res.get("preview_files"), local_dir=local_dir)
                return {"status": "succeeded", "job_id": job_id, "result": res, "local_previews": synced}
            if status == "failed":
                return {"status": "failed", "job_id": job_id, "error": job.get("error") or job.get("message")}
            time.sleep(1.5)
        return {
            "status": last.get("status", "running"),
            "job_id": job_id,
            "message": "Job still running; call spine_job_status to continue polling.",
        }


# ---------------------------------------------------------------------------
# Built-in One-Click Setup Wizard (Antigravity + Codex, zero Python needed!)
# ---------------------------------------------------------------------------

def _mcp_launch_spec(config_path: Path) -> tuple[str, list[str]]:
    cfg_posix = config_path.resolve().as_posix()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().as_posix(), ["--config", cfg_posix]
    return sys.executable.replace("\\", "/"), [Path(__file__).resolve().as_posix(), "--config", cfg_posix]


def _copy_skill_dir(dest_skills_root: Path) -> Path | None:
    src_skill = CLIENT_ROOT / "skills" / "spine-assistant"
    if not src_skill.is_dir():
        return None
    dest = dest_skills_root / "spine-assistant"
    dest_skills_root.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src_skill, dest)
    return dest


def _install_antigravity(cmd: str, args: list[str]) -> tuple[Path, Path | None]:
    agy_cfg_dir = Path.home() / ".gemini" / "config"
    agy_cfg_dir.mkdir(parents=True, exist_ok=True)
    mcp_path = agy_cfg_dir / "mcp_config.json"

    data: dict[str, Any] = {}
    if mcp_path.is_file():
        shutil.copy2(mcp_path, mcp_path.with_suffix(".json.bak"))
        try:
            data = json.loads(mcp_path.read_text(encoding="utf-8-sig"))
        except Exception:
            data = {}
    if not isinstance(data, dict):
        data = {}
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers
    servers["spine-creator"] = {"command": cmd, "args": args}
    mcp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    skill_dest = _copy_skill_dir(agy_cfg_dir / "skills")
    return mcp_path, skill_dest


def _upsert_codex_toml(toml_text: str, cmd: str, args: list[str]) -> str:
    args_lines = ",\n".join(f'  {json.dumps(a, ensure_ascii=False)}' for a in args)
    block = (
        "[mcp_servers.spine_creator]\n"
        f"command = {json.dumps(cmd, ensure_ascii=False)}\n"
        f"args = [\n{args_lines}\n]\n"
    )
    pattern = re.compile(r"(?ms)^\[mcp_servers\.spine_creator\]\s*\r?\n.*?(?=^\[|\Z)")
    if pattern.search(toml_text):
        return pattern.sub(block + "\n", toml_text)
    sep = "\n" if (toml_text and not toml_text.endswith("\n")) else ""
    extra = "\n" if toml_text.strip() else ""
    return f"{toml_text}{sep}{extra}{block}"


def _install_codex(cmd: str, args: list[str]) -> tuple[Path, Path | None]:
    codex_dir = Path.home() / ".codex"
    codex_dir.mkdir(parents=True, exist_ok=True)
    toml_path = codex_dir / "config.toml"

    existing = ""
    if toml_path.is_file():
        shutil.copy2(toml_path, toml_path.with_suffix(".toml.bak"))
        existing = toml_path.read_text(encoding="utf-8-sig")

    updated = _upsert_codex_toml(existing, cmd, args)
    toml_path.write_text(updated, encoding="utf-8")
    skill_dest = _copy_skill_dir(codex_dir / "skills")
    return toml_path, skill_dest


def run_check(config_path: str | None = None) -> int:
    cfg = _load_client_config(config_path)
    print(f"[检查] 服务器地址: {cfg['server_url']}")
    print(f"[检查] 本地工作目录: {cfg['local_work_dir']}")
    try:
        api = BackendClient(cfg)
        res = api.request_json("GET", "/api/v1/preflight")
        checks = res.get("checks") or {}
        roles = (checks.get("reference_library") or {}).get("role_count", 0)
        spine_ok = (checks.get("spine_cli") or {}).get("ok", False)
        models_ok = (checks.get("ml_models") or {}).get("ok", False)
        print(f"[成功] 已连通后端！参考角色数: {roles} | Spine CLI: {spine_ok} | 本地小模型: {models_ok}")
        return 0
    except Exception as exc:
        print(f"[失败] 无法连接或鉴权未通过: {exc}")
        return 1


_TOKEN_FORMAT_RE = re.compile(r"^[A-Za-z0-9_.-]{12,128}$")
_URL_FORMAT_RE = re.compile(r"^https?://[A-Za-z0-9._:\-\[\]]+(/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]*)?$")


def validate_setup_inputs(server_url: str, token: str) -> tuple[str, str]:
    url = (server_url or "").strip().rstrip("/")
    tok = (token or "").strip()
    if not url:
        raise ValueError("内网服务器地址不能为空。")
    if not url.isascii() or not _URL_FORMAT_RE.match(url):
        raise ValueError(f"服务器地址格式不合法（需为 http:// 或 https:// 开头的纯英文地址）：{url!r}")
    if not tok:
        raise ValueError("个人 Token 不能为空。")
    if not tok.isascii() or not _TOKEN_FORMAT_RE.match(tok):
        raise ValueError(
            "Token 格式不合法：只能包含英文字母、数字、下划线、短横线或点号（长度 12~128 位，不能含中文、空格或引号）。"
        )
    return url, tok


def verify_server_credentials(server_url: str, token: str, timeout_sec: float = 15.0) -> dict[str, Any]:
    """Verify server connectivity and Bearer token BEFORE modifying any local or client config files."""
    url, tok = validate_setup_inputs(server_url, token)
    try:
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.get(f"{url}/api/v1/preflight", headers={"Authorization": f"Bearer {tok}"})
    except httpx.ConnectError as exc:
        raise RuntimeError(f"无法连接到后端服务器 {url}（请确认服务器已启动且内网 IP/端口正确）：{exc}") from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(f"连接后端服务器超时（{url}）：{exc}") from exc
    except Exception as exc:
        raise RuntimeError(f"连接后端校验异常：{exc}") from exc

    if resp.status_code in (401, 403):
        raise PermissionError("Token 鉴权失败（后端返回 401/403）：Token 不正确或已被吊销，请重新核对后粘贴。")
    if resp.status_code >= 400:
        raise RuntimeError(f"后端自检接口返回异常状态码 ({resp.status_code})：{resp.text[:200]}")

    data = resp.json()
    checks = data.get("checks") or {}
    return {
        "connected": bool(data.get("ok")),
        "role_count": int((checks.get("reference_library") or {}).get("role_count", 0)),
        "spine_ok": bool((checks.get("spine_cli") or {}).get("ok", False)),
        "models_ok": bool((checks.get("ml_models") or {}).get("ok", False)),
    }


def apply_setup_config(
    *,
    config_path: Path,
    server_url: str,
    token: str,
    work_dir: str,
    install_antigravity: bool = True,
    install_codex: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    """Verify-before-write setup logic shared by interactive CLI and AI automation.

    Validates URL & token format and verifies live backend auth BEFORE overwriting
    `config.json`, Antigravity `mcp_config.json`, or Codex `config.toml` (unless `force=True`).
    """
    url, tok = validate_setup_inputs(server_url, token)

    # 1. Verify against live backend BEFORE touching any files
    verify_info: dict[str, Any] = {
        "connected": False,
        "role_count": 0,
        "spine_ok": False,
        "models_ok": False,
    }
    verify_error: str | None = None
    try:
        verify_info = verify_server_credentials(url, tok)
    except Exception as exc:
        if not force:
            raise
        verify_error = str(exc)

    # 2. Only after verification passes (or explicit --force), overwrite local & client configs
    resolved_work = Path(work_dir).expanduser().resolve()
    resolved_work.mkdir(parents=True, exist_ok=True)

    cfg_payload = {
        "server_url": url,
        "token": tok,
        "local_work_dir": resolved_work.as_posix(),
        "http_timeout_sec": 120,
    }
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(cfg_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cmd, mcp_args = _mcp_launch_spec(config_path)

    (CLIENT_ROOT / "antigravity_mcp_snippet.json").write_text(
        json.dumps({"mcpServers": {"spine-creator": {"command": cmd, "args": mcp_args}}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (CLIENT_ROOT / "codex_mcp_snippet.toml").write_text(
        _upsert_codex_toml("", cmd, mcp_args),
        encoding="utf-8",
    )

    result: dict[str, Any] = {
        "ok": True,
        "config_path": str(config_path),
        "server_url": url,
        "local_work_dir": str(resolved_work),
        "mcp_command": cmd,
        "mcp_args": mcp_args,
        "antigravity": None,
        "codex": None,
        "connected": verify_info["connected"],
        "role_count": verify_info["role_count"],
        "spine_ok": verify_info["spine_ok"],
        "models_ok": verify_info["models_ok"],
        "error": verify_error,
    }

    if install_antigravity:
        mcp_p, sk_p = _install_antigravity(cmd, mcp_args)
        result["antigravity"] = {"mcp_config": str(mcp_p), "skill_dir": str(sk_p) if sk_p else None}

    if install_codex:
        toml_p, sk_p = _install_codex(cmd, mcp_args)
        result["codex"] = {"mcp_config": str(toml_p), "skill_dir": str(sk_p) if sk_p else None}

    return result


def run_setup_wizard(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve() if args.config else (CLIENT_ROOT / "config.json")
    existing: dict[str, Any] = {}
    if config_path.is_file():
        try:
            existing = json.loads(config_path.read_text(encoding="utf-8-sig"))
        except Exception:
            existing = {}

    default_url = args.server_url or existing.get("server_url") or "http://192.168.233.48:8765"
    default_tok = args.token or existing.get("token") or ""
    default_work = args.work_dir or existing.get("local_work_dir") or (CLIENT_ROOT / "work").as_posix()

    if args.yes:
        do_agy = args.install_antigravity or (not args.install_antigravity and not args.install_codex and not args.skip_clients)
        do_codex = args.install_codex or (not args.install_antigravity and not args.install_codex and not args.skip_clients)
        try:
            res = apply_setup_config(
                config_path=config_path,
                server_url=default_url,
                token=default_tok,
                work_dir=default_work,
                install_antigravity=do_agy,
                install_codex=do_codex,
                force=bool(getattr(args, "force", False)),
            )
        except Exception as exc:
            err_payload = {"ok": False, "connected": False, "config_written": False, "error": str(exc)}
            if getattr(args, "as_json", False):
                print(json.dumps(err_payload, ensure_ascii=False, indent=2))
            else:
                print(f"\n[校验未通过，未覆盖原有配置] {exc}")
            return 1
    else:
        print("=" * 60)
        print("  Spine Creator 同事端一键安装配置（自动覆盖 Antigravity + Codex）")
        print("=" * 60)
        print("提示：会先校验服务器与 Token 有效，通过后才覆盖写入配置（原有配置不会损坏）。\n")

        cur_url = default_url
        cur_tok = default_tok
        cur_work = default_work

        while True:
            u_in = input(f"  1. 内网服务器地址 [{cur_url}]: ").strip()
            server_url = (u_in or cur_url).rstrip("/")

            tok_hint = (cur_tok[:8] + "...") if (cur_tok and _TOKEN_FORMAT_RE.match(cur_tok)) else "必填，粘贴管理员发的 sc_... Token"
            t_in = input(f"  2. 个人 Token [{tok_hint}]: ").strip()
            token = t_in or cur_tok

            w_in = input(f"  3. 本地保存目录 [{cur_work}]: ").strip()
            work_dir = (w_in or cur_work).replace("\\", "/")

            print("\n[校验中] 正在验证 Token 格式与后端连通性...")
            try:
                res = apply_setup_config(
                    config_path=config_path,
                    server_url=server_url,
                    token=token,
                    work_dir=work_dir,
                    install_antigravity=True,
                    install_codex=True,
                    force=bool(getattr(args, "force", False)),
                )
                break
            except Exception as exc:
                print(f"[校验失败，未覆盖原有配置] {exc}")
                retry = input("是否重新输入？(Y/n) [Y]: ").strip().lower()
                if retry in {"n", "no"}:
                    print("已取消配置，原有配置保持不变。")
                    return 1
                cur_url = server_url if _URL_FORMAT_RE.match(server_url) else cur_url
                cur_work = work_dir
                print()

    if getattr(args, "as_json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["connected"] else 1

    print(f"\n[OK] 已覆盖保存连接配置: {res['config_path']}")
    if res["antigravity"]:
        print(f"[OK] Antigravity MCP 已覆盖: {res['antigravity']['mcp_config']}（已备份 .bak）")
        if res["antigravity"]["skill_dir"]:
            print(f"[OK] Antigravity 全局 Skill 已更新: {res['antigravity']['skill_dir']}")
    if res["codex"]:
        print(f"[OK] Codex MCP 已覆盖: {res['codex']['mcp_config']}（已备份 .bak）")
        if res["codex"]["skill_dir"]:
            print(f"[OK] Codex 全局 Skill 已更新: {res['codex']['skill_dir']}")

    print(f"\n[成功] Token 验证通过并已连通后端！参考角色数: {res['role_count']} | Spine CLI: {res['spine_ok']} | 本地小模型: {res['models_ok']}")
    print("全部配置完成！请重启或刷新 Antigravity / Codex 即可直接使用。")
    return 0


# ---------------------------------------------------------------------------
# MCP Server Tool Definitions
# ---------------------------------------------------------------------------

def build_mcp_server(cfg: dict[str, Any]) -> Any:
    api = BackendClient(cfg)
    mcp = _MCPServerCls("spine-creator")

    @mcp.tool()
    def spine_server_health(roundtrip: bool = False) -> dict[str, Any]:
        """Check connection and backend readiness (Spine CLI, reference library, local models)."""
        return api.request_json("GET", "/api/v1/preflight", params={"roundtrip": str(roundtrip).lower()})

    @mcp.tool()
    def spine_list_projects() -> dict[str, Any]:
        """List the current colleague's own Spine Creator projects on the backend."""
        return api.request_json("GET", "/api/v1/projects")

    @mcp.tool()
    def spine_create_project(
        portrait_path: str,
        character: str,
        parts_dir: str = "",
        facing: str = "right",
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Upload a local character portrait and optional loose parts directory to create a backend project.

        Downloads contact-sheet.png and working_portrait to local_previews for immediate visual review.
        """
        p_path = Path(portrait_path).expanduser().resolve()
        if not p_path.is_file():
            raise FileNotFoundError(f"Portrait file not found: {portrait_path}")

        files: dict[str, Any] = {
            "portrait": (p_path.name, p_path.read_bytes(), "application/octet-stream"),
        }
        if parts_dir:
            pd = Path(parts_dir).expanduser().resolve()
            if not pd.is_dir():
                raise FileNotFoundError(f"Parts directory not found: {parts_dir}")
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for img in sorted(pd.rglob("*")):
                    if img.is_file() and img.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                        zf.write(img, arcname=img.name)
            files["parts_zip"] = ("parts.zip", buf.getvalue(), "application/zip")

        with httpx.Client(timeout=api.timeout) as client:
            resp = client.post(
                f"{api.base_url}/api/v1/projects",
                headers=api._headers(),
                data={"character": character, "facing": facing},
                files=files,
            )
            data = api._check_json(resp)

        pid = data["project_id"]
        data["local_previews"] = api.sync_previews(pid, data.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_job_status(job_id: str, project_id: str = "", local_dir: str = "") -> dict[str, Any]:
        """Check status of an async backend job and automatically sync its preview files when succeeded."""
        data = api.request_json("GET", f"/api/v1/jobs/{job_id}")
        job = data.get("job") or {}
        pid = project_id or job.get("project_id") or ""
        if job.get("status") == "succeeded" and pid:
            res = job.get("result") or {}
            data["local_previews"] = api.sync_previews(pid, res.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_match_check_dup(project_id: str, local_dir: str = "") -> dict[str, Any]:
        """Step 1 of reference matching: detect whether an identical character already exists in the reference library."""
        data = api.request_json("POST", f"/api/v1/projects/{project_id}/match/check-dup")
        data["local_previews"] = api.sync_previews(project_id, data.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_match_candidates(
        project_id: str,
        mode: str = "both",
        action: str = "",
        exclude: list[str] | None = None,
        structure: str = "",
        prefer_tags: str = "",
        avoid_tags: str = "",
        top_k: int = 8,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Step 2 of reference matching: filter reference roles and download candidates_sheet.png for visual ranking."""
        payload = {
            "mode": mode,
            "action": action or None,
            "exclude": exclude or [],
            "structure": structure or None,
            "prefer_tags": prefer_tags or None,
            "avoid_tags": avoid_tags or None,
            "top_k": top_k,
        }
        data = api.request_json("POST", f"/api/v1/projects/{project_id}/match/candidates", json_body=payload)
        data["local_previews"] = api.sync_previews(project_id, data.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_match_review(
        project_id: str,
        action: str,
        card: str,
        reason: str = "",
        action_refs: list[str] | None = None,
    ) -> dict[str, Any]:
        """Record reference match decision: action must be 'propose', 'reject', or 'approve'."""
        payload = {
            "action": action,
            "card": card,
            "reason": reason,
            "action_refs": action_refs or [],
        }
        return api.request_json("POST", f"/api/v1/projects/{project_id}/match/review", json_body=payload)

    @mcp.tool()
    def spine_parts_update(
        project_id: str,
        updates: dict[str, Any],
        rerender: bool = True,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Gate 1: submit semantic names (_near/_far), hierarchy, placement, or user_confirmation patches to parts.json."""
        data = api.request_json(
            "PUT",
            f"/api/v1/projects/{project_id}/parts",
            json_body={"updates": updates, "rerender": rerender},
        )
        data["local_previews"] = api.sync_previews(project_id, data.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_parts_align(
        project_id: str,
        engine: str = "auto",
        global_init: bool = True,
        auto_order: bool = True,
        detail_polish: bool = True,
        recall_hidden: bool = False,
        parts_subset: list[str] | None = None,
        wait: bool = True,
        wait_timeout_sec: int = 240,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Gate 1: run backend auto-align and download comparison.png + 部件表.html for review."""
        payload = {
            "engine": engine,
            "global_init": global_init,
            "auto_order": auto_order,
            "detail_polish": detail_polish,
            "recall_hidden": recall_hidden,
            "parts_subset": parts_subset,
        }
        submitted = api.request_json("POST", f"/api/v1/projects/{project_id}/parts/align", json_body=payload)
        job_id = submitted["job"]["job_id"]
        if not wait:
            return submitted
        return api.wait_job(job_id, project_id, wait_timeout_sec=wait_timeout_sec, local_dir=local_dir or None)

    @mcp.tool()
    def spine_parts_approve(project_id: str, note: str = "", local_dir: str = "") -> dict[str, Any]:
        """Gate 1 sign-off: mark parts.json as approved after explicit human confirmation."""
        data = api.request_json("POST", f"/api/v1/projects/{project_id}/parts/approve", json_body={"note": note})
        data["local_previews"] = api.sync_previews(project_id, data.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_rig_ruler(
        project_id: str,
        force: bool = False,
        no_neural: bool = False,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Gate 2: generate part_ruler_sheet.png (with model #1 auto bone lines) + rig_landmarks.json + ref binding summary."""
        data = api.request_json(
            "POST",
            f"/api/v1/projects/{project_id}/rig/ruler",
            json_body={"force": force, "no_neural": no_neural},
        )
        data["local_previews"] = api.sync_previews(project_id, data.get("preview_files"), local_dir=local_dir or None)
        return data

    @mcp.tool()
    def spine_rig_build(
        project_id: str,
        rig_spec: dict[str, Any],
        wait: bool = True,
        wait_timeout_sec: int = 180,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Gate 2: build the shared Spine 3.8 rig from declarative rig_spec.json and download rig_pose_proof.png & rig_mesh_proof.png."""
        submitted = api.request_json("POST", f"/api/v1/projects/{project_id}/rig/build", json_body={"rig_spec": rig_spec})
        job_id = submitted["job"]["job_id"]
        if not wait:
            return submitted
        return api.wait_job(job_id, project_id, wait_timeout_sec=wait_timeout_sec, local_dir=local_dir or None)

    @mcp.tool()
    def spine_rig_pull_bundle(project_id: str, local_dir: str = "") -> dict[str, Any]:
        """Gate 2: download ONLY target character's .spine + images/ into local manual_rig/ folder for Spine editor tweaking."""
        base_out = Path(local_dir).expanduser().resolve() if local_dir else (api.local_work_dir / project_id)
        target_dir = base_out / "manual_rig"
        target_dir.mkdir(parents=True, exist_ok=True)

        with httpx.Client(timeout=api.timeout) as client:
            resp = client.get(f"{api.base_url}/api/v1/projects/{project_id}/rig/bundle", headers=api._headers())
            if resp.status_code >= 400:
                api._check_json(resp)
            with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
                zf.extractall(target_dir)
                extracted = zf.namelist()
        spine_candidates = sorted(
            (target_dir / name).resolve()
            for name in extracted
            if name.lower().endswith(".spine") and (target_dir / name).is_file()
        )
        if not spine_candidates:
            spine_candidates = sorted(p.resolve() for p in target_dir.glob("*.spine") if p.is_file())
        spine_file = str(spine_candidates[0]) if spine_candidates else ""
        if spine_file:
            marker = base_out / ".last_manual_spine.txt"
            try:
                marker.write_text(spine_file, encoding="utf-8")
            except Exception:
                pass
        return {
            "project_id": project_id,
            "local_dir": str(target_dir),
            "spine_file": spine_file,
            "files": extracted,
            "edit_instruction": (
                f"请用 Spine 3.8 打开 {spine_file} 直接修改并保存（勿移动或删除同级 images/ 文件夹）；"
                "改完后回复“我修改好了”，默认会直接同步此文件（如另存为其他路径请告知）。"
                if spine_file
                else "未在压缩包中找到 .spine 文件，请检查 local_dir 目录。"
            ),
        }

    @mcp.tool()
    def spine_rig_sync(
        project_id: str,
        spine_file_path: str = "",
        wait: bool = True,
        wait_timeout_sec: int = 180,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Gate 2: upload a locally edited .spine file to backend, re-export via Spine 3.8 CLI, and download rig/mesh proofs.
        If `spine_file_path` is omitted/empty, defaults to the most recently pulled .spine file in manual_rig/."""
        base_out = Path(local_dir).expanduser().resolve() if local_dir else (api.local_work_dir / project_id)
        resolved_path = (spine_file_path or "").strip()
        if not resolved_path:
            marker = base_out / ".last_manual_spine.txt"
            if marker.is_file():
                cand = marker.read_text(encoding="utf-8").strip()
                if cand and Path(cand).is_file():
                    resolved_path = cand
            if not resolved_path:
                manual_dir = base_out / "manual_rig"
                found = sorted(p for p in manual_dir.glob("*.spine") if p.is_file()) if manual_dir.is_dir() else []
                if len(found) == 1:
                    resolved_path = str(found[0])
                elif len(found) > 1:
                    raise ValueError(
                        f"Multiple .spine files found in {manual_dir}; please specify spine_file_path explicitly: "
                        + ", ".join(p.name for p in found)
                    )
        sp = Path(resolved_path).expanduser().resolve() if resolved_path else None
        if sp is None or not sp.is_file() or sp.suffix.lower() != ".spine":
            raise FileNotFoundError(
                f"Valid .spine file not found: {spine_file_path or '(default manual_rig/.spine missing — pull bundle first or pass spine_file_path)'}"
            )
        with httpx.Client(timeout=api.timeout) as client:
            resp = client.post(
                f"{api.base_url}/api/v1/projects/{project_id}/rig/sync",
                headers=api._headers(),
                files={"spine_file": (sp.name, sp.read_bytes(), "application/octet-stream")},
            )
            submitted = api._check_json(resp)
        job_id = submitted["job"]["job_id"]
        if not wait:
            return submitted
        res = api.wait_job(job_id, project_id, wait_timeout_sec=wait_timeout_sec, local_dir=local_dir or None)
        if isinstance(res, dict):
            res.setdefault("synced_spine_file", str(sp))
        return res

    @mcp.tool()
    def spine_rig_approve(project_id: str, note: str = "") -> dict[str, Any]:
        """Gate 2 sign-off: approve shared rig and unlock Gate 3 native motion generation."""
        return api.request_json("POST", f"/api/v1/projects/{project_id}/rig/approve", json_body={"note": note})

    @mcp.tool()
    def spine_motion_list_actions(project_id: str) -> dict[str, Any]:
        """Gate 3: list all native reference actions with plain-language description, duration, and approval status."""
        return api.request_json("GET", f"/api/v1/projects/{project_id}/motion/actions")

    @mcp.tool()
    def spine_motion_brief(project_id: str, actions: list[str] | None = None) -> dict[str, Any]:
        """Gate 3: fetch compact ~12-line action briefs for selected native action names."""
        return api.request_json("POST", f"/api/v1/projects/{project_id}/motion/brief", json_body={"actions": actions})

    @mcp.tool()
    def spine_motion_generate(
        project_id: str,
        retarget_map: dict[str, Any],
        actions: list[str],
        once_actions: list[str] | None = None,
        fps: int = 24,
        wait: bool = True,
        wait_timeout_sec: int = 300,
        local_dir: str = "",
    ) -> dict[str, Any]:
        """Gate 3: generate requested native actions, run QA audit, and download compare GIFs + static keyframe strips."""
        payload = {
            "retarget_map": retarget_map,
            "actions": actions,
            "once_actions": once_actions or [],
            "fps": fps,
        }
        submitted = api.request_json("POST", f"/api/v1/projects/{project_id}/motion/generate", json_body=payload)
        job_id = submitted["job"]["job_id"]
        if not wait:
            return submitted
        return api.wait_job(job_id, project_id, wait_timeout_sec=wait_timeout_sec, local_dir=local_dir or None)

    @mcp.tool()
    def spine_motion_approve(project_id: str, actions: list[str], note: str = "") -> dict[str, Any]:
        """Gate 3 sign-off: approve verified action(s) after human inspection of compare GIFs."""
        return api.request_json(
            "POST",
            f"/api/v1/projects/{project_id}/motion/approve",
            json_body={"actions": actions, "note": note},
        )

    @mcp.tool()
    def spine_export_deliverable(project_id: str, local_dir: str = "") -> dict[str, Any]:
        """Download and unpack ONLY the target character's final .spine, images/, export JSON/atlas, and GIFs."""
        base_out = Path(local_dir).expanduser().resolve() if local_dir else (api.local_work_dir / project_id)
        export_dir = base_out / "final_export"
        export_dir.mkdir(parents=True, exist_ok=True)

        with httpx.Client(timeout=api.timeout) as client:
            resp = client.get(f"{api.base_url}/api/v1/projects/{project_id}/export", headers=api._headers())
            if resp.status_code >= 400:
                api._check_json(resp)
            with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
                zf.extractall(export_dir)
                extracted = zf.namelist()
        return {"project_id": project_id, "export_dir": str(export_dir), "files": extracted}

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="Spine Creator zero-dependency stdio MCP Bridge & Setup Wizard")
    parser.add_argument("--config", default=None, help="Path to client config.json")
    parser.add_argument("--setup", action="store_true", help="Run CLI / AI-driven one-click setup (overwrites existing config)")
    parser.add_argument("--check", action="store_true", help="Test backend connectivity and exit")
    parser.add_argument("--yes", action="store_true", help="Non-interactive mode for --setup (ideal for AI-driven setup)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print structured JSON result for --setup")
    parser.add_argument("--server-url", default=None, help="Backend server URL (for --setup)")
    parser.add_argument("--token", default=None, help="Personal Bearer token (for --setup)")
    parser.add_argument("--work-dir", default=None, help="Local workspace dir for previews & exports (for --setup)")
    parser.add_argument("--install-antigravity", action="store_true", help="Install into Antigravity config (with --yes)")
    parser.add_argument("--install-codex", action="store_true", help="Install into Codex config (with --yes)")
    parser.add_argument("--skip-clients", action="store_true", help="Only write config.json without modifying global client configs")
    parser.add_argument("--force", action="store_true", help="Write config even if backend is currently unreachable")
    args = parser.parse_args()

    if args.setup:
        raise SystemExit(run_setup_wizard(args))
    if args.check:
        raise SystemExit(run_check(args.config))

    cfg = _load_client_config(args.config)
    mcp = build_mcp_server(cfg)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
