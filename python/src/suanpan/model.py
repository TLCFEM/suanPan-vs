"""The whole suanPan model, mirroring the composition of a suanPan
domain: global pools of domain objects plus a sequence of analysis
steps.

Objects are exported in exactly the order the C++ parser consumes
commands:

    node, material, expression, section, element, amplitude, group,
    orientation, modifier, initial, mass, then the step-0 criteria /
    convergers / loads / recorders / constraints, followed by every step
    block (step line, ``set`` properties, then the step children).
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, Field, model_validator

from suanpan.base import SuanpanObject
from suanpan.constraint import Constraint, Criterion
from suanpan.converger import Converger
from suanpan.domain import (
    Expression,
    Group,
    InitialCondition,
    Modifier,
    NodalMass,
    Node,
    Orientation,
)
from suanpan.element import Element
from suanpan.load import Amplitude, Load
from suanpan.material import Material
from suanpan.recorder import Recorder
from suanpan.section import Section
from suanpan.step import Step, cell_commands

__all__ = ["Model"]


_Object = TypeVar("_Object", bound=SuanpanObject)

# Export order also controls builder dispatch and duplicate-tag validation.
# Initial conditions and mass assignments do not own independent tag pools.
_POOLS = (
    ("nodes", Node, "node"),
    ("materials", Material, "material"),
    ("expressions", Expression, "expression"),
    ("sections", Section, "section"),
    ("elements", Element, "element"),
    ("amplitudes", Amplitude, "amplitude"),
    ("groups", Group, "group"),
    ("orientations", Orientation, "orientation"),
    ("modifiers", Modifier, "modifier"),
    ("initials", InitialCondition, None),
    ("masses", NodalMass, "element"),
    ("criteria", Criterion, "criterion"),
    ("convergers", Converger, "converger"),
    ("loads", Load, "load"),
    ("recorders", Recorder, "recorder"),
    ("constraints", Constraint, "constraint"),
    ("steps", Step, "step"),
)


@lru_cache(maxsize=512)
def _pool_for(cls: type[SuanpanObject]) -> str:
    for name, base, _ in _POOLS:
        if issubclass(cls, base):
            return name
    raise TypeError(f"cannot add object of type {cls.__name__}")


def _index_tags(kind: str, objects: list, tags: set[int]) -> None:
    for obj in objects:
        tag = getattr(obj, "tag", None)
        if tag is None:
            continue
        if tag in tags:
            raise ValueError(f"duplicate {kind} tag {tag}")
        tags.add(tag)


class Model(BaseModel):
    """A complete suanPan model.

    Every pool corresponds to one group of input commands; steps keep
    their order.  ``Model`` itself is not an input command object -- it
    is the container composing all of them.
    """

    model_config = {"validate_assignment": True, "extra": "forbid"}

    title: str = Field(default="", description="title written as a comment")
    nodes: list[Node] = Field(default_factory=list)
    materials: list[Material] = Field(default_factory=list)
    expressions: list[Expression] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    elements: list[Element] = Field(default_factory=list)
    amplitudes: list[Amplitude] = Field(default_factory=list)
    groups: list[Group] = Field(default_factory=list)
    orientations: list[Orientation] = Field(default_factory=list)
    modifiers: list[Modifier] = Field(default_factory=list)
    initials: list[InitialCondition] = Field(default_factory=list)
    masses: list[NodalMass] = Field(default_factory=list)
    #: criterion of the ``criterion`` command defined before any step
    criteria: list[Criterion] = Field(default_factory=list)
    #: convergers defined before any step
    convergers: list[Converger] = Field(default_factory=list)
    #: loads defined before any step stay active in every step
    loads: list[Load] = Field(default_factory=list)
    #: recorders defined before any step
    recorders: list[Recorder] = Field(default_factory=list)
    #: constraints defined before any step
    constraints: list[Constraint] = Field(default_factory=list)
    steps: list[Step] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_references(self) -> Model:
        tags: dict[str, set[int]] = {}
        for name, _, kind in _POOLS:
            if kind is not None:
                _index_tags(kind, getattr(self, name), tags.setdefault(kind, set()))
        tags["amplitude"].add(0)

        def check(
            tag_owner: SuanpanObject,
            tag: int | None,
            kind: str,
        ) -> None:
            if tag is None or tag in tags[kind]:
                return
            owner = getattr(tag_owner, "tag", "?")
            raise ValueError(
                f"{type(tag_owner).__name__} {owner} references missing {kind} {tag}"
            )

        for section in self.sections:
            check(section, getattr(section, "material_tag", None), "material")
        for element in self.elements:
            check(element, getattr(element, "material_tag", None), "material")
            check(element, getattr(element, "section_tag", None), "section")
        for scope in (self, *self.steps):
            for load in scope.loads:
                check(load, getattr(load, "amplitude_tag", None), "amplitude")
            for constraint in scope.constraints:
                check(constraint, getattr(constraint, "element_tag", None), "element")
        for amplitude in self.amplitudes:
            check(amplitude, getattr(amplitude, "expression_tag", None), "expression")
        for modifier in self.modifiers:
            for tag in getattr(modifier, "element_tags", []):
                check(modifier, tag, "element")
            check(modifier, getattr(modifier, "element_tag", None), "element")
        return self

    # ------------------------------------------------------------------ #
    # builder helpers                                                    #
    # ------------------------------------------------------------------ #
    def add(self, obj: _Object) -> _Object:
        """Append an object. Forward references are checked at export."""
        getattr(self, _pool_for(type(obj))).append(obj)
        return obj

    def step(self, step: Step) -> Step:
        """Append a step and return it."""
        return self.add(step)

    # ------------------------------------------------------------------ #
    # export                                                             #
    # ------------------------------------------------------------------ #
    def iter_commands(self) -> Iterator[str]:
        """Validate mutable pools before yielding the first command."""
        self.check_references()
        for line in self.title.splitlines():
            yield f"# {line}"
        for name, _, _kind in _POOLS:
            for obj in getattr(self, name):
                yield from (
                    cell_commands(obj) if isinstance(obj, Step) else obj.to_commands()
                )

    def to_commands(self) -> list[str]:
        """Export the model as a list of command lines."""
        return list(self.iter_commands())

    def export_text(self) -> str:
        """Export the model as the text of a ``.supan`` input file."""
        return "\n".join(self.iter_commands()) + "\n"

    def save(self, path: str | Path) -> Path:
        """Write the model to an input file and return its path."""
        path = Path(path)
        path.write_text(self.export_text(), encoding="utf-8")
        return path
