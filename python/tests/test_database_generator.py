"""First-level command extraction from ``process_command``'s TokenRegistry.

Upstream replaced the ``is_equal`` comparison chain with a static registry, so
the command list, handler factories and the surviving alias groups all come
from that table.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from generate_database import (  # noqa: E402
    COMMAND_ALIASES,
    parse_first_level,
    parse_first_level_commands,
)

SOURCE = ROOT.parent / "suanPan"

# The curated alias groups must all be present, so add dummy entries for the
# ones the focused fixture does not spell out below.
ALIAS_ENTRIES = "\n".join(
    f'            {{"{spelling}", [](cmd_context&) {{ overview(); }}}},'
    for canonical, group in COMMAND_ALIASES.items()
    for spelling in (canonical, *group)
    if spelling not in {"exit", "quit", "analyze", "analyse"}
)

REGISTRY = """\
    void group_handler(cmd_context& context) {
        context.command.seekg(0);
        context.result = create_new_group(context.domain(), context.command);
    }

    auto& command_registry() {
        static const TokenRegistry<void (*)(cmd_context&)> registry{
            {"exit", [](cmd_context& context) { context.result = SUANPAN_EXIT; }},
            {"quit", [](cmd_context& context) { context.result = SUANPAN_EXIT; }},
            {"analyze", analyze_handler},
            {"analyse", analyze_handler},
            {"element", [](cmd_context& context) { context.result = create_new_element(context.domain(), context.command); }},
            {"domain", [](cmd_context& context) { context.result = create_new_domain(context.model, context.command); }},
            {"group", [](cmd_context& context) { context.result = create_new_group(context.domain(), context.command); }},
            {"nodegroup", group_handler},
            {"import", [](cmd_context& context) { context.result = create_new_external_module(context.domain(), context.command); }},
            {"set", [](cmd_context& context) { context.result = set_property(context.domain(), context.command); }},
#ALIASES#
        };
        return registry;
    }
""".replace("#ALIASES#", ALIAS_ENTRIES)


def test_reads_inline_lambdas_and_named_handlers():
    commands = parse_first_level(REGISTRY)
    assert {
        "exit",
        "analyze",
        "element",
        "domain",
        "group",
        "nodegroup",
        "import",
        "set",
    } <= set(commands)
    assert commands["element"]["category"] == "element"
    assert commands["element"]["factory"] == "create_new_element"
    assert commands["domain"]["category"] == "domain"
    assert commands["import"]["category"] == "import"
    # Named helpers resolve their factory from their own function body.
    assert commands["nodegroup"]["category"] == "group"
    assert commands["nodegroup"]["factory"] == "create_new_group"
    # Legacy handlers without a create_new_* call have no category or types.
    assert commands["set"]["factory"] == "set_property"
    assert commands["set"]["category"] is None


def test_restores_alias_groups():
    commands = parse_first_level(REGISTRY)
    assert commands["exit"]["aliases"] == ["quit"]
    assert commands["analyze"]["aliases"] == ["analyse"]
    assert "quit" not in commands
    assert "analyse" not in commands


def test_rejects_duplicate_and_missing_spellings():
    with pytest.raises(SystemExit, match="duplicate first-level command"):
        parse_first_level(REGISTRY.replace('{"quit",', '{"exit",'))

    with pytest.raises(SystemExit, match="alias 'quit'"):
        parse_first_level(
            REGISTRY.replace(
                '            {"quit", [](cmd_context& context) { context.result = SUANPAN_EXIT; }},\n',
                "",
            )
        )


@pytest.mark.skipif(
    not (SOURCE / "Toolbox/command.cpp").exists(),
    reason="suanPan checkout not available",
)
def test_reads_upstream_process_command_registry():
    commands = parse_first_level_commands(SOURCE)
    assert len(commands) > 100
    assert commands["exit"]["aliases"] == ["quit"]
    assert commands["var"]["aliases"] == ["variable"]
    assert commands["element"]["category"] == "element"
    assert commands["fix"]["category"] == "constraint"
    assert commands["uniformdisp"]["category"] == "constraint"
    assert commands["uniformdisplacement"]["category"] == "constraint"
    assert commands["nodegroup"]["category"] == "group"
    assert commands["hdf5recorder"]["category"] == "recorder"
    assert "analyse" not in commands
    assert "cload" in commands  # shorthand, not an alias of `load`
