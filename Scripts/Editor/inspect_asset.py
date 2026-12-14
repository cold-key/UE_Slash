"""UE5 Editor single-asset diagnostic inspector (low-token JSON output).

UE5 Editor Output Log (switch input dropdown to Python) single-line usage:
    import sys, unreal; p = unreal.Paths.project_dir() + "Scripts/Editor"; sys.path.insert(0, p) if p not in sys.path else None; import inspect_asset; report = inspect_asset.inspect_asset("/Game/Blueprints/BP_Example")

UE5 Editor Output Log (Cmd mode) CLI usage:
    py "Scripts/Editor/inspect_asset.py" "/Game/Blueprints/BP_Example"
    py "Scripts/Editor/inspect_asset.py" "/Game/UI/WBP_Example" --widget HealthBar
    py "Scripts/Editor/inspect_asset.py" "/Game/Data/DA_Example" --property attack_montage

Output:
    - Writes the diagnostic fields to Saved/Logs/asset_inspect.json
    - Prints compact JSON or a bounded summary with the report path to the Output Log
"""

from __future__ import annotations

import json
import os
import sys
from itertools import islice
from typing import Any

try:
    import unreal
except ImportError:  # Allows syntax check / static inspection outside Unreal Editor.
    unreal = None


MAX_STRING_LEN = 200
MAX_LIST_LEN = 30
MAX_PROPS = 80
MAX_DEPTH = 4
MAX_CONSOLE_CHARS = 4000

# Internal / transient / noisy properties skipped during property inspection.
IGNORED_PROPERTY_NAMES = {
    "uber_graph_frame",
    "actor_guid",
    "actor_instance_guid",
    "blueprint_created_components",
    "instance_components",
    "owned_components",
    "root_component",
    "primary_actor_tick",
    "primary_component_tick",
    "cached_max_draw_distance",
    "body_instance",
    "asset_import_data",
    "thumbnail_info",
    "compiled_data",
    "bulk_data",
    "raw_data",
    "bytecode",
    "widget_tree",
    "slot",
}

BINARY_NAME_KEYWORDS = (
    "bulk_data",
    "raw_data",
    "raw_bytes",
    "binary",
    "bytecode",
    "serialized_data",
    "cooked_data",
    "compressed_data",
)


def _truncate_str(text: str) -> str:
    if len(text) <= MAX_STRING_LEN:
        return text
    return f"{text[:MAX_STRING_LEN]}... <truncated, len={len(text)}>"


def _is_binary_prop_name(name: str) -> bool:
    lower = name.lower()
    return any(keyword in lower for keyword in BINARY_NAME_KEYWORDS)


def _is_empty_value(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, (str, list, tuple, dict, set)) and len(val) == 0:
        return True
    return False


def _safe_obj_label(obj: Any) -> str:
    if obj is None:
        return "None"
    for method_name in ("get_path_name", "get_name"):
        fn = getattr(obj, method_name, None)
        if callable(fn):
            try:
                res = fn()
                if res:
                    return _truncate_str(str(res))
            except Exception:
                pass
    return _truncate_str(str(obj))


def _sanitize_value(val: Any, depth: int = 0) -> Any:
    if val is None or isinstance(val, (bool, int, float)):
        return val

    if isinstance(val, (bytes, bytearray, memoryview)):
        return f"<binary omitted, len={len(val)}>"

    if isinstance(val, str):
        return _truncate_str(val)

    if depth >= MAX_DEPTH:
        return f"<{type(val).__name__} omitted at depth {depth}>"

    if unreal is not None:
        if isinstance(val, unreal.Class):
            return _safe_obj_label(val)
        if isinstance(val, unreal.Object):
            return _safe_obj_label(val)
        if isinstance(val, unreal.EnumBase):
            return _truncate_str(str(getattr(val, "name", val)))
        if isinstance(val, (unreal.Name, unreal.Text)):
            return _truncate_str(str(val))
        if isinstance(val, unreal.StructBase):
            export_fn = getattr(val, "export_text", None)
            if callable(export_fn):
                try:
                    return _truncate_str(str(export_fn()))
                except Exception:
                    pass
            return _truncate_str(str(val))

    if isinstance(val, dict) or (unreal is not None and isinstance(val, unreal.Map)):
        out_dict: dict[str, Any] = {}
        for k, v in islice(val.items(), MAX_LIST_LEN):
            out_dict[_truncate_str(str(k))] = _sanitize_value(v, depth + 1)
        if len(val) > MAX_LIST_LEN:
            out_dict["__truncated__"] = f"showing {MAX_LIST_LEN} of {len(val)}"
        return out_dict

    if isinstance(val, (list, tuple, set)) or (unreal is not None and isinstance(val, (unreal.Array, unreal.Set))):
        sanitized = [_sanitize_value(item, depth + 1) for item in islice(val, MAX_LIST_LEN)]
        if len(val) > MAX_LIST_LEN:
            sanitized.append(f"... <truncated, total={len(val)}>")
        return sanitized

    return _truncate_str(str(val))


def _collect_candidate_properties(obj: Any, blueprint: Any = None) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()

    def _add(prop_name: str) -> None:
        if not prop_name or prop_name.startswith("_"):
            return
        if prop_name in IGNORED_PROPERTY_NAMES or _is_binary_prop_name(prop_name):
            return
        if prop_name not in seen:
            seen.add(prop_name)
            names.append(prop_name)

    for attr in dir(obj):
        if attr.startswith("_"):
            continue
        # Filter out bound methods quickly without invoking property getters.
        cls_attr = getattr(type(obj), attr, None)
        if callable(cls_attr) and not isinstance(cls_attr, property):
            continue
        _add(attr)

    if blueprint is not None:
        try:
            new_vars = blueprint.get_editor_property("new_variables")
            if new_vars:
                for var_desc in new_vars:
                    var_name = None
                    try:
                        var_name = var_desc.get_editor_property("var_name")
                    except Exception:
                        var_name = getattr(var_desc, "var_name", None)
                    if var_name:
                        _add(str(var_name))
        except Exception:
            pass

    return names


def _resolve_blueprint_classes(asset: Any, asset_path: str) -> tuple[Any, Any]:
    gen_class = None
    parent_class = None

    try:
        gen_class = unreal.EditorAssetLibrary.load_blueprint_class(asset_path)
    except Exception:
        pass

    if gen_class is None:
        gen_fn = getattr(asset, "generated_class", None)
        if callable(gen_fn):
            try:
                gen_class = gen_fn()
            except Exception:
                pass
        if gen_class is None:
            try:
                gen_class = asset.get_editor_property("generated_class")
            except Exception:
                pass

    try:
        parent_class = asset.get_editor_property("parent_class")
    except Exception:
        pass

    if parent_class is None and gen_class is not None:
        for resolver in (
            lambda: unreal.SystemLibrary.get_super_class(gen_class),
            lambda: gen_class.get_super_class(),
        ):
            try:
                parent_class = resolver()
                if parent_class is not None:
                    break
            except Exception:
                pass

    if parent_class is None and gen_class is not None:
        # ParentClass is an export-text path to the immediate parent, including Blueprint parents.
        try:
            data = unreal.AssetRegistryHelpers.create_asset_data(asset)
            parent_path = data.get_tag_value("ParentClass")
            if parent_path:
                class_path = parent_path.split("'", 1)[-1].rstrip("'")
                parent_class = unreal.load_class(None, class_path)
        except Exception:
            pass

    return gen_class, parent_class


def _extract_components_via_subobject_subsystem(blueprint: Any) -> list[dict[str, Any]] | None:
    if not hasattr(unreal, "SubobjectDataSubsystem"):
        return None
    if not hasattr(unreal, "SubobjectDataBlueprintFunctionLibrary"):
        return None

    try:
        subsystem = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
        if subsystem is None:
            return None
        handles = subsystem.k2_gather_subobject_data_for_blueprint(blueprint)
        if not handles:
            return None
    except Exception:
        return None

    lib = unreal.SubobjectDataBlueprintFunctionLibrary
    handle_list = list(handles)
    nodes: list[dict[str, Any]] = []
    handle_to_idx: list[tuple[Any, int]] = []

    def _find_handle_index(target_handle: Any) -> int:
        if target_handle is None:
            return -1
        try:
            is_valid = lib.is_handle_valid(target_handle)
            if not is_valid:
                return -1
        except Exception:
            pass
        for h, idx in handle_to_idx:
            try:
                if h == target_handle:
                    return idx
            except Exception:
                continue
        return -1

    for handle in handle_list:
        try:
            data = lib.get_data(handle)
        except Exception:
            continue

        is_comp = False
        try:
            is_comp = bool(lib.is_component(data))
        except Exception:
            pass

        obj = None
        try:
            obj = lib.get_object(data)
        except Exception:
            pass

        if not is_comp and (obj is None or not isinstance(obj, unreal.ActorComponent)):
            continue

        comp_name = None
        for getter in (
            lambda: str(lib.get_variable_name(data)),
            lambda: str(lib.get_display_name(data)),
            lambda: obj.get_name() if obj is not None else "",
        ):
            try:
                candidate = getter()
                if candidate and candidate != "None":
                    comp_name = candidate
                    break
            except Exception:
                continue

        comp_class = obj.get_class().get_name() if obj is not None else "Unknown"
        parent_handle = None
        for parent_getter in (
            lambda: data.get_parent_handle(),
            lambda: lib.get_parent_handle(data),
        ):
            try:
                parent_handle = parent_getter()
                if parent_handle is not None:
                    break
            except Exception:
                continue

        node_idx = len(nodes)
        handle_to_idx.append((handle, node_idx))
        nodes.append(
            {
                "name": _truncate_str(comp_name or f"Component_{node_idx}"),
                "class": comp_class,
                "_parent_handle": parent_handle,
                "children": [],
            }
        )

    roots: list[dict[str, Any]] = []
    for node in nodes:
        parent_idx = _find_handle_index(node.pop("_parent_handle", None))
        if 0 <= parent_idx < len(nodes) and nodes[parent_idx] is not node:
            nodes[parent_idx]["children"].append(node)
        else:
            roots.append(node)

    def _prune_empty_children(item: dict[str, Any]) -> dict[str, Any]:
        children = item.get("children", [])
        if not children:
            item.pop("children", None)
        else:
            if len(children) > MAX_LIST_LEN:
                total = len(children)
                children = [_prune_empty_children(c) for c in children[:MAX_LIST_LEN]]
                children.append({"__truncated__": f"total={total}"})
            else:
                children = [_prune_empty_children(c) for c in children]
            item["children"] = children
        return item

    return [_prune_empty_children(r) for r in roots[:MAX_LIST_LEN]]


def _extract_components_fallback(cdo: Any) -> list[dict[str, Any]]:
    if cdo is None or not isinstance(cdo, unreal.Actor):
        return []
    try:
        comps = list(cdo.get_components_by_class(unreal.ActorComponent))
    except Exception:
        return []

    comp_map: dict[str, dict[str, Any]] = {}
    parent_map: dict[str, str] = {}
    for comp in comps:
        name = comp.get_name()
        comp_map[name] = {"name": _truncate_str(name), "class": comp.get_class().get_name(), "children": []}
        if isinstance(comp, unreal.SceneComponent):
            try:
                parent = comp.get_attach_parent()
                if parent is not None:
                    parent_map[name] = parent.get_name()
            except Exception:
                pass

    roots: list[dict[str, Any]] = []
    for name, node in comp_map.items():
        parent_name = parent_map.get(name)
        if parent_name and parent_name in comp_map and parent_name != name:
            comp_map[parent_name]["children"].append(node)
        else:
            roots.append(node)

    for node in comp_map.values():
        if not node["children"]:
            node.pop("children", None)

    return roots[:MAX_LIST_LEN]


def _same_property_value(value: Any, parent_value: Any) -> bool | None:
    if value is parent_value:
        return True
    if value is None or parent_value is None:
        return False
    if unreal is not None and isinstance(value, unreal.Object):
        return value == parent_value
    # Avoid Python's identity fallback for value wrappers without equality support.
    equal = type(value).__eq__(value, parent_value)
    return None if equal is NotImplemented else bool(equal)


def _extract_cdo_overrides(cdo: Any, parent_cdo: Any, blueprint: Any) -> dict[str, Any]:
    if cdo is None or parent_cdo is None:
        missing = "child" if cdo is None else "parent"
        return {"override_comparison": f"unavailable: {missing} class default object unavailable"}

    overrides: dict[str, Any] = {}
    uncompared: list[str] = []
    total_found = 0
    for name in _collect_candidate_properties(cdo, blueprint=blueprint):
        try:
            raw_val = cdo.get_editor_property(name)
            if isinstance(raw_val, (bytes, bytearray, memoryview)):
                continue
            equal = _same_property_value(raw_val, parent_cdo.get_editor_property(name))
        except Exception:
            equal = None
        if equal is None:
            uncompared.append(name)
            continue
        if equal:
            continue

        total_found += 1
        if len(overrides) < MAX_PROPS:
            overrides[name] = _sanitize_value(raw_val)

    if total_found > MAX_PROPS:
        overrides["__truncated__"] = f"showing {MAX_PROPS} of {total_found} overridden properties"
    result: dict[str, Any] = {}
    if overrides:
        result["overridden_properties"] = overrides
    if uncompared:
        result["override_comparison"] = "partial"
        result["uncompared_properties"] = _sanitize_value(uncompared)
    return result


def _query_property(obj: Any, name: str) -> dict[str, Any]:
    if obj is None:
        return {"name": name, "status": "unavailable"}
    try:
        value = obj.get_editor_property(name)
    except Exception as exc:
        return {"name": name, "status": "unavailable", "reason": _truncate_str(str(exc))}
    return {"name": name, "status": "found", "value": _sanitize_value(value)}


def _query_widget(asset: Any, name: str) -> dict[str, Any]:
    # Templates in the loaded Blueprint's own WidgetTree are direct UObject children.
    # Inherited templates and runtime instances belong to other outers.
    result = {"name": name, "scope": "local_widget_tree", "status": "unavailable"}
    try:
        tree = unreal.find_object(asset, "WidgetTree")
        if tree is not None:
            widget = unreal.find_object(tree, name, unreal.Widget)
            if widget is None:
                result["status"] = "not_found_in_local_tree"
            else:
                result.update(status="found", **_widget_description(widget))
    except Exception as exc:
        result["reason"] = _truncate_str(str(exc))
    return result


def _widget_description(widget: Any) -> dict[str, Any]:
    info: dict[str, Any] = {
        "name": _truncate_str(widget.get_name()),
        "class": widget.get_class().get_name(),
    }
    try:
        info["is_variable"] = bool(widget.get_editor_property("is_variable"))
    except Exception:
        is_var = getattr(widget, "is_variable", None)
        if is_var is not None:
            info["is_variable"] = bool(is_var)

    return info


def _extract_widget_info(widget: Any, depth: int = 0) -> dict[str, Any]:
    info = _widget_description(widget)
    if hasattr(unreal, "PanelWidget") and isinstance(widget, unreal.PanelWidget):
        children_nodes: list[Any] = []
        child_count = 0
        try:
            child_count = int(widget.get_children_count())
            if child_count and depth >= MAX_DEPTH:
                info["children_omitted"] = child_count
                return info
            for i in range(min(child_count, MAX_LIST_LEN)):
                child = widget.get_child_at(i)
                if child is not None:
                    children_nodes.append(_extract_widget_info(child, depth + 1))
            if child_count > MAX_LIST_LEN:
                children_nodes.append(f"... <truncated, total={child_count}>")
        except Exception:
            pass
        if children_nodes:
            info["children"] = children_nodes

    return info


def _extract_widget_blueprint_data(asset: Any, cdo: Any) -> dict[str, Any]:
    result: dict[str, Any] = {}
    widget_tree = None
    try:
        widget_tree = asset.get_editor_property("widget_tree")
    except Exception:
        widget_tree = getattr(asset, "widget_tree", None)

    if widget_tree is not None:
        root_widget = None
        try:
            root_widget = widget_tree.get_editor_property("root_widget")
        except Exception:
            root_widget = getattr(widget_tree, "root_widget", None)

        if root_widget is not None:
            result["widget_tree"] = _extract_widget_info(root_widget)
            return result

        all_widgets = None
        try:
            all_widgets = widget_tree.get_editor_property("all_widgets")
        except Exception:
            all_widgets = getattr(widget_tree, "all_widgets", None)

        if all_widgets:
            widget_list = list(all_widgets)
            entries: list[Any] = []
            for w in widget_list[:MAX_LIST_LEN]:
                if w is not None:
                    entries.append(_widget_description(w))
            if len(widget_list) > MAX_LIST_LEN:
                entries.append(f"... <truncated, total={len(widget_list)}>")
            result["widgets"] = entries
            return result

    # Fallback: scan CDO properties referencing Widget instances (typically BindWidget / is_variable slots).
    if cdo is not None and hasattr(unreal, "Widget"):
        bound_widgets: list[dict[str, Any]] = []
        for name in _collect_candidate_properties(cdo, blueprint=asset):
            try:
                val = cdo.get_editor_property(name)
            except Exception:
                continue
            if isinstance(val, unreal.Widget):
                bound_widgets.append(
                    {
                        "name": name,
                        "class": val.get_class().get_name(),
                        "is_variable": True,
                    }
                )
        if bound_widgets:
            if len(bound_widgets) > MAX_LIST_LEN:
                total = len(bound_widgets)
                bound_widgets = bound_widgets[:MAX_LIST_LEN]
                bound_widgets.append({"__truncated__": f"total={total}"})
            result["widgets_fallback"] = bound_widgets
            return result

    result["widgets_note"] = "WidgetTree not directly exposed in this UE Python build."
    return result


def _extract_public_properties(asset: Any) -> dict[str, Any]:
    props: dict[str, Any] = {}
    total_found = 0
    for name in _collect_candidate_properties(asset):
        try:
            raw_val = asset.get_editor_property(name)
        except Exception:
            continue

        if isinstance(raw_val, (bytes, bytearray, memoryview)):
            continue

        sanitized_val = _sanitize_value(raw_val)
        if _is_empty_value(sanitized_val):
            continue

        total_found += 1
        if len(props) < MAX_PROPS:
            props[name] = sanitized_val

    if total_found > MAX_PROPS:
        props["__truncated__"] = f"showing {MAX_PROPS} of {total_found} properties"
    return props


def _resolve_output_path(output_path: str | None) -> str:
    if output_path:
        return os.path.abspath(output_path)
    if unreal is not None:
        try:
            saved_dir = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir())
            return os.path.join(saved_dir, "Logs", "asset_inspect.json")
        except Exception:
            pass
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    return os.path.join(project_root, "Saved", "Logs", "asset_inspect.json")


def _write_and_print(payload: dict[str, Any], output_path: str | None) -> dict[str, Any]:
    target_path = _resolve_output_path(output_path)
    console_payload = payload
    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        with open(target_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except Exception as exc:
        console_payload = {**payload, "write_error": _truncate_str(str(exc))}

    preview = json.dumps(console_payload, ensure_ascii=False, separators=(",", ":"))
    if len(preview) > MAX_CONSOLE_CHARS:
        summary = {key: _truncate_str(str(console_payload[key]))
                   for key in ("asset_path", "kind", "error", "write_error") if key in console_payload}
        summary.update(console_truncated=True, sections=list(payload))
        if "write_error" not in console_payload:
            summary["report_path"] = target_path
        for key in ("property", "widget"):
            if key in payload:
                summary[key] = {k: payload[key][k] for k in ("name", "status") if k in payload[key]}
        # Paths and query names are user input and can themselves exceed the console budget.
        preview = json.dumps(summary, ensure_ascii=False, separators=(",", ":"))
        if len(preview) > MAX_CONSOLE_CHARS:
            preview = json.dumps({"console_truncated": True, "report_written": "report_path" in summary})
    print(preview)
    return payload


def inspect_asset(asset_path: str, output_path: str | None = None, *,
                  property_name: str | None = None, widget_name: str | None = None) -> dict[str, Any]:
    """Inspect one asset, or query one editor property or local widget template by name."""
    if property_name is not None and widget_name is not None:
        return _write_and_print({"asset_path": asset_path, "error": "Choose one property or widget."}, output_path)
    if unreal is None:
        return _write_and_print(
            {
                "error": "This script must be executed inside Unreal Editor Python.",
                "asset_path": asset_path,
            },
            output_path,
        )

    asset = None
    try:
        asset = unreal.EditorAssetLibrary.load_asset(asset_path)
    except Exception:
        pass
    if asset is None:
        try:
            asset = unreal.load_asset(asset_path)
        except Exception:
            pass

    if asset is None:
        return _write_and_print(
            {"error": "Asset not found or failed to load.", "asset_path": asset_path},
            output_path,
        )

    result: dict[str, Any] = {
        "asset_path": asset.get_path_name(),
        "asset_class": asset.get_class().get_name(),
    }

    is_widget_bp = hasattr(unreal, "WidgetBlueprint") and isinstance(asset, unreal.WidgetBlueprint)
    is_blueprint = hasattr(unreal, "Blueprint") and isinstance(asset, unreal.Blueprint)
    is_data_asset = hasattr(unreal, "DataAsset") and isinstance(asset, unreal.DataAsset)

    if widget_name is not None:
        if is_widget_bp:
            result["kind"] = "WidgetBlueprint"
            result["widget"] = _query_widget(asset, widget_name)
        else:
            result["error"] = "Widget lookup requires a WidgetBlueprint."
        return _write_and_print(result, output_path)

    if is_widget_bp or is_blueprint:
        gen_class, parent_class = _resolve_blueprint_classes(asset, asset_path)
        result["parent_class"] = _safe_obj_label(parent_class) if parent_class is not None else "Unknown"
        if gen_class is not None:
            result["generated_class"] = _safe_obj_label(gen_class)

        cdo = None
        parent_cdo = None
        if gen_class is not None:
            try:
                cdo = unreal.get_default_object(gen_class)
            except Exception:
                pass
        if parent_class is not None:
            try:
                parent_cdo = unreal.get_default_object(parent_class)
            except Exception:
                pass

        result["kind"] = "WidgetBlueprint" if is_widget_bp else "Blueprint"
        if property_name is not None:
            result["property"] = _query_property(cdo, property_name)
            return _write_and_print(result, output_path)
        if is_widget_bp:
            result.update(_extract_widget_blueprint_data(asset, cdo))
        else:
            components = _extract_components_via_subobject_subsystem(asset)
            if components is None:
                components = _extract_components_fallback(cdo)
            if components:
                result["components"] = components

        result.update(_extract_cdo_overrides(cdo, parent_cdo, asset))

    else:
        result["kind"] = "DataAsset" if is_data_asset else "Other"
        if property_name is not None:
            result["property"] = _query_property(asset, property_name)
        else:
            props = _extract_public_properties(asset)
            if props:
                result["properties"] = props

    return _write_and_print(result, output_path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Inspect one Unreal asset.")
    parser.add_argument("asset_path")
    query = parser.add_mutually_exclusive_group()
    query.add_argument("--property", dest="property_name", metavar="NAME")
    query.add_argument("--widget", dest="widget_name", metavar="NAME")
    args = parser.parse_args()
    inspect_asset(args.asset_path, property_name=args.property_name, widget_name=args.widget_name)
