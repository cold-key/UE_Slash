"""Refactor ABP_SlashCharacter to follow a clean one-way C++ -> AnimGraph architecture.

What this script does:
1. Clears ABP_SlashCharacter's EventGraph (attack lifecycle now lives in ASlashCharacter C++).
2. Removes disconnected orphan nodes from the top-level AnimGraph (unused LayeredBoneBlend / UseCachedPose).
3. Upgrades locomotion and airborne state transitions to Fast-Path C++ semantic booleans:
   - SportMachine Idle -> Run: bShouldMove
   - SportMachine Run -> Idle: bIsIdle
   - MainMachine InSky -> InFalling: bIsGrounded
   - MainMachine InFalling -> InGround (early cancel): (GetRelevantAnimTime > 0.2) && bShouldMove
4. Compiles and validates ABP_SlashCharacter, ABP_Echo_Foot_Trace, and BP_SlashCharacter with zero errors/warnings.

Usage (headless UnrealEditor-Cmd):
    UnrealEditor-Cmd.exe Slash.uproject -run=pythonscript -script=Scripts/Editor/refactor_anim_blueprint.py \
        -EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities -unattended -nop4 -nosplash -nullrhi
"""

from __future__ import annotations

import json
from pathlib import Path
import unreal


ABP_PATH = "/Game/Blueprints/Characters/ABP_SlashCharacter"
FOOT_TRACE_ABP_PATH = "/Game/Blueprints/Characters/ABP_Echo_Foot_Trace"
CHARACTER_BP_PATH = "/Game/Blueprints/Characters/BP_SlashCharacter"

LIB = unreal.BlueprintEditorLibrary
PINS = unreal.BlueprintGraphPinLibrary


def _has_any_connection(node: unreal.EdGraphNode) -> bool:
    for pin in list(LIB.list_input_pins(node)) + list(LIB.list_output_pins(node)):
        if PINS.list_connected_pins(pin):
            return True
    return False


def _replace_transition_with_bool(graph: unreal.EdGraph, property_name: str) -> None:
    """Replace a transition graph's logic with a single Fast-Path C++ boolean getter."""
    ge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
    nodes = list(ge.list_all_nodes())

    result_node = None
    other_nodes = []
    for node in nodes:
        if node.get_class().get_name() == "AnimGraphNode_TransitionResult":
            result_node = node
        else:
            other_nodes.append(node)

    assert result_node is not None, f"Missing AnimGraphNode_TransitionResult in {graph.get_path_name()}"

    if other_nodes:
        ge.remove_nodes(other_nodes)

    result_pos = LIB.get_node_pos(result_node)
    getter = ge.add_get_member_variable_node(property_name)
    assert getter is not None, f"Failed to create getter for '{property_name}' in {graph.get_path_name()}"
    LIB.set_node_pos(getter, unreal.IntPoint(int(result_pos.x) - 280, int(result_pos.y) + 16))

    out_pin = LIB.find_output_pin(getter, property_name)
    in_pin = LIB.find_input_pin(result_node, "bCanEnterTransition")
    assert PINS.is_valid(out_pin), f"Missing output pin '{property_name}'"
    assert PINS.is_valid(in_pin), "Missing input pin 'bCanEnterTransition'"
    assert PINS.try_create_connection(out_pin, in_pin), (
        f"Failed to connect {property_name} -> bCanEnterTransition in {graph.get_path_name()}"
    )


def _upgrade_landing_early_cancel_transition(graph: unreal.EdGraph) -> None:
    """Upgrade InFalling -> InGround early cancel from (Time > 0.2 && Speed >= 0) to (Time > 0.2 && bShouldMove)."""
    ge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
    nodes = list(ge.list_all_nodes())

    and_node = None
    for node in nodes:
        if node.get_class().get_name() == "K2Node_CommutativeAssociativeBinaryOperator":
            and_node = node
            break
    assert and_node is not None, f"Missing BooleanAND node in {graph.get_path_name()}"

    pin_b = LIB.find_input_pin(and_node, "B")
    assert PINS.is_valid(pin_b), "Missing input pin B on BooleanAND"

    # Collect existing upstream nodes connected to pin B (GreaterEqual + Speed getter, or existing bShouldMove).
    connected_to_b = list(PINS.list_connected_pins(pin_b))
    if len(connected_to_b) == 1:
        src_node = PINS.get_owning_node(connected_to_b[0])
        if src_node.get_class().get_name() == "K2Node_VariableGet" and str(PINS.get_pin_name(connected_to_b[0])) == "bShouldMove":
            return

    to_remove = []
    stack = [PINS.get_owning_node(p) for p in connected_to_b]
    seen = set()
    while stack:
        cur = stack.pop()
        if cur is None or cur.get_name() in seen:
            continue
        seen.add(cur.get_name())
        to_remove.append(cur)
        for inp in LIB.list_input_pins(cur):
            for upstream_pin in PINS.list_connected_pins(inp):
                upstream_node = PINS.get_owning_node(upstream_pin)
                if upstream_node is not None and upstream_node.get_name() not in seen:
                    stack.append(upstream_node)

    if to_remove:
        ge.remove_nodes(to_remove)

    and_pos = LIB.get_node_pos(and_node)
    getter = ge.add_get_member_variable_node("bShouldMove")
    assert getter is not None, "Failed to add bShouldMove getter to landing early-cancel transition"
    LIB.set_node_pos(getter, unreal.IntPoint(int(and_pos.x) - 280, int(and_pos.y) + 64))

    out_pin = LIB.find_output_pin(getter, "bShouldMove")
    assert PINS.is_valid(out_pin), "Missing bShouldMove output pin"
    assert PINS.try_create_connection(out_pin, pin_b), "Failed to connect bShouldMove -> BooleanAND.B"


def _assert_blueprint_clean(bp: unreal.Blueprint, label: str) -> None:
    assert LIB.compile_blueprint(bp), f"Compile failed for {label}"
    for graph in LIB.list_graphs(bp):
        ge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
        errors = list(ge.list_nodes_with_errors())
        warnings = list(ge.list_nodes_with_warnings())
        assert not errors, f"{label} graph {graph.get_path_name()} has errors: {[n.get_name() for n in errors]}"
        assert not warnings, f"{label} graph {graph.get_path_name()} has warnings: {[n.get_name() for n in warnings]}"


def refactor() -> dict:
    bp = unreal.load_asset(ABP_PATH)
    assert bp is not None, f"Failed to load {ABP_PATH}"
    parent = LIB.get_blueprint_parent_class(bp)
    assert parent.get_path_name() == "/Script/Slash.SlashAnimInstance", f"Unexpected parent: {parent.get_path_name()}"

    # 1. Clear EventGraph so AnimBP contains zero Gameplay callbacks or Tick logic.
    event_graph = LIB.find_event_graph(bp)
    assert event_graph is not None, "Missing EventGraph"
    event_editor = unreal.BlueprintGraphEditor.get_graph_editor(event_graph)
    removed_event_nodes = [n.get_name() for n in event_editor.list_all_nodes()]
    if removed_event_nodes:
        event_editor.remove_nodes(list(event_editor.list_all_nodes()))
    assert len(event_editor.list_all_nodes()) == 0, "EventGraph should be completely empty"
    assert not event_editor.find_event_node("AnimNotify_AttackEnd"), "AnimNotify_AttackEnd should be removed"

    # 2. Remove disconnected dead nodes in the top-level AnimGraph.
    removed_anim_nodes = []
    updated_transitions = []

    for graph in LIB.list_graphs(bp):
        path = graph.get_path_name()
        if path.endswith(":AnimGraph"):
            ge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
            dead_nodes = []
            for node in ge.list_all_nodes():
                cls = node.get_class().get_name()
                if cls in {"AnimGraphNode_LayeredBoneBlend", "AnimGraphNode_UseCachedPose"} and not _has_any_connection(node):
                    dead_nodes.append(node)
                    removed_anim_nodes.append(f"{cls}:{node.get_name()}")
            if dead_nodes:
                ge.remove_nodes(dead_nodes)
        elif "SportMachine.AnimStateTransitionNode_0.Transition" in path:
            _replace_transition_with_bool(graph, "bShouldMove")
            updated_transitions.append("SportMachine.Idle->Run = bShouldMove")
        elif "SportMachine.AnimStateTransitionNode_1.Transition" in path:
            _replace_transition_with_bool(graph, "bIsIdle")
            updated_transitions.append("SportMachine.Run->Idle = bIsIdle")
        elif "MainMachine.AnimStateTransitionNode_1.Transition" in path:
            _replace_transition_with_bool(graph, "bIsGrounded")
            updated_transitions.append("MainMachine.InSky->InFalling = bIsGrounded")
        elif "MainMachine.AnimStateTransitionNode_3.Transition" in path:
            _upgrade_landing_early_cancel_transition(graph)
            updated_transitions.append("MainMachine.InFalling->InGround(early) = (Time > 0.2) && bShouldMove")

    assert len(updated_transitions) == 4, f"Expected 4 transition upgrades, got: {updated_transitions}"

    # 3. Compile and validate ABP_SlashCharacter and dependent Blueprints.
    _assert_blueprint_clean(bp, "ABP_SlashCharacter")

    foot_bp = unreal.load_asset(FOOT_TRACE_ABP_PATH)
    assert foot_bp is not None, f"Failed to load {FOOT_TRACE_ABP_PATH}"
    _assert_blueprint_clean(foot_bp, "ABP_Echo_Foot_Trace")

    char_bp = unreal.load_asset(CHARACTER_BP_PATH)
    assert char_bp is not None, f"Failed to load {CHARACTER_BP_PATH}"
    _assert_blueprint_clean(char_bp, "BP_SlashCharacter")

    assert unreal.EditorAssetLibrary.save_loaded_asset(bp, False), f"Failed to save {ABP_PATH}"

    report = {
        "asset": ABP_PATH,
        "parent": parent.get_path_name(),
        "event_graph_node_count": len(event_editor.list_all_nodes()),
        "removed_event_nodes": removed_event_nodes,
        "removed_dead_anim_nodes": removed_anim_nodes,
        "updated_transitions": updated_transitions,
        "compiled_clean": ["ABP_SlashCharacter", "ABP_Echo_Foot_Trace", "BP_SlashCharacter"],
    }

    report_path = Path(unreal.Paths.project_saved_dir()) / "Logs" / "anim_refactor_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    unreal.log("ANIM_REFACTOR_SUCCESS " + json.dumps(report, ensure_ascii=False))
    return report


if __name__ == "__main__":
    refactor()
