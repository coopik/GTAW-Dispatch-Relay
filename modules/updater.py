
from __future__ import annotations

import base64
import ctypes
import hashlib
import html as _html
import json
import os
import re
import subprocess
import sys
import tempfile
import time

try:
    import requests
except Exception:
    requests = None

from modules import app_paths

_UA = "911DispatchRelay-Updater/2.0"
_VER_RE = re.compile(r"v?(\d+(?:\.\d+){1,3})")
_CACHE_TTL_AUTO_SEC = 900.0
_WINDOWS_INSTALL = r"""
$ErrorActionPreference = 'Stop'

function Show-UpdateError($message) {
    Write-Output $message
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($message, '911 Dispatch Relay Update')
}

$app = $env:DISPATCH_RELAY_UPDATE_APP
$setup = $env:DISPATCH_RELAY_UPDATE_SETUP
$appProcessId = [int]$env:DISPATCH_RELAY_UPDATE_PID
$appDir = Split-Path -LiteralPath $app

try {
    $appProcess = Get-Process -Id $appProcessId -ErrorAction SilentlyContinue
    if ($appProcess -and -not $appProcess.WaitForExit(60000)) {
        throw 'The app is still running. Close it and try the installation again.'
    }
} catch {
    Show-UpdateError $_.Exception.Message
    exit 1
}

$exitCode = 0
try {
    $arguments = '/SP- /SILENT /SUPPRESSMSGBOXES /NOCANCEL /NORESTART /RESTARTEXITCODE=3010 /CLOSEAPPLICATIONS /LOG /DIR="' + $appDir + '"'
    $installer = Start-Process -FilePath $setup -ArgumentList $arguments -Verb RunAs -PassThru -Wait
    if ($installer.ExitCode -in 8, 3010) {
        Show-UpdateError 'Restart Windows to finish applying the update, then open 911 Dispatch Relay.'
        exit $installer.ExitCode
    }
    if ($installer.ExitCode -ne 0) {
        throw "Setup exited with code $($installer.ExitCode)."
    }
    Write-Output 'Setup completed successfully.'
} catch {
    $exitCode = 1
    Show-UpdateError "Installation did not complete. $($_.Exception.Message)"
}

try {
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    Start-Process -FilePath $app -WorkingDirectory $appDir
} catch {
    Show-UpdateError "Could not reopen 911 Dispatch Relay. $($_.Exception.Message)"
    exit 1
}
exit $exitCode
"""


def parse_version(text: str) -> tuple:
    found = [
        tuple(int(p) for p in m.group(1).split("."))
        for m in _VER_RE.finditer(str(text or ""))
    ]
    if not found:
        return (0,)
    return max(found)


def is_newer(remote: str, local: str) -> bool:
    r, l = parse_version(remote), parse_version(local)
    n = max(len(r), len(l))
    r = r + (0,) * (n - len(r))
    l = l + (0,) * (n - len(l))
    return r > l


class UpdateInfo:
    def __init__(self, version="", url="", notes="", size=0, sha256="", page_url="", source="api"):
        self.version = str(version or "")
        self.url = str(url or "")
        self.notes = str(notes or "")
        self.size = int(size or 0)
        self.sha256 = str(sha256 or "").strip().lower()
        self.page_url = str(page_url or "")
        self.source = str(source or "api")


class Updater:
    def __init__(self, cfg: dict, app_version: str = "", log=None):
        u = (cfg or {}).get("updates", {}) or {}
        self.enabled = bool(u.get("enabled", True))
        self.manifest_url = self.normalize_url(u.get("manifest_url", ""))
        self.check_on_start = bool(u.get("check_on_start", True))
        self.allow_prerelease = bool(u.get("allow_prerelease", False))
        self.allow_reinstall = bool(u.get("allow_reinstall", True))
        self.timeout = float(u.get("timeout", 15) or 15)
        self.app_version = str(app_version or "")
        self._log = log or (lambda *_a, **_k: None)

    @staticmethod
    def normalize_url(url) -> str:
        raw = str(url or "").strip().rstrip("/")
        if not raw:
            return ""
        raw = re.sub(r"coopik/GTA-W-Dispatch-Relay", "coopik/GTAW-Dispatch-Relay", raw, flags=re.I)
        if "api.github.com" in raw:
            return raw
        m = re.match(
            r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s]+?)(?:\.git)?(?:/.*)?$",
            raw,
            re.I,
        )
        if not m:
            m = re.match(r"^([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?$", raw)
        if m:
            return f"https://api.github.com/repos/{m.group(1)}/{m.group(2)}/releases/latest"
        return raw

    def repo_slug(self) -> str:
        url = self.manifest_url or ""
        if "/repos/" not in url:
            return ""
        parts = [p for p in url.split("/repos/", 1)[1].split("/") if p]
        if len(parts) >= 2:
            return parts[0] + "/" + parts[1]
        return ""

    def releases_page_url(self) -> str:
        slug = self.repo_slug()
        return f"https://github.com/{slug}/releases" if slug else ""

    def configured(self) -> bool:
        return bool(
            self.enabled and requests is not None and self.manifest_url.startswith("https://")
        )

    def can_install(self) -> bool:
        return bool(app_paths.is_frozen() and os.name == "nt")


    @staticmethod
    def _cache_path() -> str:
        return os.path.join(app_paths.user_data_dir(), "update_cache.json")

    def _read_cache(self, url: str) -> dict:
        try:
            with open(self._cache_path(), "r", encoding="utf-8") as fh:
                blob = json.load(fh)
            if isinstance(blob, dict) and blob.get("url") == url:
                return blob
        except Exception:
            pass
        return {}

    def _write_cache(self, url: str, etag: str, data) -> None:
        try:
            payload = {
                "url": url,
                "etag": etag or "",
                "fetched_at": time.time(),
                "data": data,
            }
            with open(self._cache_path(), "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
        except Exception:
            pass


    def _get(self, url: str, extra_headers: dict | None = None):
        hdrs = {"User-Agent": _UA, "Accept": "application/vnd.github+json"}
        if extra_headers:
            hdrs.update(extra_headers)
        return requests.get(url, timeout=self.timeout, allow_redirects=True, headers=hdrs)

    @staticmethod
    def _rate_limited(resp) -> str:
        wait_note = ""
        try:
            reset = int(resp.headers.get("X-RateLimit-Reset") or 0)
            if reset > 0:
                mins = max(1, int(round((reset - time.time()) / 60.0)))
                wait_note = f" Limit resets in ~{mins} min."
        except Exception:
            pass
        return "GitHub API rate limit reached (60 checks/hr)." + wait_note

    def _fetch_github_web(self, slug: str):
        if not slug:
            return None, "No GitHub repository configured."
        latest_url = f"https://github.com/{slug}/releases/latest"
        resp = requests.get(
            latest_url,
            timeout=self.timeout,
            allow_redirects=True,
            headers={"User-Agent": _UA, "Accept": "text/html"},
        )
        if resp.status_code != 200:
            return None, f"GitHub release page returned HTTP {resp.status_code}."
        final_url = str(resp.url or "")
        m_tag = re.search(r"/releases/tag/([^/?#]+)", final_url)
        if not m_tag:
            return None, f"No published releases found for {slug}."
        tag = m_tag.group(1)

        notes = ""
        m_body = re.search(
            r'<div[^>]+class="[^"]*markdown-body[^"]*"[^>]*>(.*?)</div>',
            resp.text,
            re.S | re.I,
        )
        if m_body:
            raw_notes = re.sub(r"<br\s*/?>", "\n", m_body.group(1), flags=re.I)
            raw_notes = re.sub(r"</p>|</li>", "\n", raw_notes, flags=re.I)
            raw_notes = re.sub(r"<[^>]+>", "", raw_notes)
            notes = _html.unescape(raw_notes).strip()

        assets: list[dict] = []
        try:
            exp_url = f"https://github.com/{slug}/releases/expanded_assets/{tag}"
            ar = requests.get(
                exp_url,
                timeout=self.timeout,
                allow_redirects=True,
                headers={"User-Agent": _UA, "Accept": "text/html"},
            )
            if ar.status_code == 200:
                pat = re.compile(
                    r'href="(/' + re.escape(slug) + r'/releases/download/[^"]+\.exe)"',
                    re.I,
                )
                seen: set[str] = set()
                for m_a in pat.finditer(ar.text):
                    rel_href = m_a.group(1)
                    if rel_href in seen:
                        continue
                    seen.add(rel_href)
                    assets.append(
                        {
                            "name": os.path.basename(rel_href),
                            "browser_download_url": "https://github.com" + rel_href,
                            "size": 0,
                        }
                    )
        except Exception:
            pass

        return {
            "tag_name": tag,
            "name": tag,
            "body": notes,
            "html_url": final_url,
            "assets": assets,
            "_source": "web",
        }, None

    def _fetch(self, force: bool = False):
        url = self.manifest_url
        cache = self._read_cache(url)

        if (
            not force
            and cache.get("data")
            and (time.time() - float(cache.get("fetched_at") or 0.0)) < _CACHE_TTL_AUTO_SEC
        ):
            return cache["data"], None

        if "api.github.com" not in url:
            headers = {"If-None-Match": cache["etag"]} if cache.get("etag") else None
            resp = self._get(url, headers)
            if resp.status_code == 304 and cache.get("data"):
                self._write_cache(url, cache.get("etag", ""), cache["data"])
                return cache["data"], None
            resp.raise_for_status()
            data = resp.json()
            self._write_cache(url, resp.headers.get("ETag", ""), data)
            return data, None

        base = url.split("/releases", 1)[0]
        slug = self.repo_slug() or "the configured repository"

        if not self.allow_prerelease:
            target_url = base + "/releases/latest"
            headers = {"If-None-Match": cache["etag"]} if cache.get("etag") else None
            resp = self._get(target_url, headers)
            if resp.status_code == 304 and cache.get("data"):
                self._write_cache(url, cache.get("etag", ""), cache["data"])
                return cache["data"], None
            if resp.status_code == 200:
                data = resp.json()
                self._write_cache(url, resp.headers.get("ETag", ""), data)
                return data, None
            if resp.status_code in (403, 429):
                web_data, web_err = self._fetch_github_web(self.repo_slug())
                if web_data:
                    self._write_cache(url, cache.get("etag", ""), web_data)
                    return web_data, None
                if cache.get("data"):
                    return cache["data"], None
                return None, self._rate_limited(resp) + (f" ({web_err})" if web_err else "")
            if resp.status_code not in (404, 401):
                resp.raise_for_status()

        resp = self._get(base + "/releases?per_page=20")
        if resp.status_code in (403, 429):
            web_data, web_err = self._fetch_github_web(self.repo_slug())
            if web_data:
                return web_data, None
            if cache.get("data"):
                return cache["data"], None
            return None, self._rate_limited(resp)
        if resp.status_code in (401, 404):
            web_data, _ = self._fetch_github_web(self.repo_slug())
            if web_data:
                return web_data, None
            return None, f"GitHub could not read {slug}. Verify the repository is public."
        resp.raise_for_status()
        items = resp.json()
        if not isinstance(items, list) or not items:
            return None, f"No releases published yet for {slug}."
        live = [r for r in items if isinstance(r, dict) and not r.get("draft")]
        if not live:
            return None, f"{slug} only has draft releases."
        stable = [r for r in live if not r.get("prerelease")]
        pool = live if self.allow_prerelease else (stable or live)
        pool.sort(
            key=lambda r: parse_version(str(r.get("tag_name") or r.get("name") or "")),
            reverse=True,
        )
        self._write_cache(url, resp.headers.get("ETag", ""), pool[0])
        return pool[0], None

    def check(self, force: bool = False):
        if not self.configured():
            if requests is None:
                return False, None, "Update checks require the requests package."
            if not self.enabled:
                return False, None, "Automatic update checks are disabled in Settings."
            return False, None, "No update repository URL is configured."
        try:
            data, err = self._fetch(force=force)
        except Exception as exc:
            slug = self.repo_slug()
            if slug:
                try:
                    data, err = self._fetch_github_web(slug)
                except Exception:
                    return False, None, f"Could not reach GitHub: {exc}"
            else:
                return False, None, f"Could not reach the update server: {exc}"
        if err:
            return False, None, err
        try:
            info = self._parse(data)
        except Exception as exc:
            return False, None, f"Update metadata could not be read: {exc}"
        if info is None:
            return False, None, "No release was found on GitHub."

        newer = is_newer(info.version, self.app_version)
        same = parse_version(info.version) == parse_version(self.app_version)
        offer = newer or (same and force and self.allow_reinstall)

        if offer and not info.url:
            return True, info, (
                f"Version {info.version} is published (no Windows installer attached — "
                f"open the GitHub release page to download)."
            )
        if newer:
            return True, info, f"Update available: {info.version} (you have v{self.app_version})."
        if offer:
            return True, info, f"Latest build {info.version} matches your version (reinstall available)."
        return False, info, (
            f"You are up to date (running v{self.app_version}; latest GitHub release is {info.version})."
        )

    def _parse(self, data):
        if isinstance(data, list):
            data = next((r for r in data if not r.get("draft")), None)
            if data is None:
                return None
        source = str(data.get("_source") or "api")
        if "tag_name" in data or "assets" in data:
            version = data.get("tag_name") or data.get("name") or ""
            if parse_version(version) == (0,):
                version = data.get("name") or version
            asset = None
            for a in data.get("assets") or []:
                name = str(a.get("name", "")).lower()
                if name.endswith(".exe") and "setup" in name:
                    asset = a
                    break
            if asset is None:
                for a in data.get("assets") or []:
                    if str(a.get("name", "")).lower().endswith(".exe"):
                        asset = a
                        break
            if asset is None:
                return UpdateInfo(
                    version=version,
                    notes=data.get("body", ""),
                    page_url=data.get("html_url", "") or self.releases_page_url(),
                    source=source,
                )
            return UpdateInfo(
                version=version,
                url=asset.get("browser_download_url", ""),
                notes=data.get("body", ""),
                size=asset.get("size", 0),
                page_url=data.get("html_url", "") or self.releases_page_url(),
                source=source,
            )
        return UpdateInfo(
            version=data.get("version", ""),
            url=data.get("url", "") or data.get("installer", ""),
            notes=data.get("notes", "") or data.get("changelog", ""),
            size=data.get("size", 0),
            sha256=data.get("sha256", ""),
            page_url=data.get("page", "") or self.releases_page_url(),
            source=source,
        )

    def download(self, info: UpdateInfo, progress=None):
        if requests is None:
            return False, "Downloading updates requires the requests package."
        if not (info and info.url.startswith("https://")):
            return False, "This release has no HTTPS installer download link."
        name = os.path.basename(info.url.split("?")[0]) or "update.exe"
        if not name.lower().endswith(".exe"):
            return False, "The published update asset is not a Windows installer (.exe)."
        folder = os.path.join(app_paths.user_data_dir(), "updates")
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception:
            folder = tempfile.gettempdir()
        path = os.path.join(folder, name)
        tmp = path + ".part"
        digest = hashlib.sha256()
        first_bytes = b""
        try:
            with requests.get(
                info.url, timeout=max(30.0, self.timeout), stream=True, headers={"User-Agent": _UA}
            ) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length") or info.size or 0)
                done = 0
                with open(tmp, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=262144):
                        if not chunk:
                            continue
                        if len(first_bytes) < 2:
                            first_bytes += chunk[: 2 - len(first_bytes)]
                        fh.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        if progress and total > 0:
                            progress(min(1.0, done / float(total)))
        except Exception as exc:
            try:
                os.remove(tmp)
            except Exception:
                pass
            return False, f"Download failed: {exc}"

        if first_bytes != b"MZ":
            try:
                os.remove(tmp)
            except Exception:
                pass
            return False, "Downloaded file is not a valid Windows executable (discarded)."

        if info.sha256 and digest.hexdigest().lower() != info.sha256:
            try:
                os.remove(tmp)
            except Exception:
                pass
            return False, "Checksum verification failed; download discarded."

        try:
            if os.path.exists(path):
                os.remove(path)
            os.replace(tmp, path)
        except Exception as exc:
            return False, f"Could not finalize downloaded installer: {exc}"
        return True, path

    def install(self, setup_path: str):
        if not os.path.exists(setup_path):
            return False, "The downloaded installer is missing."
        if not self.can_install():
            return False, (
                f"Running from source — installer saved to {setup_path}. "
                "Run it manually or pull the latest repo."
            )
        try:
            folder = os.path.join(app_paths.user_data_dir(), "updates")
            os.makedirs(folder, exist_ok=True)
            powershell = os.path.join(
                os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
            )
            env = dict(
                os.environ,
                DISPATCH_RELAY_UPDATE_APP=sys.executable,
                DISPATCH_RELAY_UPDATE_SETUP=os.path.abspath(setup_path),
                DISPATCH_RELAY_UPDATE_PID=str(os.getpid()),
            )
            command = base64.b64encode(_WINDOWS_INSTALL.encode("utf-16-le")).decode("ascii")
            with open(os.path.join(folder, "last_update.log"), "wb") as log:
                # System PowerShell must use the system DLL search path, not the PyInstaller bundle.
                set_dll_directory = ctypes.WinDLL("kernel32", use_last_error=True).SetDllDirectoryW
                set_dll_directory.argtypes = [ctypes.c_wchar_p]
                if not set_dll_directory(None):
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    subprocess.Popen(
                        [powershell, "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        cwd=os.path.dirname(powershell),
                        env=env,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                finally:
                    set_dll_directory(getattr(sys, "_MEIPASS", None))
        except Exception as exc:
            return False, f"Could not start the installer: {exc}"
        return True, "Closing to run Windows Setup. Approve any Windows administrator prompt."
