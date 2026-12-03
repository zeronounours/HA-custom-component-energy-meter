"""Helper sensor for calculating utility costs."""
from __future__ import annotations

# Standard libraries
import logging

# Third party libraries
from homeassistant.components.energy.sensor import (
    EnergyCostSensor as BaseEnergyCostSensor,
    SourceAdapter,
)
from homeassistant.components.utility_meter import (
    CONF_METER,
    CONF_SOURCE_SENSOR,
)
from homeassistant.core import HomeAssistant, split_entity_id
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import (
    CONF_ADAPTER,
    CONF_CONF,
    CONF_PRICE,
    CONF_PRICE_ENTITY,
    DOMAIN,
)
from .utils import adapter_name_suffix, conf_to_cost_sensor_id

_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the cost sensor."""
    if discovery_info is None:
        _LOGGER.error(
            "Setup %s: This platform is not available to configure "
            "from 'sensor:' in configuration.yaml",
            DOMAIN,
        )
        return

    conf = discovery_info[CONF_CONF]
    meter = discovery_info[CONF_METER]
    adapter = discovery_info[CONF_ADAPTER]
    source = conf[CONF_SOURCE_SENSOR]
    price = conf.get(CONF_PRICE)
    price_entity = conf.get(CONF_PRICE_ENTITY)

    config = {
        adapter.stat_energy_key: source,
        adapter.total_money_key: None,
        "entity_energy_price": price_entity,
        "number_energy_price": price,
    }

    async_add_entities(
        [
            EnergyCostSensor(adapter, config, conf_to_cost_sensor_id(meter, conf)),
        ],
    )


class EnergyCostSensor(BaseEnergyCostSensor):
    """Calculate costs incurred by consuming energy.

    This is intended as a fallback for when no specific cost sensor is
    available for the utility.
    """

    _attr_entity_registry_visible_default = True
    # The base class takes its name from the energy integration's
    # translations, which are not loaded for this platform.
    _attr_has_entity_name = False

    def __init__(
        self,
        adapter: SourceAdapter,
        config: dict,
        sensor_id: tuple[str],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(adapter, config)
        # override the entity_id
        self._sensor_id = sensor_id
        suggested_entity_id = (
            f"sensor.{'_'.join(sensor_id)}_{self._adapter.entity_id_suffix}"
        )
        self.entity_id = suggested_entity_id

    def _update_cost(self) -> None:
        """Update the cost and the name from the energy sensor."""
        energy_entity_id = self._config[self._adapter.stat_energy_key]
        if energy_state := self.hass.states.get(energy_entity_id):
            name = energy_state.name
        else:
            name = split_entity_id(energy_entity_id)[1].replace("_", " ")
        self._attr_name = f"{name} {adapter_name_suffix(self._adapter)}"
        super()._update_cost()

    # override the unique_id to be truely uniq
    @property
    def unique_id(self) -> str | None:
        """Return the unique ID of the sensor."""
        entity_registry = er.async_get(self.hass)

        # determine the prefix from the source entity id
        if registry_entry := entity_registry.async_get(
            self._config[self._adapter.stat_energy_key],
        ):
            source_prefix = registry_entry.id
        else:
            source_prefix = self._config[self._adapter.stat_energy_key]

        # determine the prefix from the price entity id
        if entity_id := self._config["entity_energy_price"]:
            if registry_entry := entity_registry.async_get(entity_id):
                price_prefix = registry_entry.id
            else:
                price_prefix = entity_id
        else:
            price_prefix = self._sensor_id[1]

        return f"{source_prefix}_{price_prefix}_{self._adapter.source_type}_{self._adapter.entity_id_suffix}"
