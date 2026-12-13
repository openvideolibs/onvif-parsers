r"""
Query an ONVIF camera for everything it supports and write a report.

Run it from the repo with uv:

    uv run tools/onvif_probe.py --host 192.168.1.20 --port 2020 --username admin

This writes probe-report.md, which can be pasted into a GitHub issue. Serial
numbers, addresses and credentials are replaced with placeholders like IP_1
(use --no-redact to keep them).

The tool prompts for the password but you can also set the ONVIF_PASSWORD environment
variable to skip the prompt.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import datetime as dt
import getpass
import json
import logging
import os
import re
import sys
import typing
from pathlib import Path

import onvif
import zeep.exceptions
import zeep.helpers
from lxml import etree
from onvif.client import ONVIFService
from onvif.definition import SERVICES
from onvif.util import normalize_url

import onvif_parsers
from onvif_parsers import registry

if typing.TYPE_CHECKING:
    from collections.abc import Callable

WSTOP_NS = "http://docs.oasis-open.org/wsn/t-1"
TT_NS = "http://www.onvif.org/ver10/schema"
MEDIA2_NS = "http://www.onvif.org/ver20/media/wsdl"

_LOGGER = logging.getLogger("onvif_probe")

REDACTED = "REDACTED"
_IPV4_RE = re.compile(
    r"(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\w.])"
)
_MAC_RE = re.compile(
    r"(?<![\w:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![\w:-])"
)
_KEEP_IPS = frozenset({"0.0.0.0", "127.0.0.1", "255.255.255.255"})  # noqa: S104
_SECRET_RES = (
    re.compile(
        r"((?:Proxy-)?Authorization:\s*|WWW-Authenticate:\s*|(?:Set-)?Cookie:\s*)"
        r"[^\r\n]+",
        re.IGNORECASE,
    ),
    re.compile(r"(<(?:[\w-]+:)?(?:Password|Nonce)\b[^>]*>)[^<]*(?=</)", re.IGNORECASE),
    re.compile(r"(\b(?:nonce|cnonce|response|opaque)=\")[^\"]*(?=\")", re.IGNORECASE),
)
_SECRET_KEYS = frozenset(
    {"authorization", "www-authenticate", "cookie", "set-cookie", "password", "nonce"}
)


class Redactor:
    """Replace identifying values with stable placeholders (IP_1, SERIAL_1...)."""

    def __init__(self, *, enabled: bool) -> None:
        self.enabled = enabled
        self._map: dict[str, str] = {}
        self._counters: dict[str, int] = {}
        self._literal_re: re.Pattern[str] | None = None

    def placeholder(self, value: str, kind: str) -> str:
        if (existing := self._map.get(value)) is not None:
            return existing
        self._counters[kind] = self._counters.get(kind, 0) + 1
        self._map[value] = f"{kind}_{self._counters[kind]}"
        return self._map[value]

    def register(self, value: typing.Any, kind: str) -> None:
        if not isinstance(value, str) or len(value) < 3 or value in self._map:
            return
        self.placeholder(value, kind)
        self._literal_re = None

    def register_secret(self, value: str | None) -> None:
        if not value or len(value) < 3:
            return
        self._map[value] = REDACTED
        self._literal_re = None

    def text(self, value: str) -> str:
        if not self.enabled:
            return value
        for pattern in _SECRET_RES:
            value = pattern.sub(lambda m: m.group(1) + REDACTED, value)
        if self._map:
            if self._literal_re is None:
                alts = "|".join(
                    re.escape(v) for v in sorted(self._map, key=len, reverse=True)
                )
                self._literal_re = re.compile(rf"(?<!\w)(?<!\d\.)(?:{alts})(?!\w|\.\d)")
            value = self._literal_re.sub(lambda m: self._map[m.group(0)], value)
        value = _IPV4_RE.sub(
            lambda m: (
                m.group(0)
                if m.group(0) in _KEEP_IPS
                else self.placeholder(m.group(0), "IP")
            ),
            value,
        )
        return _MAC_RE.sub(lambda m: self.placeholder(m.group(0).upper(), "MAC"), value)

    def obj(self, value: typing.Any) -> typing.Any:
        if not self.enabled:
            return value
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {
                k: REDACTED
                if isinstance(k, str) and k.lower() in _SECRET_KEYS
                else self.obj(v)
                for k, v in value.items()
            }
        if isinstance(value, list | tuple):
            return [self.obj(v) for v in value]
        return value


def to_plain(value: typing.Any) -> typing.Any:
    """Convert zeep objects / lxml elements to JSON-friendly data."""
    if hasattr(value, "__values__"):
        value = zeep.helpers.serialize_object(value)
    if isinstance(value, dict):
        return {k: to_plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_plain(v) for v in value]
    if isinstance(value, etree._Element):
        # Cameras repeat every envelope namespace on each element; drop unused.
        el = copy.deepcopy(value)
        etree.cleanup_namespaces(el)
        return etree.tostring(el, pretty_print=True, encoding="unicode")
    return value


def err_str(err: BaseException) -> str:
    if isinstance(err, zeep.exceptions.Fault):
        # Many cameras send a Fault with no message; the subcode says why.
        parts = [
            str(getattr(c, "localname", c))
            for c in (err.code, *(err.subcodes or []))
            if c
        ]
        if err.message:
            parts.append(err.message)
        if err.detail is not None:
            parts.append(" ".join(err.detail.itertext()).strip())
        return "Fault: " + (" / ".join(p for p in parts if p) or "no details")
    return f"{type(err).__name__}: {err}".strip().rstrip(":")


def is_not_supported(err: BaseException) -> bool:
    text = err_str(err).lower()
    return any(
        s in text
        for s in (
            "actionnotsupported",
            "notsupported",
            "not supported",
            "not implemented",
            "notimplemented",
            "unknown action",
            "no such operation",
            "has no operation",
        )
    )


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def dig(value: typing.Any, *path: str) -> typing.Any:
    """Safely walk nested dicts, e.g. ``dig(d, "A", "B")``."""
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def as_list(value: typing.Any) -> list[typing.Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def caps_summary(caps: typing.Any) -> str:
    """One line from a flat-ish capabilities dict (top level attributes only)."""
    if not isinstance(caps, dict):
        return "ok"
    parts = [
        f"{k}={v}"
        for k, v in caps.items()
        if not k.startswith("_") and v is not None and not isinstance(v, dict | list)
    ]
    return ", ".join(parts) or "ok"


class Checks:
    """Collects check results for the report."""

    ICONS: typing.ClassVar[dict[str, str]] = {
        "ok": "✅",
        "warn": "⚠️",
        "fail": "❌",
        "info": "ℹ️",  # noqa: RUF001
        "skip": "⏭️",
    }

    def __init__(self) -> None:
        self.items: list[dict[str, typing.Any]] = []

    def add(self, section: str, name: str, status: str, summary: str) -> None:
        self.items.append(
            {"section": section, "name": name, "status": status, "summary": summary}
        )
        print(f"  {self.ICONS[status]} {section} / {name}: {summary}")


class Prober:
    """Runs read-only capability queries against one camera."""

    def __init__(self, args: argparse.Namespace, redactor: Redactor) -> None:
        self.args = args
        self.redactor = redactor
        self.checks = Checks()
        self.cam = onvif.ONVIFCamera(
            args.host,
            args.port,
            args.username or "",
            args.password or "",
            wsdl_dir=f"{Path(onvif.__file__).parent}/wsdl/",
            adjust_time=args.adjust_time,
        )
        # section -> operation label -> plain response
        self.data: dict[str, dict[str, typing.Any]] = {}
        self.device_info: dict[str, typing.Any] = {}
        self.clock_skew: float | None = None
        self.advertised_topics: dict[str, dict[str, typing.Any]] = {}
        self.recommendations: list[str] = []
        self.missing_services: set[str] = set()

    async def query(
        self,
        section: str,
        service: str,
        operation: str,
        params: dict[str, typing.Any] | None = None,
        *,
        label: str | None = None,
        summarize: Callable[[typing.Any], str] | None = None,
    ) -> typing.Any:
        """Call one operation, record the result, return plain data or None."""
        label = label or operation
        if service in self.missing_services:
            return None
        try:
            if service == "ruleengine":
                svc = await self._rule_engine_service()
            else:
                svc = await self.cam.create_onvif_service(service)
        except Exception:  # noqa: BLE001
            # One row per missing service, not one per operation.
            self.missing_services.add(service)
            self.checks.add(section, f"{service} service", "skip", "not advertised")
            return None
        try:
            result = await getattr(svc, operation)(params)
        except Exception as err:  # noqa: BLE001
            if is_not_supported(err):
                self.checks.add(
                    section, label, "skip", f"not supported ({err_str(err)})"
                )
            else:
                self.checks.add(section, label, "fail", err_str(err))
            return None
        plain = to_plain(result)
        self.data.setdefault(section, {})[label] = plain
        try:
            if plain is None or plain == []:
                summary = "empty response"
            else:
                summary = summarize(plain) if summarize else "ok"
        except Exception as err:  # noqa: BLE001
            summary = f"ok (summary failed: {err_str(err)})"
        self.checks.add(section, label, "ok", summary)
        return plain

    async def _rule_engine_service(self) -> ONVIFService:
        """
        Analytics rules are on a second binding at the same address.

        The library only creates AnalyticsEngineBinding, so build this one here.
        """
        key = ("analytics", "RuleEngine")
        if key in self.cam.services:
            return self.cam.services[key]
        xaddr, wsdl, binding = self.cam.get_definition("analytics")
        svc = ONVIFService(
            xaddr,
            self.cam.user,
            self.cam.passwd,
            wsdl,
            self.cam.encrypt,
            no_cache=self.cam.no_cache,
            dt_diff=self.cam.dt_diff,
            binding_name=binding.replace("AnalyticsEngineBinding", "RuleEngineBinding"),
            binding_key=key,
        )
        await svc.setup()
        self.cam.services[key] = svc
        return svc

    def _register_id(self, value: typing.Any, kind: str) -> None:
        """Redact an identifier, unless it's just the model name (Tapo does this)."""
        model = (
            f"{self.device_info.get('Manufacturer')} {self.device_info.get('Model')}"
        )
        if isinstance(value, str) and value in model:
            return
        self.redactor.register(value, kind)

    async def probe_device(self) -> bool:
        section = "Device"
        devicemgmt = await self.cam.create_devicemgmt_service()

        # Clock first: it doesn't need auth and explains auth failures.
        try:
            try:
                sysdt = await devicemgmt.authless_GetSystemDateAndTime()
            except Exception:  # noqa: BLE001
                sysdt = await devicemgmt.GetSystemDateAndTime()
            self.data.setdefault(section, {})["GetSystemDateAndTime"] = to_plain(sysdt)
            u = sysdt.UTCDateTime
            if u is None:
                self.checks.add(section, "Clock", "warn", "no UTCDateTime returned")
            else:
                cam_time = dt.datetime(
                    u.Date.Year,
                    u.Date.Month,
                    u.Date.Day,
                    u.Time.Hour,
                    u.Time.Minute,
                    u.Time.Second,
                    tzinfo=dt.UTC,
                )
                self.clock_skew = (cam_time - utcnow()).total_seconds()
                status = "ok" if abs(self.clock_skew) <= 5 else "warn"
                tz = getattr(getattr(sysdt, "TimeZone", None), "TZ", "?")
                self.checks.add(
                    section,
                    "Clock",
                    status,
                    f"skew {self.clock_skew:+.0f}s, "
                    f"{getattr(sysdt, 'DateTimeType', '?')}, TZ {tz}",
                )
                if status == "warn":
                    self.recommendations.append(
                        f"Camera clock is off by {self.clock_skew:+.0f}s. Fix NTP "
                        "on the camera: skew breaks WS-UsernameToken auth and "
                        "subscription termination times."
                    )
        except Exception as err:  # noqa: BLE001
            self.checks.add(section, "Clock", "fail", err_str(err))

        try:
            info = await devicemgmt.GetDeviceInformation()
        except Exception as err:  # noqa: BLE001
            self.checks.add(section, "GetDeviceInformation", "fail", err_str(err))
            if isinstance(err, TimeoutError | OSError) or "connect" in str(err).lower():
                self.recommendations.append(
                    f"Can't reach the camera at {self.args.host}:{self.args.port}: "
                    "check the IP and the ONVIF port (often 80, 2020 on Tapo, "
                    "8000/8899 on others) and that ONVIF is enabled."
                )
            else:
                self.recommendations.append(
                    "GetDeviceInformation failed: check username/password, that "
                    "the user is an ONVIF user (often separate from the app "
                    "account), and the clock (try --adjust-time)."
                )
            return False
        self.device_info = to_plain(info)
        self.data[section]["GetDeviceInformation"] = self.device_info
        self._register_id(self.device_info.get("SerialNumber"), "SERIAL")
        self._register_id(self.device_info.get("HardwareId"), "HWID")
        self.checks.add(
            section,
            "GetDeviceInformation",
            "ok",
            f"{info.Manufacturer} {info.Model} firmware {info.FirmwareVersion} "
            f"(auth ok)",
        )

        try:
            await self.cam.update_xaddrs()
            caps = await self.cam.get_capabilities()
            self.data[section]["GetCapabilities"] = to_plain(caps)
            present = sorted(k for k, v in (caps or {}).items() if v)
            self.checks.add(
                section, "GetCapabilities", "ok", "categories: " + ", ".join(present)
            )
        except Exception as err:  # noqa: BLE001
            self.checks.add(section, "GetCapabilities", "fail", err_str(err))
            return False

        services = await self.query(
            section,
            "devicemgmt",
            "GetServices",
            {"IncludeCapability": True},
            summarize=lambda s: ", ".join(
                f"{x['Namespace'].removeprefix('http://www.onvif.org/')} "
                f"v{dig(x, 'Version', 'Major')}.{dig(x, 'Version', 'Minor')}"
                for x in as_list(s)
            ),
        )
        self._fill_xaddrs(services)

        await self.query(
            section, "devicemgmt", "GetServiceCapabilities", summarize=self._dev_caps
        )
        await self.query(
            section,
            "devicemgmt",
            "GetScopes",
            summarize=lambda s: ", ".join(
                str(x.get("ScopeItem", "")).removeprefix("onvif://www.onvif.org/")
                for x in as_list(s)
            ),
        )
        hostname = await self.query(
            section,
            "devicemgmt",
            "GetHostname",
            summarize=lambda h: f"FromDHCP={h.get('FromDHCP')}",
        )
        self._register_id(dig(hostname, "Name"), "HOSTNAME")
        ifaces = await self.query(
            section,
            "devicemgmt",
            "GetNetworkInterfaces",
            summarize=lambda s: f"{len(as_list(s))} interface(s)",
        )
        for iface in as_list(ifaces):
            self.redactor.register(dig(iface, "Info", "HwAddress"), "MAC")
        await self.query(
            section,
            "devicemgmt",
            "GetNetworkProtocols",
            summarize=lambda s: ", ".join(
                f"{p['Name']}{as_list(p.get('Port'))}"
                f"{'' if p.get('Enabled') else ' (off)'}"
                for p in as_list(s)
            ),
        )
        await self.query(
            section,
            "devicemgmt",
            "GetNTP",
            summarize=lambda n: f"FromDHCP={n.get('FromDHCP')}",
        )
        await self.query(
            section,
            "devicemgmt",
            "GetDiscoveryMode",
            summarize=str,
        )
        await self.query(
            section,
            "devicemgmt",
            "GetRelayOutputs",
            summarize=lambda s: f"{len(as_list(s))} relay output(s)",
        )
        return True

    @staticmethod
    def _dev_caps(caps: typing.Any) -> str:
        parts = []
        for group in ("Network", "Security", "System"):
            g = dig(caps, group)
            if isinstance(g, dict):
                on = [
                    k
                    for k, v in g.items()
                    if v is True
                    or (isinstance(v, int) and not isinstance(v, bool) and v)
                ]
                parts.append(f"{group}: {', '.join(on) or '-'}")
        return "; ".join(parts) or "ok"

    def _fill_xaddrs(self, services: typing.Any) -> None:
        """GetCapabilities misses newer services (DeviceIO, Recording...)."""
        by_ns = {d["ns"]: name for name, d in SERVICES.items()}
        for svc in as_list(services):
            ns = svc.get("Namespace")
            if ns in by_ns and ns not in self.cam.xaddrs and svc.get("XAddr"):
                self.cam.xaddrs[ns] = normalize_url(svc["XAddr"])
            if ns == MEDIA2_NS:
                self.checks.add(
                    "Media",
                    "Media2",
                    "info",
                    "Media2 (ver20) advertised; this tool queries Media (ver10) only",
                )

    async def probe_media(self) -> list[dict[str, typing.Any]]:
        section = "Media"
        await self.query(
            section, "media", "GetServiceCapabilities", summarize=caps_summary
        )
        await self.query(
            section,
            "media",
            "GetVideoSources",
            summarize=lambda s: ", ".join(
                f"{v.get('token')} {dig(v, 'Resolution', 'Width')}x"
                f"{dig(v, 'Resolution', 'Height')}@{v.get('Framerate')}"
                for v in as_list(s)
            ),
        )
        await self.query(
            section,
            "media",
            "GetAudioSources",
            summarize=lambda s: f"{len(as_list(s))} audio source(s)",
        )
        await self.query(
            section,
            "media",
            "GetAudioOutputs",
            summarize=lambda s: f"{len(as_list(s))} audio output(s)",
        )
        profiles = as_list(
            await self.query(
                section, "media", "GetProfiles", summarize=self._profiles_summary
            )
        )
        for prof in profiles:
            token = prof.get("token")
            if not token:
                continue
            await self.query(
                section,
                "media",
                "GetStreamUri",
                {
                    "StreamSetup": {
                        "Stream": "RTP-Unicast",
                        "Transport": {"Protocol": "RTSP"},
                    },
                    "ProfileToken": token,
                },
                label=f"GetStreamUri[{token}]",
                summarize=lambda u: str(u.get("Uri")),
            )
            uri = await self.query(
                section,
                "media",
                "GetSnapshotUri",
                {"ProfileToken": token},
                label=f"GetSnapshotUri[{token}]",
                summarize=lambda u: str(u.get("Uri")),
            )
            if uri and not self.args.skip_snapshot:
                await self._fetch_snapshot(section, token)
        return profiles

    @staticmethod
    def _profiles_summary(profiles: typing.Any) -> str:
        out = []
        for p in as_list(profiles):
            enc = p.get("VideoEncoderConfiguration") or {}
            res = enc.get("Resolution") or {}
            extras = [
                name
                for key, name in (
                    ("PTZConfiguration", "PTZ"),
                    ("VideoAnalyticsConfiguration", "analytics"),
                    ("AudioEncoderConfiguration", "audio"),
                )
                if p.get(key)
            ]
            out.append(
                f"{p.get('token')} ({enc.get('Encoding')} "
                f"{res.get('Width')}x{res.get('Height')}"
                + (f", {'+'.join(extras)}" if extras else "")
                + ")"
            )
        return f"{len(out)} profile(s): " + ", ".join(out)

    async def _fetch_snapshot(self, section: str, token: str) -> None:
        label = f"Snapshot[{token}]"
        try:
            image = await self.cam.get_snapshot(token)
        except Exception as err:  # noqa: BLE001
            self.checks.add(section, label, "fail", err_str(err))
            return
        if not image:
            self.checks.add(section, label, "fail", "no image returned")
            return
        kind = (
            "JPEG"
            if image[:2] == b"\xff\xd8"
            else "PNG"
            if image[:4] == b"\x89PNG"
            else "unknown format"
        )
        self.checks.add(section, label, "ok", f"{len(image)} bytes, {kind}")

    async def probe_ptz(self, profiles: list[dict[str, typing.Any]]) -> None:
        section = "PTZ"
        await self.query(
            section, "ptz", "GetServiceCapabilities", summarize=caps_summary
        )
        nodes = await self.query(
            section,
            "ptz",
            "GetNodes",
            summarize=lambda s: ", ".join(
                f"{n.get('Name') or n.get('token')} "
                f"(presets max {n.get('MaximumNumberOfPresets')}, "
                f"home {n.get('HomeSupported')})"
                for n in as_list(s)
            ),
        )
        if nodes is None:
            return
        await self.query(
            section,
            "ptz",
            "GetConfigurations",
            summarize=lambda s: f"{len(as_list(s))} configuration(s)",
        )
        for prof in profiles:
            if prof.get("PTZConfiguration") and prof.get("token"):
                await self.query(
                    section,
                    "ptz",
                    "GetPresets",
                    {"ProfileToken": prof["token"]},
                    label=f"GetPresets[{prof['token']}]",
                    summarize=lambda s: f"{len(as_list(s))} preset(s)",
                )
                break

    async def probe_imaging(self) -> None:
        section = "Imaging"
        await self.query(
            section, "imaging", "GetServiceCapabilities", summarize=caps_summary
        )
        sources = as_list(dig(self.data, "Media", "GetVideoSources"))
        for src in sources:
            token = src.get("token")
            if not token:
                continue
            await self.query(
                section,
                "imaging",
                "GetImagingSettings",
                {"VideoSourceToken": token},
                label=f"GetImagingSettings[{token}]",
                summarize=lambda s: ", ".join(
                    k for k, v in s.items() if v is not None and not k.startswith("_")
                ),
            )
            await self.query(
                section,
                "imaging",
                "GetOptions",
                {"VideoSourceToken": token},
                label=f"GetOptions[{token}]",
                summarize=lambda s: ", ".join(
                    k for k, v in s.items() if v is not None and not k.startswith("_")
                ),
            )

    async def probe_deviceio(self) -> None:
        section = "DeviceIO"
        await self.query(
            section, "deviceio", "GetServiceCapabilities", summarize=caps_summary
        )
        await self.query(
            section,
            "deviceio",
            "GetDigitalInputs",
            summarize=lambda s: f"{len(as_list(s))} digital input(s)",
        )
        await self.query(
            section,
            "deviceio",
            "GetRelayOutputs",
            summarize=lambda s: f"{len(as_list(s))} relay output(s)",
        )

    async def probe_analytics(self, profiles: list[dict[str, typing.Any]]) -> None:
        section = "Analytics"
        await self.query(
            section, "analytics", "GetServiceCapabilities", summarize=caps_summary
        )
        tokens = sorted(
            {
                tok
                for p in profiles
                if (tok := dig(p, "VideoAnalyticsConfiguration", "token"))
            }
        )
        if not tokens:
            self.checks.add(
                section, "Configurations", "info", "no profile has analytics config"
            )

        def names(key: str) -> Callable[[typing.Any], str]:
            return lambda s: ", ".join(
                str(x.get("Name"))
                for x in as_list(dig(s, key) if isinstance(s, dict) else s)
            )

        for tok in tokens:
            for service, op, key in (
                (
                    "analytics",
                    "GetSupportedAnalyticsModules",
                    "AnalyticsModuleDescription",
                ),
                ("analytics", "GetAnalyticsModules", None),
                ("ruleengine", "GetSupportedRules", "RuleDescription"),
                ("ruleengine", "GetRules", None),
            ):
                await self.query(
                    section,
                    service,
                    op,
                    {"ConfigurationToken": tok},
                    label=f"{op}[{tok}]",
                    summarize=names(key)
                    if key
                    else lambda s: ", ".join(
                        f"{x.get('Name')} ({x.get('Type')})" for x in as_list(s)
                    ),
                )

    async def probe_recording(self) -> None:
        section = "Recording"
        for service in ("recording", "search", "replay", "receiver"):
            await self.query(
                section,
                service,
                "GetServiceCapabilities",
                label=f"{service} GetServiceCapabilities",
                summarize=caps_summary,
            )
        await self.query(
            section,
            "recording",
            "GetRecordings",
            summarize=lambda s: f"{len(as_list(s))} recording(s)",
        )

    async def probe_events(self) -> None:
        section = "Events"
        caps = await self.query(
            section, "events", "GetServiceCapabilities", summarize=caps_summary
        )
        if isinstance(caps, dict):
            if caps.get("WSPullPointSupport") is False:
                self.recommendations.append(
                    "Camera reports WSPullPointSupport=false: use webhook."
                )
            max_pp = caps.get("MaxPullPoints")
            if isinstance(max_pp, int) and max_pp <= 2:
                self.recommendations.append(
                    f"MaxPullPoints={max_pp}: other ONVIF clients (NVR, vendor "
                    "tools) will compete with Home Assistant for subscriptions."
                )

        try:
            events = await self.cam.create_events_service()
            props = await events.GetEventProperties()
        except Exception as err:  # noqa: BLE001
            self.checks.add(section, "GetEventProperties", "fail", err_str(err))
            return

        topic_set = getattr(getattr(props, "TopicSet", None), "_value_1", None) or []
        for el in topic_set:
            self._walk_topics(el, [], None)
        self.data.setdefault(section, {})["GetEventProperties"] = {
            "FixedTopicSet": getattr(props, "FixedTopicSet", None),
            "TopicNamespaceLocation": list(
                getattr(props, "TopicNamespaceLocation", None) or []
            ),
            "MessageContentFilterDialect": list(
                getattr(props, "MessageContentFilterDialect", None) or []
            ),
            "TopicSet": [to_plain(el) for el in topic_set],
        }
        counts: dict[str, int] = {}
        for t in self.advertised_topics.values():
            counts[t["parser"]] = counts.get(t["parser"], 0) + 1
        self.checks.add(
            section,
            "GetEventProperties",
            "ok" if self.advertised_topics else "warn",
            f"{len(self.advertised_topics)} topics ("
            + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
            + ")",
        )
        missing = sorted(
            t for t, i in self.advertised_topics.items() if i["parser"] == "no parser"
        )
        if missing:
            self.recommendations.append(
                f"{len(missing)} advertised topic(s) have no onvif-parsers parser "
                "and won't create entities: " + ", ".join(f"`{t}`" for t in missing)
            )

    def _walk_topics(
        self, el: typing.Any, path: list[str], parent_ns: str | None
    ) -> None:
        if not isinstance(el.tag, str):  # comments etc.
            return
        qn = etree.QName(el)
        if qn.namespace == TT_NS and qn.localname == "MessageDescription":
            return
        if parent_ns is None or (qn.namespace and qn.namespace != parent_ns):
            name = f"{el.prefix}:{qn.localname}" if el.prefix else qn.localname
        else:
            name = qn.localname
        path = [*path, name]
        if el.get(f"{{{WSTOP_NS}}}topic") == "true":
            topic = "/".join(path)
            self.advertised_topics[topic] = {
                "parser": parser_status(topic),
                "description": self._message_description(el),
            }
        for child in el:
            self._walk_topics(child, path, qn.namespace)

    @staticmethod
    def _message_description(el: typing.Any) -> dict[str, typing.Any]:
        desc: dict[str, typing.Any] = {}
        md = el.find(f"{{{TT_NS}}}MessageDescription")
        if md is None:
            return desc
        if md.get("IsProperty") is not None:
            desc["IsProperty"] = md.get("IsProperty")
        for part in ("Source", "Key", "Data"):
            node = md.find(f"{{{TT_NS}}}{part}")
            if node is None:
                continue
            desc[part] = [
                {"Name": item.get("Name"), "Type": item.get("Type")}
                for item in node
                if isinstance(item.tag, str)
            ]
        return desc

    async def run(self) -> None:
        try:
            print("== Device")
            if not await self.probe_device():
                return
            print("== Events")
            await self.probe_events()
            print("== Media")
            profiles = await self.probe_media()
            print("== PTZ")
            await self.probe_ptz(profiles)
            print("== Imaging")
            await self.probe_imaging()
            print("== DeviceIO")
            await self.probe_deviceio()
            print("== Analytics")
            await self.probe_analytics(profiles)
            print("== Recording")
            await self.probe_recording()
        finally:
            await self.cam.close()

    def report_data(self) -> dict[str, typing.Any]:
        version_file = Path(onvif.__file__).parent / "version.txt"
        data = {
            "generated": utcnow().isoformat(),
            "tool_versions": {
                "onvif_parsers": onvif_parsers.__version__,
                "onvif_zeep_async": version_file.read_text().strip()
                if version_file.exists()
                else None,
                "python": sys.version.split()[0],
            },
            "target": {"host": self.args.host, "port": self.args.port},
            "device_info": self.device_info,
            "clock_skew_seconds": self.clock_skew,
            "recommendations": self.recommendations,
            "checks": self.checks.items,
            "topics": self.advertised_topics,
            "responses": self.data,
        }
        return self.redactor.obj(json.loads(json.dumps(data, default=str)))


def parser_status(topic: str) -> str:
    if registry.is_ignored(topic):
        return "ignored"
    return "has parser" if registry.get_parser(topic) else "no parser"


def render_markdown(data: dict[str, typing.Any]) -> str:
    icons = Checks.ICONS
    info = data.get("device_info") or {}
    out = [
        "# ONVIF probe report",
        "",
        (
            f"- **Camera:** {info.get('Manufacturer', '?')} {info.get('Model', '?')}, "
            f"firmware {info.get('FirmwareVersion', '?')}"
        ),
        f"- **Target:** {data['target']['host']}:{data['target']['port']}",
        f"- **Generated:** {data['generated']}",
        "- **Versions:** "
        + ", ".join(f"{k} {v}" for k, v in data["tool_versions"].items()),
        "",
    ]
    if data["recommendations"]:
        out += ["## Recommendations", ""]
        out += [f"- {r}" for r in data["recommendations"]]
        out.append("")
    out += ["## Summary", "", "| | Section | Check | Result |", "|---|---|---|---|"]
    for c in data["checks"]:
        summary = str(c["summary"]).replace("|", "\\|").replace("\n", " ")
        out.append(
            f"| {icons[c['status']]} | {c['section']} | {c['name']} | {summary} |"
        )
    out += [
        "",
        "## Event topics",
        "",
        "| Topic | Parser | Property | Source | Data |",
        "|---|---|---|---|---|",
    ]
    for topic, row in sorted(data["topics"].items()):
        desc = row.get("description") or {}

        def items(part: str, d: dict[str, typing.Any] = desc) -> str:
            return (
                ", ".join(f"{i['Name']}: {i['Type']}" for i in d.get(part, [])) or "-"
            )

        out.append(
            f"| `{topic}` | {row['parser']} | {desc.get('IsProperty', '-')} "
            f"| {items('Source')} | {items('Data')} |"
        )
    if not data["topics"]:
        out.append("| (none) | | | | |")
    out.append("")
    for section, responses in data["responses"].items():
        out += [
            f"<details><summary>{section} raw responses</summary>",
            "",
            "```json",
            json.dumps(responses, indent=2, default=str),
            "```",
            "",
            "</details>",
            "",
        ]
    return "\n".join(out)


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--host", default=os.environ.get("ONVIF_HOST"))
    p.add_argument("--port", type=int, default=int(os.environ.get("ONVIF_PORT", "80")))
    p.add_argument("--username", default=os.environ.get("ONVIF_USERNAME"))
    p.add_argument(
        "--password",
        default=os.environ.get("ONVIF_PASSWORD"),
        help="Prefer ONVIF_PASSWORD env var or the prompt (keeps it out of history).",
    )
    p.add_argument(
        "--adjust-time",
        action="store_true",
        help="Compensate for camera clock skew in auth.",
    )
    p.add_argument("--output-dir", type=Path, default=Path())
    p.add_argument(
        "--no-redact",
        dest="redact",
        action="store_false",
        help="Don't redact output. Private debugging only.",
    )
    p.add_argument(
        "--skip-snapshot", action="store_true", help="Don't download snapshots."
    )
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    if not args.host:
        p.error("--host or ONVIF_HOST is required")
    if args.username and args.password is None:
        if not sys.stdin.isatty():
            p.error("--password or ONVIF_PASSWORD is required")
        args.password = getpass.getpass(f"Password for {args.username}: ")
    return args


async def amain(args: argparse.Namespace) -> int:
    redactor = Redactor(enabled=args.redact)
    redactor.register(args.host, "HOST")
    redactor.register(args.username, "USER")
    redactor.register_secret(args.password)

    prober = Prober(args, redactor)
    try:
        await prober.run()
    finally:
        data = prober.report_data()
        args.output_dir.mkdir(parents=True, exist_ok=True)
        md_path = args.output_dir / "probe-report.md"
        md_path.write_text(render_markdown(data))
        print(f"\nWrote {md_path.resolve()}")
        if not args.redact:
            print("WARNING: --no-redact was used; do not share this file.")
    return 0


def main() -> None:
    args = parse_args(sys.argv[1:])
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        sys.exit(asyncio.run(amain(args)))
    except KeyboardInterrupt:
        print("Interrupted.")
        sys.exit(130)


if __name__ == "__main__":
    main()
