"""Opt-in fixed-camera zones; VLM coordinates are estimates, not verified positions."""
import json
import math
import os


def valid_box(box):
    return (isinstance(box, (list, tuple)) and len(box) == 4
            and all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1000 for v in box)
            and box[0] < box[2] and box[1] < box[3])


def load_zones():
    path = os.getenv('PROPERTY_ZONES_FILE')
    if not path:
        return []
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError('Zone map must be a list')
    names = set()
    for z in data:
        if (not isinstance(z, dict) or not isinstance(z.get('name'), str)
                or not z['name'].strip() or z['name'] in names
                or not valid_box(z.get('box')) or type(z.get('restricted')) is not bool):
            raise ValueError('Invalid or duplicate property zone')
        names.add(z['name'])
    return data


def locate(box, zones):
    if not valid_box(box):
        return None
    x, y = (box[0]+box[2])/2, (box[1]+box[3])/2
    matches = [z for z in zones if z['box'][0] < x < z['box'][2] and z['box'][1] < y < z['box'][3]]
    return matches[0] if len(matches) == 1 else None


def annotate(attributes, zones):
    attrs = dict(attributes)
    zone = locate(attrs.get('bbox_2d'), zones)
    attrs['object_zone'] = zone['name'] if zone else 'Unknown'
    attrs['zone_restricted'] = bool(zone and zone['restricted'])
    attrs['zone_source'] = 'vlm_bbox_estimate' if zone else 'unknown'
    return attrs
