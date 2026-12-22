from dataclasses import dataclass

from motion_server.app.runtime_parameters import (
    RuntimeParameterAddress,
    RuntimeParameterCache,
    RuntimeParameterDefinition,
    runtime_parameter_definition,
)


SOFTWARE_LIMIT_INDEX = 0x607D
SOFTWARE_LIMIT_SUBINDICES = (1, 2)
STARTUP_SOFTWARE_LIMITS = (-1_000_000, 1_000_000)
# Preserve the public profile_settings order while tracking readback per OD.
PROFILE_SUBINDICES = {0x6081: 0, 0x6083: 0, 0x6084: 0, 0x60A4: 1}
PROFILE_RAMPS = (0x6083, 0x6084)


def is_profile_parameter(index, subindex):
    return index in PROFILE_SUBINDICES and subindex == PROFILE_SUBINDICES[index]


def profile_job_key(axis):
    return ("profile_settings", int(axis))


def is_software_limit(index, subindex):
    return index == SOFTWARE_LIMIT_INDEX and subindex in SOFTWARE_LIMIT_SUBINDICES


def software_limit_address(axis, subindex):
    return RuntimeParameterAddress(
        "axis", int(axis), "ethercat_od", index=SOFTWARE_LIMIT_INDEX, subindex=subindex,
    )


def software_limit_job_key(axis):
    return ("software_position_limits", int(axis))


@dataclass
class AxisParameterValues:
    user_position_unit: int | None
    converting_unit_exponents: list | None
    motion_limits: list
    axis_metadata: dict


class AxisParameterRuntimeCache:
    """Single server-side cache of axis parameters read from device OD."""

    def __init__(self, axis_count, *, parameter_cache=None):
        self.parameter_cache = parameter_cache or RuntimeParameterCache()
        self.axes = [
            AxisParameterValues(
                None, None, [0.0] * 4, {}
            )
            for _ in range(int(axis_count))
        ]
        self._limit_keys = {}
        self._profile_keys = {}
        for axis_index in range(int(axis_count)):
            for definition in axis_parameter_definitions(axis_index):
                self.parameter_cache.register(definition)
                address = definition.address
                if is_software_limit(address.index, address.subindex):
                    self._limit_keys[axis_index, address.subindex] = definition.key
                elif is_profile_parameter(address.index, address.subindex):
                    self._profile_keys[axis_index, address.index] = definition.key

    def update_axis(
        self,
        axis_index,
        *,
        user_position_unit=None,
        converting_unit_exponents=None,
        software_position_limits=None,
        profile_settings=None,
        motion_limits=None,
        axis_metadata=None,
    ):
        values = self.axes[int(axis_index)]
        if user_position_unit is not None:
            values.user_position_unit = int(user_position_unit)
            self.parameter_cache.update(
                axis_parameter_key(axis_index, "user_position_unit"),
                values.user_position_unit,
            )
        if converting_unit_exponents is not None:
            values.converting_unit_exponents = list(converting_unit_exponents)
            self.parameter_cache.update(
                axis_parameter_key(axis_index, "converting_unit_exponents"),
                list(values.converting_unit_exponents),
            )
        if software_position_limits is not None:
            self.update_software_limits(axis_index, software_position_limits)
        if profile_settings is not None:
            for index, value in zip(PROFILE_SUBINDICES, profile_settings, strict=True):
                self.update_profile_value(axis_index, index, value)
        if motion_limits is not None:
            values.motion_limits = list(motion_limits)
            self.parameter_cache.update(
                axis_parameter_key(axis_index, "motion_limits"),
                list(values.motion_limits),
            )
        if axis_metadata is not None:
            values.axis_metadata = dict(axis_metadata)
            self.parameter_cache.update(
                axis_parameter_key(axis_index, "axis_metadata"),
                dict(values.axis_metadata),
                source="runtime_projection",
            )

    def update_profile_value(self, axis, index, value, *, source="device_readback"):
        self.parameter_cache.update(self._profile_keys[axis, index], value, source=source)

    def invalidate_profile_value(self, axis, index):
        self.parameter_cache.invalidate(
            self._profile_keys[axis, index], "Profile write awaiting readback",
        )

    def profile_value(self, axis, index, *, require_valid=True):
        entry = self.parameter_cache.get(self._profile_keys[axis, index])
        if entry is None or (require_valid and not entry.valid):
            return None
        return entry.value

    def update_software_limit(self, axis, subindex, value, *, source="device_readback"):
        self.parameter_cache.update(self._limit_keys[axis, subindex], value, source=source)

    def invalidate_software_limit(self, axis, subindex):
        self.parameter_cache.invalidate(
            self._limit_keys[axis, subindex], "Software limit write awaiting readback",
        )

    def update_software_limits(self, axis, limits, *, source="device_readback"):
        lower, upper = limits
        self.update_software_limit(axis, 1, lower, source=source)
        self.update_software_limit(axis, 2, upper, source=source)

    def software_limits_for_axis(self, axis, *, require_valid=True):
        entries = [self.parameter_cache.get(self._limit_keys[axis, sub]) for sub in SOFTWARE_LIMIT_SUBINDICES]
        if require_valid and any(item is None or not item.valid or item.value is None for item in entries):
            return None
        # Status keeps the last known numeric pair while a write awaits confirmation.
        return [item.value if item and item.value is not None else 0 for item in entries]

    def invalidate_axis(self, axis_index, error, *, fields=None):
        selected_fields = tuple(fields or AXIS_PARAMETER_FIELDS)
        keys = []
        for field in selected_fields:
            if field == "software_position_limits":
                keys.extend(self._limit_keys[axis_index, sub] for sub in SOFTWARE_LIMIT_SUBINDICES)
            elif field == "profile_settings":
                keys.extend(self._profile_keys[axis_index, index] for index in PROFILE_SUBINDICES)
            else:
                keys.append(axis_parameter_key(axis_index, field))
        return tuple(self.parameter_cache.invalidate(key, error) for key in keys)

    def parameter_values(self, axis_index=None, *, valid=None):
        if axis_index is None:
            return self.parameter_cache.values(source_type="axis", valid=valid)
        return self.parameter_cache.values(
            source_type="axis",
            source_index=int(axis_index),
            valid=valid,
        )

    def snapshot(self, axis_index=None, *, valid=None):
        if axis_index is None:
            return self.parameter_cache.snapshot(source_type="axis", valid=valid)
        return self.parameter_cache.snapshot(
            source_type="axis",
            source_index=int(axis_index),
            valid=valid,
        )

    @property
    def user_position_units(self):
        return [axis.user_position_unit for axis in self.axes]

    @property
    def converting_unit_exponents(self):
        return [axis.converting_unit_exponents for axis in self.axes]

    @property
    def software_position_limits(self):
        return [self.software_limits_for_axis(i, require_valid=False) for i in range(len(self.axes))]

    @property
    def profile_settings(self):
        return [
            [self.profile_value(axis, index, require_valid=False) or 0.0 for index in PROFILE_SUBINDICES]
            for axis in range(len(self.axes))
        ]

    @property
    def motion_limits(self):
        return [axis.motion_limits for axis in self.axes]

    @property
    def axis_metadata(self):
        return [axis.axis_metadata for axis in self.axes]


AXIS_PARAMETER_FIELDS = (
    "user_position_unit",
    "converting_unit_exponents",
    "software_position_limits",
    "profile_settings",
    "motion_limits",
    "axis_metadata",
)


def axis_parameter_key(axis_index, field):
    return f"axis.{int(axis_index)}.{field}"


def axis_parameter_definitions(axis_index):
    axis_index = int(axis_index)
    return (
        RuntimeParameterDefinition(
            key=axis_parameter_key(axis_index, "user_position_unit"),
            address=RuntimeParameterAddress(
                "axis",
                axis_index,
                "ethercat_od",
                index=0x216E,
                subindex=1,
                role="user_position_unit",
            ),
            name="User position unit",
            data_type="uint16",
            required=True,
            refresh_on_startup=True,
            refresh_on_recovery=True,
            used_by=("unit_conversion", "status"),
        ),
        RuntimeParameterDefinition(
            key=axis_parameter_key(axis_index, "converting_unit_exponents"),
            address=RuntimeParameterAddress(
                "axis",
                axis_index,
                "ethercat_od_group",
                index=0x2194,
                role="converting_unit_exponents",
            ),
            name="Converting unit exponents",
            data_type="int8[]",
            required=True,
            refresh_on_startup=True,
            refresh_on_recovery=True,
            used_by=("unit_conversion", "status"),
        ),
        *(runtime_parameter_definition(
            software_limit_address(axis_index, subindex),
            data_type="int32",
            refresh_on_startup=True,
            refresh_on_recovery=True,
            used_by=("software_limit", "status"),
        ) for subindex in SOFTWARE_LIMIT_SUBINDICES),
        *(runtime_parameter_definition(
            RuntimeParameterAddress(
                "axis", axis_index, "ethercat_od", index=index, subindex=subindex,
            ),
            data_type="uint32",
            refresh_on_startup=True,
            refresh_on_recovery=True,
            used_by=("command_default", "status", "rxpdo_projection"),
        ) for index, subindex in PROFILE_SUBINDICES.items()),
        RuntimeParameterDefinition(
            key=axis_parameter_key(axis_index, "motion_limits"),
            address=RuntimeParameterAddress(
                "axis",
                axis_index,
                "ethercat_od_group",
                role="motion_limits",
            ),
            name="Motion limits",
            data_type="float[]",
            refresh_on_startup=True,
            refresh_on_recovery=True,
            used_by=("motion_controller", "status"),
        ),
        RuntimeParameterDefinition(
            key=axis_parameter_key(axis_index, "axis_metadata"),
            address=RuntimeParameterAddress(
                "axis",
                axis_index,
                "axis_projection",
                role="axis_metadata",
            ),
            name="Axis unit metadata",
            data_type="object",
            refresh_on_startup=True,
            refresh_on_recovery=True,
            used_by=("unit_conversion", "status"),
        ),
    )
