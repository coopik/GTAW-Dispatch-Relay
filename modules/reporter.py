
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque

_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|apikey|token|secret|password|authorization|bearer|cookie|xi-api-key)\b"
    r"\s*[:=]\s*\S+"
)
_LONGKEY_RE = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
_USER_PATH_RE = re.compile(r"(?i)([A-Z]:\\Users\\)[^\\\s/]+")
_TS_RE = re.compile(r"^\s*\[\d{1,2}:\d{2}(?::\d{2})?\]\s*")
_REPEAT_SPAM_RE = re.compile(r"(.)\1{10,}")
_URL_RE = re.compile(r"https?://\S+", re.I)

VALID_CATEGORIES = (
    "Bug Report",
    "Alarm / Chat Parsing",
    "Voice / Audio",
    "FiveM Capture",
    "Updater / Install",
    "Feature Request",
)
VALID_SEVERITIES = ("Low", "Normal", "High")


def redact(text: str) -> str:
    out = str(text or "")
    out = _SECRET_RE.sub(r"\1: [redacted]", out)
    out = _LONGKEY_RE.sub("[redacted]", out)
    out = _USER_PATH_RE.sub(r"\1<user>", out)
    out = out.replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")
    out = re.sub(r"<@[!&]?\d+>", "[mention]", out)
    return out.replace("```", "'''")


def _sanitize_inline(text: str, limit: int = 80) -> str:
    return redact(text).replace("`", "'").replace("\n", " ").strip()[:limit]


def _error_key(text: str) -> str:
    t = _TS_RE.sub("", text or "")
    t = re.sub(r"\d+", "#", t)
    return t.strip().lower()[:140]


class Reporter:
    def __init__(self, cfg: dict | None, app_version: str = "", log=None):
        cfg = cfg or {}
        raw_ep = str(cfg.get("endpoint_url") or os.getenv("DISPATCH_RELAY_REPORT_URL") or "").strip()
        if "discord.com/api/webhooks" in raw_ep.lower() or "discordapp.com/api/webhooks" in raw_ep.lower():
            raw_ep = ""
        self.endpoint_url = raw_ep
        self.github_repo = str(cfg.get("github_repo") or "coopik/GTAW-Dispatch-Relay").strip().strip("/")
        self.enabled = bool(cfg.get("enabled", True))
        self.report_errors = bool(cfg.get("report_system_errors", False))
        self.app_version = str(app_version or "2.0.0")
        self._log = log or (lambda *_a, **_k: None)

        self.user_cooldown = float(cfg.get("user_cooldown_sec", 90) or 0)
        self.error_cooldown = float(cfg.get("error_cooldown_sec", 300) or 0)
        self.max_per_hour = int(cfg.get("max_per_hour", 4) or 0)
        self.max_len = int(cfg.get("max_message_len", 1500) or 1500)

        self._last_user = 0.0
        self._error_last: dict[str, float] = {}
        self._recent_hashes: "deque[tuple[str, float]]" = deque(maxlen=80)
        self._sent_times: "deque[float]" = deque(maxlen=200)
        self._lock = threading.Lock()

    def configured(self) -> bool:
        return bool(
            self.enabled
            and self.endpoint_url.startswith("https://")
            and "discord.com/api/webhooks" not in self.endpoint_url.lower()
        )

    def _rate_ok(self, now: float) -> bool:
        while self._sent_times and now - self._sent_times[0] > 3600:
            self._sent_times.popleft()
        return self.max_per_hour <= 0 or len(self._sent_times) < self.max_per_hour

    def _is_dup(self, tag: str, text: str, now: float, window: float = 900.0) -> bool:
        h = hashlib.sha256((tag + "|" + text.strip().lower()).encode("utf-8", "ignore")).hexdigest()
        for hh, ts in self._recent_hashes:
            if hh == h and now - ts < window:
                return True
        self._recent_hashes.append((h, now))
        return False

    def github_issue_url(
        self,
        message: str,
        category: str = "Bug Report",
        severity: str = "Normal",
        contact: str = "",
        diagnostics: str = "",
    ) -> str:
        msg = redact(message or "").strip()
        first_line = (msg.splitlines()[0] if msg else "Issue report")[:72]
        title = f"[{category}] {first_line}"
        body_parts = [
            f"**App Version:** v{self.app_version}",
            f"**OS:** {platform.system()} {platform.release()} (Python {platform.python_version()})",
            f"**Category:** {category}  |  **Severity:** {severity}",
        ]
        if contact:
            body_parts.append(f"**Contact:** {_sanitize_inline(contact)}")
        body_parts.extend(["", "### Description", msg or "(Describe what happened)"])
        if diagnostics and diagnostics.strip():
            diag_clean = redact(diagnostics.strip())[:2200]
            body_parts.extend(["", "### Diagnostic Log (Redacted)", "```text", diag_clean, "```"])
        params = urllib.parse.urlencode({"title": title, "body": "\n".join(body_parts)})
        return f"https://github.com/{self.github_repo}/issues/new?{params}"

    def report_bug(
        self,
        message: str,
        contact: str = "",
        category: str = "Bug Report",
        severity: str = "Normal",
        diagnostics: str = "",
    ) -> tuple[bool, str]:
        if not self.enabled:
            return False, "Bug reporting is disabled in Settings."

        clean_msg = redact(message or "").strip()
        if len(clean_msg) < 12:
            return False, "Please describe the issue in at least 12 characters."
        if _REPEAT_SPAM_RE.search(clean_msg) or len(_URL_RE.findall(clean_msg)) > 2:
            return False, "Report rejected by spam filter (remove repeated characters or links)."

        cat = category if category in VALID_CATEGORIES else "Bug Report"
        sev = severity if severity in VALID_SEVERITIES else "Normal"
        clean_contact = _sanitize_inline(contact, 80)
        clean_diag = redact(diagnostics or "").strip()[:3800]

        if not self.configured():
            return self._save_locally(clean_msg, clean_contact, cat, sev, clean_diag)

        now = time.time()
        with self._lock:
            if self.user_cooldown > 0 and now - self._last_user < self.user_cooldown:
                wait = int(self.user_cooldown - (now - self._last_user)) + 1
                return False, f"Please wait {wait}s before submitting another report."
            if not self._rate_ok(now):
                return False, "Hourly submission limit reached — please try again later."
            if self._is_dup("bug", clean_msg, now):
                return False, "An identical report was already submitted recently."
            self._last_user = now
            self._sent_times.append(now)

        payload = {
            "app_version": self.app_version,
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "category": cat,
            "severity": sev,
            "message": clean_msg[: self.max_len],
            "contact": clean_contact,
            "diagnostics": clean_diag,
            "client_ts": int(now),
            "website": "",
        }
        return self._post_sync(payload)

    def _post_sync(self, payload: dict) -> tuple[bool, str]:
        try:
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self.endpoint_url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": f"911DispatchRelay/{self.app_version}",
                    "X-Relay-Client": f"911-dispatch-relay/{self.app_version}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read().decode("utf-8", "replace")
                try:
                    data = json.loads(raw) if raw else {}
                except Exception:
                    data = {}
                ref = data.get("id")
                suffix = f" (Ref: {ref})" if ref else ""
                return True, f"Report delivered securely to the developer{suffix}. Thank you!"
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                err_body = json.loads(e.read().decode("utf-8", "replace"))
                detail = str(err_body.get("error") or err_body.get("message") or "")
            except Exception:
                pass
            if e.code == 429:
                return False, detail or "Server rate limit reached — please try again later."
            if e.code == 400:
                return False, detail or "Report failed server validation."
            return False, f"Report server error (HTTP {e.code})" + (f": {detail}" if detail else "")
        except Exception as e:
            return False, f"Could not reach report server: {e}"

    def _save_locally(
        self,
        message: str,
        contact: str = "",
        category: str = "Bug Report",
        severity: str = "Normal",
        diagnostics: str = "",
    ) -> tuple[bool, str]:
        try:
            from modules import app_paths

            folder = os.path.join(app_paths.user_data_dir(), "bug_reports")
            os.makedirs(folder, exist_ok=True)
            name = "bug-" + time.strftime("%Y%m%d-%H%M%S") + ".txt"
            path = os.path.join(folder, name)
            lines = [
                f"911 Dispatch Relay v{self.app_version} — {category} ({severity})",
                "When: " + time.strftime("%Y-%m-%d %H:%M:%S"),
                f"System: {platform.system()} {platform.release()} (Python {platform.python_version()})",
                "Contact: " + (contact or "(none given)"),
                "",
                "Description:",
                message,
            ]
            if diagnostics:
                lines.extend(["", "Diagnostics (Redacted):", diagnostics])
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        except Exception as exc:
            return False, f"Could not save report locally: {exc}"
        return True, (
            f"Saved redacted report to {path}. "
            "Use 'Open GitHub Issue' or configure your relay Worker URL in config.yaml."
        )

    def report_error(self, text: str) -> None:
        if not (self.report_errors and self.configured()):
            return
        clean = redact(text or "").strip()
        if not clean:
            return
        now = time.time()
        key = _error_key(clean)
        with self._lock:
            if self.error_cooldown > 0 and now - self._error_last.get(key, 0.0) < self.error_cooldown:
                return
            if not self._rate_ok(now):
                return
            if self._is_dup("err", key, now):
                return
            self._error_last[key] = now
            self._sent_times.append(now)

        payload = {
            "app_version": self.app_version,
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "category": "Auto Error",
            "severity": "Normal",
            "message": clean[: self.max_len],
            "contact": "",
            "diagnostics": "",
            "client_ts": int(now),
            "website": "",
        }
        threading.Thread(target=self._post_sync, args=(payload,), daemon=True).start()
