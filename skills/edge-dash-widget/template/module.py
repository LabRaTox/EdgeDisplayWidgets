"""A tally counter: a number on the display that a tap raises.

Template for an Edge Dash store widget. Replace `my-widget` everywhere
before building on it (see SKILL.md, "Start from the template").

The count lives in memory. Saving the settings re-creates the module, so it
starts at zero again then; a widget that has to keep state writes it to a
file under the user's data directory.
"""

from __future__ import annotations

from typing import Any, ClassVar

from backend.modules.base import Module, SettingField, register_module

NAME = "my-widget"


def _key(field: str) -> str:
    return f"settings.mod.{NAME}.{field}"


@register_module
class MyWidgetModule(Module):
    name = NAME
    # Nothing changes on its own: taps are pushed at once with emit(), the
    # clock only refreshes a freshly connected display.
    default_interval = 60.0
    settings_schema: ClassVar[list[SettingField]] = [
        SettingField(key="step", type="int", label_key=_key("step"),
                     help_key=_key("step_help"), default=1, min=1, max=100),
    ]

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        # Same default as in settings_schema. A hand-edited config can hold
        # anything, so check it rather than trust it.
        try:
            self.step = max(1, min(100, int(config.get("step", 1))))
        except (TypeError, ValueError):
            self.step = 1
        self.count = 0

    async def poll(self) -> dict[str, Any]:
        return {"available": True, "count": self.count, "step": self.step}

    async def command(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        if action == "add":
            self.count += self.step
        elif action == "reset":
            self.count = 0
        else:
            raise NotImplementedError
        # Every tile showing this module gets the new state, not only the
        # one that was tapped.
        await self.emit(await self.poll())
        return {"ok": True}
