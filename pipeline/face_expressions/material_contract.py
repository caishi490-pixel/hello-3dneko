# SPDX-License-Identifier: Apache-2.0
"""Validate manually authored material-to-socket bindings without importing Blender."""
import math

LAYERS = ("BlinkL", "BlinkR", "Mouth", "Round")


def validate_materials(bindings, cal):
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError("materials: map the participating material names and skin inputs by hand")
    painted = set()
    for name, spec in bindings.items():
        if name not in cal["material_sources"]:
            raise ValueError("material not in calibration: " + name)
        if not isinstance(spec, dict):
            raise ValueError(name + ": missing layers, albedo_inputs and eye_effects")
        layers, albedos, effects = (spec.get(k) for k in ("layers", "albedo_inputs", "eye_effects"))
        if not all(isinstance(x, list) for x in (layers, albedos, effects)):
            raise ValueError(name + ": declare layers, albedo_inputs and eye_effects explicitly")
        if (len(set(layers)) != len(layers) or set(layers) - set(LAYERS)
                or bool(layers) != bool(albedos) or not (albedos or effects)):
            raise ValueError(name + ": invalid paint layer assignment")
        targets = set()
        for endpoint in albedos + effects:
            key = socket_key(endpoint)
            if key in targets:
                raise ValueError(name + ": duplicate input " + str(key))
            targets.add(key)
        for effect in effects:
            if ("covered_value" in effect) == ("skin_source" in effect):
                raise ValueError(name + ": specify either measured covered_value or skin_source")
            if "skin_source" in effect:
                socket_key(effect["skin_source"])
            else:
                v = effect["covered_value"]
                if type(v) not in (float, int) or not math.isfinite(v):
                    raise ValueError(name + ": covered_value must be a finite measured scalar")
        catalog = cal.get("material_sockets", {}).get(name)
        if catalog is not None:
            def port_type(spec, direction):
                node, socket = socket_key(spec)
                ports = catalog.get(node, {}).get(direction, {})
                if socket not in ports:
                    raise ValueError(f"{name}: missing {direction} socket {node}.{socket}")
                return ports[socket]
            for endpoint in albedos:
                if port_type(endpoint, "inputs") != "RGBA":
                    raise ValueError(name + ": albedo input must accept colour")
            for effect in effects:
                kind = port_type(effect, "inputs")
                if "skin_source" in effect:
                    if kind != port_type(effect["skin_source"], "outputs"):
                        raise ValueError(name + ": skin source socket type mismatch")
                elif kind != "VALUE":
                    raise ValueError(name + ": covered_value requires a scalar input")
        painted.update(layers)
    if missing := set(LAYERS) - painted:
        raise ValueError("missing albedo binding for " + ", ".join(sorted(missing)))


def socket_key(spec):
    if not isinstance(spec, dict) or not all(isinstance(spec.get(k), str) and spec[k].strip()
                                            for k in ("node", "socket")):
        raise ValueError("each endpoint requires a measured node name and socket identifier")
    return spec["node"], spec["socket"]
