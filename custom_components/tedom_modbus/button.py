from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from .const import DOMAIN
from . import planner_entities
from .plugin_tedom import TedomPlugin
from .dashboard import async_create_dashboard

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback):
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]
    if hasattr(hub.plugin, "BUTTON_TYPES"):
        entities = [TedomButton(hub, desc) for desc in hub.plugin.BUTTON_TYPES]
        async_add_entities(entities)

    # Entity plánovače podle spotových cen
    async_add_entities(planner_entities.buttons(hass.data[DOMAIN][entry.entry_id]["planner"]))

    # Vytvoření předpřipraveného dashboardu (všechny jednotky)
    async_add_entities([TedomDashboardButton(hub)])

class TedomButton(ButtonEntity):
    _attr_has_entity_name = True

    def __init__(self, hub, description):
        self._hub = hub
        self.entity_description = description
        self._attr_unique_id = f"{hub._name}_{description.key}".lower()
        self._attr_name = description.name

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._hub._name)},
            name=self._hub._name,
            manufacturer="Tedom",
            model=TedomPlugin.NAME,
        )

    async def async_press(self) -> None:
        desc = self.entity_description
        if desc.command is not None:
            # ComAp příkaz (Start/Stop) přes příkazové registry 46359-46361
            await self._hub.async_send_command(desc.command, desc.command_return)
        else:
            await self._hub.async_write_register(address=desc.address, value=desc.payload)


class TedomDashboardButton(ButtonEntity):
    """Vytvoří / přepíše dashboard "Kogenerace" se záložkou pro každou jednotku."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:view-dashboard-edit"

    def __init__(self, hub):
        self._hub = hub
        self._attr_unique_id = f"{hub._name}_create_dashboard".lower()
        self._attr_name = "Vytvořit dashboard Kogenerace"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self._hub._name)}, name=self._hub._name,
                          manufacturer="Tedom", model=TedomPlugin.NAME)

    async def async_press(self) -> None:
        await async_create_dashboard(self.hass)
