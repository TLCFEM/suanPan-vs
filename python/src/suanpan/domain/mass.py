"""Nodal masses, mirroring ``create_new_mass`` in ``Element/ElementParser.cpp``
(the ``mass`` command always builds a ``Mass3D`` element)."""

from __future__ import annotations

from pydantic import Field, field_validator

from suanpan.base import SuanpanObject
from suanpan.toolbox.dof import DofToken, parse_dof

__all__ = ["NodalMass"]


class NodalMass(SuanpanObject):
    """The ``mass`` command (C++ class ``Mass3D``)."""

    command = "mass"
    keyword = "mass"
    summary = "nodal point mass"

    node_tag: int = Field(description="node tag")
    magnitude: float = Field(description="mass magnitude")
    dof: DofToken = Field(description="degree of freedom identifier")

    @field_validator("dof")
    @classmethod
    def _mechanical_dofs(cls, value: str) -> str:
        if any(index > 6 for index in parse_dof(value)):
            raise ValueError("mass supports only DOFs 1 through 6")
        return value

    def to_commands(self) -> list[str]:
        # `mass <tag> <node> <magnitude> <dof>`
        indices = " ".join(str(int(index)) for index in parse_dof(self.dof))
        return [f"mass {self.tag} {self.node_tag} {self.magnitude:.12g} {indices}"]
