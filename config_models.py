"""Configuration models for AJAZZ AKP153 button configuration."""

import sys

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ButtonConfig(BaseModel):
    """Configuration for a single button."""

    model_config = ConfigDict(extra="allow")

    label: str | None = Field(None, description="Display label for the button")
    command: str | None = Field(None, description="Shell command to execute")
    script: str | None = Field(None, description="Script or multiline command")
    type: str | None = Field(
        None, description="Execution type: shell, clipboard, script"
    )
    image: str | None = Field(
        None, description="Optional path to icon file (96×96 PNG)"
    )

    @model_validator(mode="before")
    @classmethod
    def resolve_command_from_script(cls, values):
        """If only script is provided, copy it to command for lookup convenience."""
        if isinstance(values, dict):
            command = values.get("command")
            script = values.get("script")
            if command is None and script is not None:
                values["command"] = script
        return values


class DeckLayout(BaseModel):
    """Logical grid. Only some grids have a USB driver; the others are offline only."""

    model_config = ConfigDict(extra="forbid")
    columns: int = Field(5, ge=1, le=12, strict=True)
    rows: int = Field(3, ge=1, le=8, strict=True)

    @property
    def size(self) -> int:
        return self.rows * self.columns

    @property
    def has_driver(self) -> bool:
        """5 × 3 everywhere. The SDK used on Linux has no 3 × 3 (AKP03) support here."""
        grid = (self.columns, self.rows)
        return grid == (5, 3) or (grid == (3, 3) and sys.platform != "linux")


class AjazzConfig(BaseModel):
    """Button assignments in row-major order."""

    layout: DeckLayout = Field(default_factory=DeckLayout)
    buttons: dict[int, ButtonConfig] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_button_ids(self):
        for key in self.buttons:
            if not 1 <= key <= self.layout.size:
                raise ValueError(
                    f"Button ID {key} must be between 1 and {self.layout.size}"
                )
        return self

    @field_validator("buttons")
    @classmethod
    def validate_button_labels(cls, v):
        """Validate non-None button labels are unique."""
        labels = [config.label for config in v.values() if config.label is not None]
        if len(labels) != len(set(labels)):
            raise ValueError("Button labels must be unique")
        return v
