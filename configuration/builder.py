from dataclasses import dataclass
import math
from pathlib import Path
import re

from configuration.file_parser import split_config_list, split_indexed_config_list
from configuration.loader import ConfigurationModel
from configuration.bus import parse_bus_config
from configuration.models import (
    BackendType,
    VirtualParameterStoreConfig,
    BootstrapServerConfig,
    BusDeviceConfig,
    CmmtDeviceConfig,
    CommandLogConfig,
    CpxApIEcDeviceConfig,
    CspCommandStepLogConfig,
    CspInterpolationMode,
    CspProfile,
    CycleConfig,
    CycleStatsLogConfig,
    DistributedClockConfig,
    EtherCATConfig,
    IoLinkPortConfig,
    IoModuleConfig,
    LoggingConfig,
    FileLogConfig,
    MotionConfig,
    MotionServerConfig,
    PositionFeedbackLagLogConfig,
    PreLoggingConfig,
    ServerConfig,
    ServerMode,
    StandstillConfig,
    StatusLogConfig,
    TrajectoryLogConfig,
    VelocityAnomalyLogConfig,
)
from device.cmmt.pdo_configuration import get_pdo_configuration
from device.cmmt.non_pdo_configuration import get_non_pdo_configuration


@dataclass(frozen=True)
class CliOverrides:
    port: int | None = None
    backend: BackendType | None = None
    interface: str | None = None
    bus: str | None = None
    server_mode: ServerMode | None = None
    cycle_time: float | None = None
    spin_wait_time: float | None = None
    sync_mode: int | None = None
    dc_enabled: bool | None = None
    dc_sync0_shift_time_ns: int | None = None
    dc_phase_lock: bool | None = None
    dc_absolute_shift: bool | None = None
    dc_phase_offset_ns: int | None = None
    dc_phase_kp: float | None = None
    dc_phase_ki: float | None = None
    dc_phase_max_correction: float | None = None
    csp_jerk: float | None = None
    motion_mode: str | None = None
    csp_profile: CspProfile | None = None
    csp_interpolation_mode: CspInterpolationMode | None = None
    csp_velocity_offset: bool | None = None
    csp_command_step_threshold: float | None = None
    csp_command_step_error_threshold: float | None = None

def build_bootstrap_server_config(source, cli=None):
    values = source.values
    cli = cli or CliOverrides()
    config = BootstrapServerConfig(
        port=(
            cli.port
            if cli.port is not None
            else integer(values, "MOTION_SERVER_PORT", 15000)
        ),
    )
    if not 1 <= config.port <= 65535:
        raise ValueError("Motion Server port must be in range 1..65535")
    return config


def build_motion_server_config(
    source: ConfigurationModel,
    cli: CliOverrides | None = None,
    bootstrap: BootstrapServerConfig | None = None,
    file_logging: FileLogConfig | None = None,
):
    values = source.values
    cli = cli or CliOverrides()
    bootstrap = bootstrap or build_bootstrap_server_config(source, cli)
    server = ServerConfig(
        port=bootstrap.port,
        mode=cli.server_mode or enum_value(ServerMode, value(values, "MOTION_SERVER_MODE", "basic")),
        feedback_period=number(values, "MOTION_SERVER_FEEDBACK_PERIOD", 0.05),
        heartbeat_period=number(values, "MOTION_SERVER_HEARTBEAT_PERIOD", 0.05),
        heartbeat_timeout=number(values, "MOTION_SERVER_HEARTBEAT_TIMEOUT", 0.2),
        bus_reconnect_timeout=number(
            values,
            "MOTION_SERVER_BUS_RECONNECT_TIMEOUT",
            10.0,
        ),
        axis_restart_timeout=number(
            values,
            "MOTION_SERVER_AXIS_RESTART_TIMEOUT",
            30.0,
        ),
        expert_mode=boolean(
            values,
            "MOTION_SERVER_EXPERT_MODE",
            False,
        ),
    )
    cycle = CycleConfig(
        period=choose(cli.cycle_time, number(values, "PYSOEM_CYCLE_TIME", 0.01)),
        spin_wait_time=choose(cli.spin_wait_time, number(values, "PYSOEM_SPIN_WAIT_TIME", 0.00015)),
    )
    dc = DistributedClockConfig(
        enabled=choose(cli.dc_enabled, boolean(values, "PYSOEM_DC_ENABLED", False)),
        sync0_shift_time_ns=choose(cli.dc_sync0_shift_time_ns, integer(values, "PYSOEM_DC_SYNC0_SHIFT_TIME_NS", 0)),
        phase_lock=choose(cli.dc_phase_lock, boolean(values, "PYSOEM_DC_PHASE_LOCK", False)),
        absolute_shift=choose(cli.dc_absolute_shift, boolean(values, "PYSOEM_DC_ABSOLUTE_SHIFT", False)),
        phase_offset_ns=choose(cli.dc_phase_offset_ns, integer(values, "PYSOEM_DC_PHASE_OFFSET_NS", 800000)),
        phase_kp=choose(cli.dc_phase_kp, number(values, "PYSOEM_DC_PHASE_KP", 0.05)),
        phase_ki=choose(cli.dc_phase_ki, number(values, "PYSOEM_DC_PHASE_KI", 0.0005)),
        phase_max_correction=choose(cli.dc_phase_max_correction, number(
            values,
            "PYSOEM_DC_PHASE_MAX_CORRECTION",
            0.001,
        )),
    )
    backend = cli.backend or enum_value(
        BackendType,
        value(values, "MOTION_SERVER_BACKEND", "pysoem"),
    )
    ethercat = EtherCATConfig(
        backend=backend,
        interface=cli.interface if cli.interface is not None else value(values, "PYSOEM_INTERFACE", ""),
        sync_mode=choose(cli.sync_mode, optional_integer(values, "PYSOEM_SYNC_MODE")),
        cycle=cycle,
        dc=dc,
    )
    motion = MotionConfig(
        initial_motion_mode=choose(cli.motion_mode, value(values, "MOTION_SERVER_MOTION_MODE", "pp")).lower(),
        standstill=build_standstill_config(values),
        csp_profile=cli.csp_profile or enum_value(
            CspProfile,
            value(values, "MOTION_SERVER_CSP_PROFILE", "quintic"),
        ),
        csp_jerk=choose(cli.csp_jerk, number(values, "MOTION_SERVER_CSP_JERK", 100000.0)),
        csp_interpolation_mode=cli.csp_interpolation_mode or enum_value(
            CspInterpolationMode,
            integer(values, "MOTION_SERVER_CSP_INTERPOLATION_MODE", 1),
        ),
        csp_velocity_offset=choose(cli.csp_velocity_offset, boolean(
            values,
            "MOTION_SERVER_CSP_VELOCITY_OFFSET",
            False,
        )),
    )
    logging = build_logging_config(
        values, cli,
        file_logging=file_logging or build_file_log_config(
            values, source.main_config_directory or source.project_root),
    )
    bus = source.bus if cli.bus is None else parse_bus_config(cli.bus)
    devices = build_device_configs(source, bus=bus, cli=cli)
    config = MotionServerConfig(
        project_root=source.project_root,
        server=server,
        ethercat=ethercat,
        motion=motion,
        logging=logging,
        devices=devices,
        virtual_parameter_store=build_virtual_parameter_store(source, devices, backend),
    )
    validate_motion_server_config(config)
    return config


def build_standstill_config(values):
    window_key = "MOTION_SERVER_STANDSTILL_WINDOW"
    try:
        window = number(values, window_key, StandstillConfig.window)
    except ValueError as exc:
        raise ValueError(f"{window_key} must be a number in seconds") from exc
    if not math.isfinite(window * 1e9) or window < 1e-9:
        raise ValueError(f"{window_key} must be finite and at least 1 ns")

    def counts(key, default):
        try:
            result = integer(values, key, default)
        except ValueError as exc:
            raise ValueError(f"{key} must be an integer in PDO counts") from exc
        if result < 0:
            raise ValueError(f"{key} must be >= 0")
        return result

    return StandstillConfig(
        window=window,
        position_tolerance=counts(
            "MOTION_SERVER_STANDSTILL_POSITION_TOLERANCE", StandstillConfig.position_tolerance,
        ),
        velocity_tolerance=counts(
            "MOTION_SERVER_STANDSTILL_VELOCITY_TOLERANCE", StandstillConfig.velocity_tolerance,
        ),
    )


def build_file_log_config(values, directory):
    enabled = boolean(values, "MOTION_SERVER_LOG_FILE_ENABLED", False)
    raw_path = value(values, "MOTION_SERVER_LOG_FILE_PATH", "").strip()
    max_bytes = integer(values, "MOTION_SERVER_LOG_FILE_MAX_BYTES", 10485760)
    backups = integer(values, "MOTION_SERVER_LOG_FILE_BACKUP_COUNT", 10)
    if enabled and not raw_path:
        raise ValueError("MOTION_SERVER_LOG_FILE_PATH is required when file logging is enabled")
    if max_bytes <= 0 or backups < 1:
        raise ValueError("File log max bytes and backup count must be positive")
    path = Path(raw_path) if raw_path else None
    if path is not None and not path.is_absolute():
        path = Path(directory) / path
    return FileLogConfig(enabled, path, max_bytes, backups)


def build_logging_config(values, cli=None, *, file_logging=None):
    cli = cli or CliOverrides()
    return LoggingConfig(
        file=file_logging if file_logging is not None else build_file_log_config(values, Path.cwd()),
        command=CommandLogConfig(boolean(values, "MOTION_SERVER_COMMAND_LOGS", False)),
        status=StatusLogConfig(
            boolean(values, "MOTION_SERVER_STATUS_LOGS", False),
            number(values, "MOTION_SERVER_AXIS_STATUS_LOG_PERIOD", 1.0),
            axis_enabled=boolean(values, "MOTION_SERVER_AXIS_STATUS_LOGS", False),
        ),
        cycle_stats=CycleStatsLogConfig(
            boolean(values, "MOTION_SERVER_CYCLE_STATS_LOGS", True),
            number(values, "MOTION_SERVER_CYCLE_STATS_PERIOD", 1.0),
        ),
        trajectory=TrajectoryLogConfig(
            boolean(values, "MOTION_SERVER_TRAJECTORY_DEBUG_LOGS", False),
            boolean(values, "MOTION_SERVER_TRAJECTORY_SNAPSHOT_LOGS", False),
        ),
        velocity_anomaly=VelocityAnomalyLogConfig(
            boolean(values, "MOTION_SERVER_VELOCITY_ANOMALY_LOGS", False),
            number(values, "MOTION_SERVER_VELOCITY_ANOMALY_THRESHOLD", 15.0),
            number(values, "MOTION_SERVER_VELOCITY_JUMP_THRESHOLD", 15.0),
            number(values, "MOTION_SERVER_VELOCITY_ANOMALY_LOG_PERIOD", 0.05),
        ),
        position_feedback_lag=PositionFeedbackLagLogConfig(
            boolean(values, "MOTION_SERVER_POSITION_FEEDBACK_LAG_LOGS", False),
            number(values, "MOTION_SERVER_POSITION_FEEDBACK_LAG_LOG_PERIOD", 0.2),
        ),
        csp_command_step=CspCommandStepLogConfig(
            boolean(values, "MOTION_SERVER_CSP_COMMAND_STEP_LOGS", False),
            choose(cli.csp_command_step_threshold, number(values, "MOTION_SERVER_CSP_COMMAND_STEP_THRESHOLD", 250.0)),
            choose(cli.csp_command_step_error_threshold, number(values, "MOTION_SERVER_CSP_COMMAND_STEP_ERROR_THRESHOLD", 75.0)),
        ),
        pre_logging=PreLoggingConfig(
            boolean(values, "MOTION_SERVER_PRE_LOGGING_ENABLED", False),
            integer(values, "MOTION_SERVER_PRE_LOGGING_LENGTH", 16),
        ),
    )


def build_device_configs(source, bus=None, cli=None):
    values = source.values
    bus = bus or source.bus
    cli = cli or CliOverrides()
    slave_non_pdo_selections = parse_unique_indexed_values(
        value(values, "MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS", ""),
        "MOTION_SERVER_CMMT_SLAVE_NON_PDO_CONFIGURATIONS",
    )
    devices = []
    axis_index = 0
    for bus_device in bus.devices:
        if bus_device.profile in {"cmmt_as", "cmmt_st"}:
            device_config = build_cmmt_config(
                values,
                bus_device,
                axis_index,
                cli,
                slave_non_pdo_selections,
            )
            axis_index += 1
        elif bus_device.profile == "cpx_ap_i_ec":
            device_config = build_cpx_config(values, bus_device)
        else:
            raise ValueError(f"No typed device config for {bus_device.profile!r}")
        devices.append(
            BusDeviceConfig(
                slave_index=bus_device.slave_index,
                role=bus_device.role,
                profile_name=bus_device.profile,
                logical_id=bus_device.logical_id,
                device=device_config,
            )
        )
    return tuple(devices)


def build_cmmt_config(
    values,
    bus_device,
    axis_index,
    cli=None,
    slave_non_pdo_selections=None,
):
    cli = cli or CliOverrides()
    pdo_name = value(
        values,
        f"MOTION_SERVER_CMMT_AXIS_{axis_index}_PDO_CONFIGURATION",
        "",
    )
    if not pdo_name:
        indexed = dict(split_indexed_config_list(
            value(values, "MOTION_SERVER_CMMT_AXIS_PDO_CONFIGURATIONS", ""),
            default_start=0,
        ))
        pdo_name = indexed.get(axis_index, "")
    if not pdo_name:
        pdo_name = value(
            values,
            f"MOTION_SERVER_CMMT_SLAVE_{bus_device.slave_index}_PDO_CONFIGURATION",
            "",
        )
    if not pdo_name:
        pdo_name = value(
            values,
            "MOTION_SERVER_CMMT_PDO_CONFIGURATION",
            "motion_server_default",
        )
    configuration = get_pdo_configuration(pdo_name)
    slave_non_pdo_selections = slave_non_pdo_selections or {}
    selection_key = (
        f"MOTION_SERVER_CMMT_SLAVE_{bus_device.slave_index}_"
        "NON_PDO_CONFIGURATION"
    )
    selected_name = value(values, selection_key, "").lower()
    if not selected_name:
        selected_name = str(
            slave_non_pdo_selections.get(bus_device.slave_index, "")
        ).strip().lower()
    selected = None
    if selected_name:
        selected = get_non_pdo_configuration(selected_name)

    return CmmtDeviceConfig(
        profile_name=bus_device.profile,
        axis_index=axis_index,
        pdo_configuration=configuration.name,
        non_pdo_configuration=selected,
    )


def parse_unique_indexed_values(raw_value, setting_name):
    result = {}
    for index, item_value in split_indexed_config_list(raw_value, default_start=0):
        if index in result:
            raise ValueError(f"Duplicate slave {index} in {setting_name}")
        result[index] = item_value
    return result


def build_cpx_config(values, bus_device):
    logical_id = bus_device.logical_id
    modules_key = f"MOTION_SERVER_IO_{logical_id}_MODULES"
    raw_modules = value(values, modules_key, "")
    if not raw_modules:
        raise ValueError(f"Missing {modules_key}")
    modules = tuple(
        IoModuleConfig(slot, module_type)
        for slot, module_type in split_indexed_config_list(raw_modules, default_start=1)
    )
    raw_ports = value(values, f"MOTION_SERVER_IO_{logical_id}_IOL_PORTS", "")
    ports = []
    for declaration in split_config_list(raw_ports):
        ports.append(IoLinkPortConfig.from_declaration(declaration))
    module_pdo_index_stride = integer(
        values,
        f"MOTION_SERVER_IO_{logical_id}_MODULE_PDO_INDEX_STRIDE",
        1,
    )
    if module_pdo_index_stride < 1:
        raise ValueError(
            f"MOTION_SERVER_IO_{logical_id}_MODULE_PDO_INDEX_STRIDE must be >= 1"
        )
    return CpxApIEcDeviceConfig(
        profile_name=bus_device.profile,
        logical_id=logical_id,
        modules=modules,
        io_link_ports=tuple(ports),
        module_pdo_index_stride=module_pdo_index_stride,
    )


def validate_motion_server_config(config):
    if config.server.feedback_period <= 0.0:
        raise ValueError("Motion Server feedback period must be > 0")
    if config.server.heartbeat_period <= 0.0:
        raise ValueError("Motion Server Heartbeat period must be > 0")
    if config.server.heartbeat_timeout <= config.server.heartbeat_period:
        raise ValueError("Motion Server Heartbeat timeout must be greater than period")
    if config.server.bus_reconnect_timeout <= 0.0:
        raise ValueError("Bus reconnect timeout must be > 0")
    if config.server.axis_restart_timeout <= 0.0:
        raise ValueError("Axis restart timeout must be > 0")
    if config.ethercat.cycle.period <= 0.0:
        raise ValueError("EtherCAT cycle period must be > 0")
    if not 0.0 <= config.ethercat.cycle.spin_wait_time < config.ethercat.cycle.period:
        raise ValueError("EtherCAT spin wait time must satisfy 0 <= value < period")
    if config.ethercat.sync_mode not in {None, 0, 1, 2}:
        raise ValueError("EtherCAT sync mode must be 0, 1, 2, or empty")
    if config.ethercat.backend is BackendType.PYSOEM and not config.ethercat.interface:
        raise ValueError("PySOEM backend requires an interface")
    if (
        config.ethercat.dc.enabled
        and config.ethercat.dc.absolute_shift
        and not config.ethercat.dc.phase_lock
    ):
        raise ValueError("DC absolute shift requires DC phase lock")
    if config.motion.initial_motion_mode not in {"pp", "pv", "jog", "csp"}:
        raise ValueError(
            "Initial motion mode must be one of: pp, pv, jog, csp"
        )
    if config.motion.csp_jerk <= 0:
        raise ValueError("CSP jerk must be > 0")
    if config.logging.status.axis_enabled and config.logging.status.period <= 0.0:
        raise ValueError("Enabled axis status log requires period > 0")
    for log_config in (
        config.logging.cycle_stats,
        config.logging.position_feedback_lag,
    ):
        if log_config.enabled and log_config.period <= 0.0:
            raise ValueError("Enabled periodic log requires period > 0")
    if config.logging.pre_logging.enabled and config.logging.pre_logging.length < 1:
        raise ValueError("Enabled pre-logging requires length >= 1")
    if config.axis_count < 1:
        raise ValueError("Motion Server requires at least one axis")
    if config.ethercat.backend is BackendType.MOCK:
        missing = [
            device.slave_index
            for device in config.devices
            if isinstance(device.device, CmmtDeviceConfig)
            and device.device.non_pdo_configuration is None
        ]
        if missing:
            raise ValueError(
                "Mock CMMT slaves require a Non-PDO configuration: "
                + ", ".join(str(index) for index in missing)
            )


def value(values, name, default=""):
    return str(values.get(name, default)).strip()


def boolean(values, name, default=False):
    raw = value(values, name, "1" if default else "0").lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean")


def integer(values, name, default):
    return int(value(values, name, default), 0)


def optional_integer(values, name):
    raw = value(values, name, "")
    return None if raw == "" else int(raw, 0)


def number(values, name, default):
    return float(value(values, name, default))


def enum_value(enum_type, raw):
    try:
        return enum_type(raw)
    except ValueError as exc:
        supported = ", ".join(str(item.value) for item in enum_type)
        raise ValueError(
            f"Unsupported {enum_type.__name__} {raw!r}; supported: {supported}"
        ) from exc


def choose(override, default):
    return default if override is None else override


def build_virtual_parameter_store(source, devices, backend):
    prefix = "MOTION_SERVER_VIRTUAL_DEVICE_"
    enabled = boolean(source.values, prefix + "PARAMETER_STORE_ENABLED", False)
    path_text = value(source.values, prefix + "PARAMETER_STORE_PATH", "").strip()
    path = Path(path_text).expanduser() if path_text else None
    if path is not None and not path.is_absolute():
        path = (source.main_config_directory or source.project_root) / path
    ids = []
    for item in split_config_list(value(source.values, prefix + "STORAGE_IDS", "")):
        parts = item.split(":")
        if len(parts) != 2 or not parts[0].strip().isdigit() or not re.fullmatch(r"[a-z0-9_-]+", parts[1].strip()):
            raise ValueError("Invalid virtual device storage_id mapping")
        ids.append((int(parts[0]), parts[1].strip()))
    if len(set(i for i, _ in ids)) != len(ids) or len(set(v for _, v in ids)) != len(ids):
        raise ValueError("Duplicate virtual device storage_id or slave index")
    if set(i for i, _ in ids) - set(d.slave_index for d in devices):
        raise ValueError("Virtual storage_id references nonexistent slave")
    if enabled and backend is BackendType.MOCK:
        if path is None:
            raise ValueError("Virtual parameter store path is required")
        required = {d.slave_index for d in devices if isinstance(d.device, CmmtDeviceConfig)}
        if required - {i for i, _ in ids}:
            raise ValueError("Every persistent virtual CMMT requires storage_id")
    return VirtualParameterStoreConfig(enabled, path.resolve() if path else None, tuple(ids))
