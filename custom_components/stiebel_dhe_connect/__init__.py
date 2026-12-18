"""DHE Connect custom integration."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .action_error_helpers import translated_homeassistant_error
from .async_helpers import (
    cancel_task_if_pending,
    create_background_task,
    task_cancel_callback,
)
from .client import DHEClient
from .config_entry_helpers import entry_target, merged_entry_data
from .connection_helpers import normalize_host, validate_port
from .connection_probe import async_can_connect as _async_can_connect
from .const import (
    CONF_TOKEN,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DOMAIN,
    PLATFORMS,
)
from .entity_helpers import (
    DEVICE_MANUFACTURER,
    device_registry_model,
    device_registry_sw_version,
)
from .ha_compat import HA_2026_11
from .protocol import ID_DEVICE_INFO
from .repair_issues import (
    DEVICE_UNREACHABLE_ISSUE,
    DISCOVERY_CONFLICT_ISSUE,
    HOST_CHANGED_OR_UNREACHABLE_ISSUE,
    PAIRING_REQUIRED_ISSUE,
    TOKEN_INVALID_ISSUE,
    async_create_repair_issue,
    async_delete_repair_issues,
)
from .runtime_helpers import (
    clear_runtime_data,
    iter_loaded_runtime_data,
    set_runtime_data,
)
from .services import (
    async_register_services as _async_register_services,
)
from .services import (
    async_unregister_services as _async_unregister_services,
)
from .token_file_helpers import token_file_for_target
from .token_storage import ConfigEntryTokenStore, async_migrate_legacy_token_files

_LOGGER = logging.getLogger(__name__)
_EntryReloadSignature = tuple[
    tuple[tuple[str, str], ...],
    tuple[tuple[str, str], ...],
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STALE_SENSOR_STATISTIC_TRANSLATION_KEYS = frozenset(
    {
        "odb_possible_energy_saving",
        "odb_actual_water_saving",
    }
)


@dataclass
class DHEConnectRuntimeData:
    """Runtime data for the integration."""

    client: DHEClient
    name: str
    entry_reload_signature: _EntryReloadSignature = ((), ())
    start_task: asyncio.Task[Any] | None = None
    reauth_clear_task: asyncio.Task[Any] | None = None
    connected_cleanup_task: asyncio.Task[Any] | None = None


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up integration-wide services."""
    del config
    _async_register_services(hass, _resolve_runtime)
    return True


def _entry_target_or_raise(entry: ConfigEntry) -> tuple[str, int]:
    """Return merged host/port target or raise a translated config-entry error."""
    target = entry_target(entry)
    if target is None:
        raise translated_homeassistant_error(
            "Invalid DHE host/port in config entry",
            translation_key="dhe_invalid_config_entry",
        )
    return target


def _entry_display_name(entry: ConfigEntry, data: Mapping[str, Any]) -> str:
    """Return a normalized display name for one config entry."""
    return str(data.get(CONF_NAME, entry.title or DEFAULT_NAME)).strip() or DEFAULT_NAME


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool | None:
    """Set up DHE Connect from a config entry."""
    data = merged_entry_data(entry)
    target = _entry_target_or_raise(entry)
    reachable_target = await _async_first_reachable_entry_target(hass, entry, target)
    if reachable_target is None:
        name = _entry_display_name(entry, data)
        host, port = target
        async_create_repair_issue(
            hass,
            entry.entry_id,
            _setup_unreachable_issue_type(entry, target),
            name,
            placeholders={CONF_HOST: host, CONF_PORT: port},
        )
        raise ConfigEntryNotReady("Could not connect to DHE before setup")
    host, port = reachable_target
    await async_migrate_legacy_token_files(
        hass,
        entry,
        _legacy_token_files_for_entry(entry, target, reachable_target),
    )
    data = merged_entry_data(entry)
    name = _entry_display_name(entry, data)

    token_file = token_file_for_target(host, port)

    client = DHEClient(
        hass=hass,
        host=host,
        port=port,
        token_file=token_file,
        name="Home Assistant",
        token_store=ConfigEntryTokenStore(hass, entry),
    )
    client.device_identifier = _device_identifier_for_entry(entry)

    runtime = DHEConnectRuntimeData(
        client=client,
        name=name,
        entry_reload_signature=_entry_reload_signature(entry),
    )
    set_runtime_data(entry, runtime)

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOGGER.exception(
            "Failed to initialize DHE platforms for entry=%s",
            entry.entry_id,
        )
        clear_runtime_data(entry)
        raise
    _async_register_device_registry_updates(hass, entry, client)
    _async_clear_stale_sensor_statistic_issues(hass, entry)
    _async_register_services(hass, _resolve_runtime)
    if CONF_HOST in entry.options or CONF_PORT in entry.options:
        _register_target_confirmation(hass, entry, runtime, reachable_target)
    _async_register_reauth_trigger(hass, entry, client)
    runtime.start_task = _start_client_background(hass, entry, client)
    entry.async_on_unload(task_cancel_callback(runtime.start_task))
    entry.async_on_unload(_runtime_task_cancel_callback(runtime, "reauth_clear_task"))
    entry.async_on_unload(
        _runtime_task_cancel_callback(runtime, "connected_cleanup_task")
    )
    async_delete_repair_issues(hass, entry.entry_id)
    _async_clear_config_entry_reauth(hass, entry)
    _async_schedule_config_entry_reauth_clear(hass, entry)
    _async_schedule_connected_issue_cleanup(hass, entry, client)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return None if HA_2026_11 else True


async def _async_first_reachable_entry_target(
    hass: HomeAssistant,
    entry: ConfigEntry,
    primary_target: tuple[str, int],
) -> tuple[str, int] | None:
    """Return the first reachable target, allowing Zeroconf hostname fallbacks."""
    for host, port in _entry_setup_target_candidates(entry, primary_target):
        if await _async_can_connect(hass, host, port):
            return host, port
    return None


def _entry_setup_target_candidates(
    entry: ConfigEntry,
    primary_target: tuple[str, int],
) -> tuple[tuple[str, int], ...]:
    """Return setup targets in preference order without changing entry data."""
    candidates = [primary_target]
    data_target = _target_from_entry_data(entry)
    if data_target is not None and data_target not in candidates:
        candidates.append(data_target)
    return tuple(candidates)


def _target_from_entry_data(entry: ConfigEntry) -> tuple[str, int] | None:
    """Return the original config-entry data target, ignoring option overrides."""
    try:
        return (
            normalize_host(str(entry.data[CONF_HOST])),
            validate_port(entry.data.get(CONF_PORT, DEFAULT_PORT)),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _setup_unreachable_issue_type(
    entry: ConfigEntry,
    merged_target: tuple[str, int],
) -> str:
    """Classify setup-time unreachable targets."""
    data_target = _target_from_entry_data(entry)
    if data_target is not None and data_target != merged_target:
        return HOST_CHANGED_OR_UNREACHABLE_ISSUE
    return DEVICE_UNREACHABLE_ISSUE


def _device_identifier_for_entry(entry: ConfigEntry) -> str:
    """Return the stable HA device identifier for one config entry."""
    if entry.unique_id:
        return f"device:{entry.unique_id}"
    return f"entry:{entry.entry_id}"


def _async_register_device_registry_updates(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: DHEClient,
) -> None:
    """Keep the HA device registry aligned with DHE runtime device metadata."""
    last_metadata: tuple[str, str | None] | None = None

    @callback
    def _apply_device_registry_update() -> None:
        nonlocal last_metadata
        metadata = _device_registry_metadata(client)
        if metadata == last_metadata:
            return
        if _async_update_device_registry_info(hass, entry, client, metadata):
            last_metadata = metadata

    @callback
    def _handle_measurement_update(odb_id: int, _value: Any) -> None:
        if odb_id == ID_DEVICE_INFO:
            _apply_device_registry_update()

    _apply_device_registry_update()
    entry.async_on_unload(
        client.add_measurement_callback(_handle_measurement_update, replay=True)
    )


def _device_registry_metadata(client: DHEClient) -> tuple[str, str | None]:
    """Return model and firmware values for the HA device registry."""
    raw_device_info = getattr(client, "last_device_info", {})
    device_info = raw_device_info if isinstance(raw_device_info, Mapping) else {}
    return (
        device_registry_model(device_info),
        device_registry_sw_version(device_info),
    )


def _async_update_device_registry_info(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: DHEClient,
    metadata: tuple[str, str | None],
) -> bool:
    """Update the manufacturer and runtime model/firmware of one HA device."""
    device_registry = dr.async_get(hass)
    device_entry = _async_entry_device(device_registry, entry, client)
    if device_entry is None:
        return False

    model, sw_version = metadata
    device_registry.async_update_device(
        device_entry.id,
        manufacturer=DEVICE_MANUFACTURER,
        model=model,
        sw_version=sw_version,
    )
    return True


def _async_entry_device(
    device_registry: dr.DeviceRegistry,
    entry: ConfigEntry,
    client: DHEClient,
) -> dr.DeviceEntry | None:
    """Return the canonical HA device entry for one DHE config entry."""
    stable_identifier = getattr(client, "device_identifier", None)
    devices = [
        device
        for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id)
        if any(domain == DOMAIN for domain, _identifier in device.identifiers)
    ]
    if not devices:
        return None
    if stable_identifier:
        stable_key = (DOMAIN, stable_identifier)
        if device := next(
            (device for device in devices if stable_key in device.identifiers),
            None,
        ):
            return device
    return devices[0]


@callback
def _async_clear_stale_sensor_statistic_issues(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Clear HA statistic issues caused by older invalid saving sensor classes."""
    entity_registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id):
        if entity.platform != DOMAIN:
            continue
        if entity.translation_key not in STALE_SENSOR_STATISTIC_TRANSLATION_KEYS:
            continue
        ir.async_delete_issue(
            hass,
            "sensor",
            f"mean_type_changed_{entity.entity_id}",
        )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool | None:
    """Unload a config entry."""
    runtime = getattr(entry, "runtime_data", None)
    unloaded_result = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    unloaded = bool(unloaded_result)

    if unloaded:
        if runtime is not None:
            if runtime.start_task is not None:
                await cancel_task_if_pending(runtime.start_task)
            await runtime.client.stop()
        clear_runtime_data(entry)
        if not any(iter_loaded_runtime_data(hass)):
            _async_unregister_services(hass)

    if not unloaded:
        if HA_2026_11:
            raise ConfigEntryError("Could not unload DHE platforms")
        return False
    return None if HA_2026_11 else True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clear entry-owned Repairs, including on HA before native ownership."""
    async_delete_repair_issues(hass, entry.entry_id)


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when runtime-relevant entry data or options change."""
    signature = _entry_reload_signature(entry)
    runtime = getattr(entry, "runtime_data", None)
    if isinstance(runtime, DHEConnectRuntimeData):
        if runtime.entry_reload_signature == signature:
            return
        runtime.entry_reload_signature = signature
    await hass.config_entries.async_reload(entry.entry_id)


def _entry_reload_signature(entry: ConfigEntry) -> _EntryReloadSignature:
    """Return the config-entry fields that require a runtime reload."""
    return _reload_signature(entry.data, entry.options)


def _reload_signature(data: Mapping[str, Any], options: Mapping[str, Any]) -> _EntryReloadSignature:
    return (_mapping_signature({k: v for k, v in data.items() if k != CONF_TOKEN}), _mapping_signature(options))


def _mapping_signature(mapping: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """Return a stable comparable signature for mapping values."""
    return tuple(sorted((str(key), repr(value)) for key, value in mapping.items()))


def _legacy_token_files_for_entry(
    entry: ConfigEntry,
    primary_target: tuple[str, int],
    reachable_target: tuple[str, int],
) -> tuple[str, ...]:
    """Return legacy token files that may belong to a config entry."""
    targets = [reachable_target]
    targets.extend(_entry_setup_target_candidates(entry, primary_target))
    token_files: list[str] = []
    seen: set[str] = set()
    for host, port in targets:
        token_file = token_file_for_target(host, port)
        if token_file in seen:
            continue
        seen.add(token_file)
        token_files.append(token_file)
    return tuple(token_files)


def _start_client_background(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: DHEClient,
) -> asyncio.Task[Any]:
    """Start the persistent DHE session without blocking entity setup."""
    return entry.async_create_background_task(
        hass, client.start(), "stiebel_dhe_connect_start"
    )


def _runtime_task_cancel_callback(
    runtime: DHEConnectRuntimeData,
    task_attr: str,
) -> Callable[[], None]:
    """Return a stable unload callback for a replaceable runtime task slot."""

    def _cancel_runtime_task() -> None:
        task = getattr(runtime, task_attr, None)
        if task is not None and not task.done():
            task.cancel()

    return _cancel_runtime_task


def _track_runtime_task(
    runtime: DHEConnectRuntimeData,
    task_attr: str,
    task: asyncio.Task[Any],
    label: str,
) -> None:
    """Keep only the latest scheduled runtime task referenced by the entry."""
    setattr(runtime, task_attr, task)

    def _clear_runtime_task(done_task: asyncio.Task[Any]) -> None:
        if getattr(runtime, task_attr, None) is done_task:
            setattr(runtime, task_attr, None)
        try:
            done_task.result()
        except asyncio.CancelledError:
            return
        except Exception:
            _LOGGER.debug("DHE %s task failed", label, exc_info=True)

    task.add_done_callback(_clear_runtime_task)


def _async_register_reauth_trigger(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: DHEClient,
) -> None:
    """Create at most one active DHE repair issue from runtime diagnostics."""
    active_issue_type: str | None = None
    connected_cleanup_scheduled = False
    reauth_clear_scheduled = False
    entry_name = str(
        merged_entry_data(entry).get(CONF_NAME, entry.title or DEFAULT_NAME)
    ).strip() or DEFAULT_NAME

    @callback
    def _target_placeholders() -> dict[str, str]:
        target = entry_target(entry)
        if target is None:
            return {}
        host, port = target
        return {CONF_HOST: host, CONF_PORT: str(port)}

    @callback
    def _create_issue(issue_type: str) -> None:
        nonlocal active_issue_type
        if active_issue_type == issue_type:
            return
        async_delete_repair_issues(hass, entry.entry_id, keep_types=(issue_type,))
        async_create_repair_issue(
            hass,
            entry.entry_id,
            issue_type,
            entry_name,
            placeholders=_target_placeholders(),
        )
        active_issue_type = issue_type

    @callback
    def _schedule_connected_cleanup_once() -> None:
        nonlocal connected_cleanup_scheduled
        if connected_cleanup_scheduled:
            return
        connected_cleanup_scheduled = True
        _async_schedule_connected_issue_cleanup(hass, entry, client)

    @callback
    def _schedule_reauth_clear_once() -> None:
        nonlocal reauth_clear_scheduled
        if reauth_clear_scheduled:
            return
        reauth_clear_scheduled = True
        _async_schedule_config_entry_reauth_clear(hass, entry)

    @callback
    def _handle_diagnostic_update(state: dict[str, Any]) -> None:
        nonlocal active_issue_type, connected_cleanup_scheduled, reauth_clear_scheduled
        connection_state = state.get("connection_state")
        auth_failure = (
            state.get("auth_failure") is True or connection_state == "auth_failed"
        )
        if connection_state != "connected":
            connected_cleanup_scheduled = False
        if not auth_failure:
            reauth_clear_scheduled = False

        if connection_state == "connected":
            active_issue_type = None
            async_delete_repair_issues(hass, entry.entry_id)
            _async_clear_config_entry_reauth(hass, entry)
            _async_clear_stale_sensor_statistic_issues(hass, entry)
            _schedule_connected_cleanup_once()
            return

        if auth_failure:
            issue_type = _auth_repair_issue_type(state)
            _create_issue(issue_type)
            _async_clear_config_entry_reauth(hass, entry)
            _schedule_reauth_clear_once()
            return

        runtime_issue_type = _runtime_connectivity_issue_type(entry, client, state)
        if runtime_issue_type is not None:
            _create_issue(runtime_issue_type)
            return

        if active_issue_type in {
            DEVICE_UNREACHABLE_ISSUE,
            DISCOVERY_CONFLICT_ISSUE,
            HOST_CHANGED_OR_UNREACHABLE_ISSUE,
        }:
            active_issue_type = None
            async_delete_repair_issues(hass, entry.entry_id)

    entry.async_on_unload(client.add_diagnostic_callback(_handle_diagnostic_update))


def _auth_repair_issue_type(state: dict[str, Any]) -> str:
    """Classify auth failures into pairing-required vs token-invalid."""
    reason = str(state.get("last_reconnect_reason", "")).lower()
    if any(
        marker in reason
        for marker in (
            "auth",
            "token",
            "unauthorized",
            "invalid",
            "forbidden",
        )
    ):
        return TOKEN_INVALID_ISSUE
    return PAIRING_REQUIRED_ISSUE


def _runtime_connectivity_issue_type(
    entry: ConfigEntry,
    client: DHEClient,
    state: dict[str, Any],
) -> str | None:
    """Return connectivity-related repair type or None."""
    connection_state = str(state.get("connection_state", ""))
    if (
        state.get("discovery_conflict") is True
        or connection_state == DISCOVERY_CONFLICT_ISSUE
    ):
        return DISCOVERY_CONFLICT_ISSUE
    if connection_state not in {"reconnecting", "unavailable"}:
        return None
    reconnect_state = getattr(client, "reconnect_supervisor_state", None)
    if callable(reconnect_state):
        reconnect_state = reconnect_state()
    if not isinstance(reconnect_state, dict):
        reconnect_state = {}
    if (
        not reconnect_state
        and state.get("should_mark_unavailable") is True
    ):
        reconnect_state = {"should_mark_unavailable": True}
    if reconnect_state.get("should_mark_unavailable") is not True:
        return None

    merged_target = entry_target(entry)
    data_target = _target_from_entry_data(entry)
    if (
        merged_target is not None
        and data_target is not None
        and merged_target != data_target
    ):
        return HOST_CHANGED_OR_UNREACHABLE_ISSUE

    reason = str(state.get("last_reconnect_reason", "")).lower()
    if _reason_indicates_runtime_auth_issue(reason):
        return TOKEN_INVALID_ISSUE
    if _reason_indicates_host_target_issue(reason):
        return HOST_CHANGED_OR_UNREACHABLE_ISSUE
    return DEVICE_UNREACHABLE_ISSUE


def _reason_indicates_runtime_auth_issue(reason: str) -> bool:
    """Return True when reconnect diagnostics indicate auth/token loss."""
    return any(
        marker in reason
        for marker in (
            "unauthorized",
            "forbidden",
            "auth",
            "token",
            "session id unknown",
            "invalid session",
        )
    )


def _reason_indicates_host_target_issue(reason: str) -> bool:
    """Return True when reconnect diagnostics point to host/target problems."""
    return any(
        marker in reason
        for marker in (
            "name or service not known",
            "temporary failure in name resolution",
            "nxdomain",
            "dns",
            "host lookup",
            "no route to host",
            "network is unreachable",
        )
    )


@callback
def _async_clear_config_entry_reauth(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Abort stale HA reauth flows and delete HA's generic stale reauth issue."""
    for flow in _async_entry_reauth_flows(hass, entry):
        if flow_id := flow.get("flow_id"):
            hass.config_entries.flow.async_abort(flow_id)
    ir.async_delete_issue(
        hass,
        "homeassistant",
        f"config_entry_reauth_{entry.domain}_{entry.entry_id}",
    )


def _async_entry_reauth_flows(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> tuple[ConfigFlowResult, ...]:
    """Return active reauth flows that belong to a config entry."""
    flows: list[ConfigFlowResult] = []
    for flow in hass.config_entries.flow.async_progress_by_handler(entry.domain):
        context = flow.get("context") or {}
        if context.get("source") != SOURCE_REAUTH:
            continue
        if context.get("entry_id") == entry.entry_id:
            flows.append(flow)
            continue
        if entry.unique_id and context.get("unique_id") == entry.unique_id:
            flows.append(flow)
    return tuple(flows)


def _async_schedule_config_entry_reauth_clear(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Schedule a delayed cleanup for generic HA reauth leftovers."""
    runtime = getattr(entry, "runtime_data", None)
    if isinstance(runtime, DHEConnectRuntimeData):
        task = runtime.reauth_clear_task
        if task is not None and not task.done():
            return
    task = create_background_task(
        hass,
        _async_clear_config_entry_reauth_delayed(hass, entry),
        name="stiebel_dhe_connect_clear_stale_reauth",
    )
    if isinstance(runtime, DHEConnectRuntimeData):
        _track_runtime_task(runtime, "reauth_clear_task", task, "stale reauth cleanup")
    else:
        entry.async_on_unload(task_cancel_callback(task))


async def _async_clear_config_entry_reauth_delayed(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Clear generic HA reauth issue after HA has settled issue creation."""
    await asyncio.sleep(0)
    _async_clear_config_entry_reauth(hass, entry)
    await asyncio.sleep(1)
    _async_clear_config_entry_reauth(hass, entry)


def _async_schedule_connected_issue_cleanup(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: DHEClient,
) -> None:
    """Schedule stale Repairs cleanup once the runtime is truly connected."""
    runtime = getattr(entry, "runtime_data", None)
    if isinstance(runtime, DHEConnectRuntimeData):
        task = runtime.connected_cleanup_task
        if task is not None and not task.done():
            return
    task = create_background_task(
        hass,
        _async_clear_issues_when_connected(hass, entry, client),
        name="stiebel_dhe_connect_clear_connected_issues",
    )
    if isinstance(runtime, DHEConnectRuntimeData):
        _track_runtime_task(
            runtime,
            "connected_cleanup_task",
            task,
            "connected issue cleanup",
        )
    else:
        entry.async_on_unload(task_cancel_callback(task))


async def _async_clear_issues_when_connected(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: DHEClient,
) -> None:
    """Clear stale repair issues after connected state reaches HA."""
    for _attempt in range(30):
        if client.diagnostic_state.get("connection_state") == "connected":
            break
        await asyncio.sleep(1)
    else:
        return

    for delay in (0, 1, 5):
        if delay:
            await asyncio.sleep(delay)
        if client.diagnostic_state.get("connection_state") != "connected":
            return
        async_delete_repair_issues(hass, entry.entry_id)
        _async_clear_config_entry_reauth(hass, entry)
        _async_clear_stale_sensor_statistic_issues(hass, entry)


def _resolve_runtime(
    hass: HomeAssistant,
    entry_id: str | None = None,
) -> DHEConnectRuntimeData:
    """Resolve runtime by entry_id or infer it when only one entry exists."""
    runtimes = dict(iter_loaded_runtime_data(hass))
    if not runtimes:
        raise translated_homeassistant_error(
            "DHE Connect is not loaded",
            translation_key="dhe_not_loaded",
        )
    if entry_id:
        runtime = runtimes.get(entry_id)
        if runtime is None:
            raise translated_homeassistant_error(
                f"DHE Connect entry_id not loaded: {entry_id}",
                translation_key="dhe_entry_not_loaded",
                translation_placeholders={"entry_id": str(entry_id)},
            )
        return cast(DHEConnectRuntimeData, runtime)
    if len(runtimes) == 1:
        return cast(DHEConnectRuntimeData, next(iter(runtimes.values())))
    raise translated_homeassistant_error(
        "Multiple DHE Connect devices are configured; set entry_id in the service call.",
        translation_key="dhe_entry_id_required",
    )


def _register_target_confirmation(
    hass: HomeAssistant, entry: ConfigEntry, runtime: DHEConnectRuntimeData, target: tuple[str, int],
) -> None:
    initial_signature = _entry_reload_signature(entry)
    confirmed = False

    @callback
    def _confirm(state: dict[str, Any]) -> None:
        nonlocal confirmed
        if confirmed or state.get("connection_state") != "connected":
            return
        if getattr(entry, "runtime_data", None) is not runtime or _entry_reload_signature(entry) != initial_signature:
            return
        confirmed = True
        data = {**entry.data, CONF_HOST: target[0], CONF_PORT: target[1]}
        options = {k: v for k, v in entry.options.items() if k not in (CONF_HOST, CONF_PORT)}
        # HA may start the update listener before async_update_entry returns.
        runtime.entry_reload_signature = _reload_signature(data, options)
        hass.config_entries.async_update_entry(entry, data=data, options=options)

    entry.async_on_unload(runtime.client.add_diagnostic_callback(_confirm))


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool | None:
    """Promote legacy connection overrides without losing their token sources."""
    if entry.version != 1 or entry.minor_version > 2:
        if HA_2026_11:
            raise ConfigEntryError("Unsupported DHE config entry version")
        return False
    if entry.minor_version < 2:
        # Promote only after authenticated startup delivers real DHE data.
        # Keep both candidates through offline retries and restarts.
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return None if HA_2026_11 else True
