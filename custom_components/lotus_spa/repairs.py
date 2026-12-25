from __future__ import annotations

import voluptuous as vol
from homeassistant import data_entry_flow
from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .aufraeumen import entfernen, reife

MEHR = 20


class AufraeumenFlow(RepairsFlow):

    async def async_step_init(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, str] | None = None) -> data_entry_flow.FlowResult:
        eintrag = self.hass.config_entries.async_get_entry(str((self.data or {}).get("entry_id") or ""))
        if eintrag is None or eintrag.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="nicht_geladen")
        koordinator = eintrag.runtime_data
        if user_input is not None:
            entfernen(self.hass, eintrag, koordinator)
            return self.async_create_entry(data={})
        tot, verwaist = reife(self.hass, eintrag, koordinator)
        if not tot and not verwaist:
            return self.async_abort(reason="nichts_zu_tun")
        namen = [e_.entity_id for e_ in tot][:MEHR] + [str(g_.name or g_.id) for g_ in verwaist]
        return self.async_show_form(step_id="confirm", data_schema=vol.Schema({}),
                                    description_placeholders={"anzahl": str(len(tot)), "geraete": str(len(verwaist)), "liste": ", ".join(namen) or "-"})


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, str | int | float | None] | None) -> RepairsFlow:
    return AufraeumenFlow()
