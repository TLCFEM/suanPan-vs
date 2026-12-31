"""Elements, mirroring ``Element/ElementParser.cpp``.

``element <keyword> <tag> <parameters...>``
"""

from suanpan.element import _generated
from suanpan.element._generated import *  # noqa: F403
from suanpan.element._special import PatchCube, PatchQuad

__all__ = [*_generated.__all__, "PatchCube", "PatchQuad"]
