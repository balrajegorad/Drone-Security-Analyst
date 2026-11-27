"""Entity memory: remember WHO/WHAT we have seen across frames.

A VLM describes each frame in isolation ("a blue Ford F150 at the gate"). To answer
"did the same blue truck come back?" or "how long has this person been standing
there?" we need identity across frames. The EntityTracker links observations to
persistent entities using the attributes the VLM already extracts (category,
subtype, colour, make, model) - cheap, deterministic and explainable, with no
extra model calls.

Matching rules (see `EntityTracker._best_match`):
  * different category (person / vehicle / ...)  -> never the same entity
  * any KNOWN attribute that disagrees           -> never the same entity
  * otherwise: more agreeing attributes wins; ties go to the most recently seen
  * if nothing agrees (the VLM gave us almost nothing) we only link to an entity
    seen at the same place a moment ago, so sparse output can't merge strangers.

Visits: an entity "comes back" (a new visit) when it re-appears after having
visibly DEPARTED, when it is explicitly seen ARRIVING after a long absence, or after
an absence longer than a per-category gap (people 15 min, vehicles 12 h). A vehicle
that merely stays parked is NOT counted again - so "entered twice today" means
twice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from app.schemas.event import ObjectObservation

PERSON_WORDS = ("person", "people", "man", "woman", "pedestrian", "individual",
                "human", "guard", "intruder", "child")
VEHICLE_WORDS = ("vehicle", "car", "truck", "pickup", "van", "suv", "sedan",
                 "motorcycle", "bike", "bus", "lorry", "jeep", "hatchback")
ANIMAL_WORDS = ("animal", "dog", "cat", "cow", "bird", "deer", "monkey")

# Collapse VLM wording into a handful of comparable subtypes.
_SUBTYPE_MAP = {
    "pickup truck": "truck", "pickup": "truck", "truck": "truck", "lorry": "truck",
    "sedan": "car", "hatchback": "car", "car": "car",
    "suv": "suv", "jeep": "suv",
    "van": "van", "minivan": "van",
    "motorcycle": "motorcycle", "bike": "motorcycle", "motorbike": "motorcycle",
    "bus": "bus",
}

DEPARTURE_WORDS = ("leaving", "left", "exiting", "exited", "departing", "departed",
                   "driving out", "drove out", "driving away", "drove away")
ARRIVAL_WORDS = ("entering", "entered", "arriving", "arrived", "driving in",
                 "drove in", "pulling in", "pulled in", "coming in")
MOVING_WORDS = ("walking", "running", "driving", "passing", "jogging", "cycling",
                "riding", "moving", "entering", "leaving", "exiting")


def _norm(value) -> str:
    return str(value).strip().lower() if value else ""


def _tokens(text: str) -> set[str]:
    """Lower-case word tokens, with a naive plural stripped ('trucks' -> 'truck')."""
    words = re.findall(r"[a-z0-9]+", _norm(text))
    return set(words) | {w[:-1] for w in words if len(w) > 3 and w.endswith("s")}


def canonical_category(object_type: str) -> str:
    """person | vehicle | animal | other  (whole-word match: 'german' != 'man')."""
    tokens = _tokens(object_type)
    if tokens & {"station", "building", "roof", "fence", "gate", "barrier", "sign", "zone", "marking"}:
        return "other"
    # Animals first so 'guard dog' is an animal, not a person.
    if tokens & set(ANIMAL_WORDS):
        return "animal"
    if tokens & set(PERSON_WORDS):
        return "person"
    if tokens & set(VEHICLE_WORDS):
        return "vehicle"
    return "other"


def canonical_subtype(object_type: str) -> str:
    """truck / car / suv / van / ... or '' when the VLM only said 'vehicle'."""
    text = _norm(object_type)
    for key in sorted(_SUBTYPE_MAP, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}s?\b", text):
            return _SUBTYPE_MAP[key]
    return ""


def is_departure(activity: str) -> bool:
    text = _norm(activity)
    return any(word in text for word in DEPARTURE_WORDS)


def is_arrival(activity: str) -> bool:
    text = _norm(activity)
    return any(word in text for word in ARRIVAL_WORDS)


def is_moving(activity: str) -> bool:
    text = _norm(activity)
    return any(word in text for word in MOVING_WORDS)


@dataclass
class Entity:
    uid: str
    category: str
    subtype: str = ""
    color: str = ""
    make: str = ""
    model: str = ""
    detail: str = ""  # free text such as "hoodie", "carrying a flashlight"
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    last_location: str = ""
    visit_count: int = 0
    departed: bool = False
    locations: list[str] = field(default_factory=list)
    sightings: int = 0
    missed_frames: int = 0
    presence_episodes: int = 1
    temporarily_absent: bool = False
    # When/where each visit started: [{"at": datetime, "location": str}, ...]
    visits: list[dict] = field(default_factory=list)

    @property
    def label(self) -> str:
        """Readable name: 'Blue Ford F150', 'White van', 'Person (dark hoodie)'."""
        if self.category == "person":
            descriptor = " ".join(p for p in (self.color, self.detail) if p).strip()
            return f"Person ({descriptor})" if descriptor else "Person"
        if self.make or self.model:
            return " ".join(p for p in (self.color, self.make, self.model) if p).title()
        base = " ".join(p for p in (self.color, self.subtype or self.category) if p)
        return base.capitalize()


@dataclass
class Sighting:
    """Result of linking one observation to an entity."""

    entity: Entity
    observation: ObjectObservation
    is_new_entity: bool
    is_new_visit: bool
    previous_location: str
    moved: bool  # entity is now at a different location than last time


class EntityTracker:
    def __init__(
        self,
        visit_gap_person: timedelta = timedelta(minutes=15),
        # A vehicle seen parked is assumed to still be there (the drone only
        # patrols now and then), so a short gap proves nothing. But after this long
        # unseen we assume it left and came back.
        visit_gap_vehicle: Optional[timedelta] = timedelta(hours=12),
        # An explicit arrival ("driving in") after at least this long unseen is a
        # new visit even if we never observed the previous departure.
        arrival_gap: timedelta = timedelta(minutes=10),
    ):
        self.visit_gap_person = visit_gap_person
        self.visit_gap_vehicle = visit_gap_vehicle
        self.arrival_gap = arrival_gap
        self.entities: dict[str, Entity] = {}
        self._counter: dict[str, int] = {}
        self._frame_seen: set[str] = set()
        self._continuous = False
        self._in_frame = False
        self._previous_frame = None

    def begin_frame(self, timestamp, continuous=False):
        self._in_frame = True
        self._frame_seen.clear()
        self._continuous = continuous
        if self._previous_frame is not None and timestamp - self._previous_frame > timedelta(seconds=10):
            for entity in self.entities.values():
                entity.missed_frames = 0
        self._previous_frame = timestamp

    def end_frame(self):
        self._in_frame = False
        if self._continuous:
            for entity in self.entities.values():
                if entity.uid not in self._frame_seen:
                    entity.missed_frames += 1
                    if entity.missed_frames >= 3:
                        entity.temporarily_absent = True

    # ------------------------------------------------------------------ public

    def observe(
        self,
        observation: ObjectObservation,
        timestamp: datetime,
        location: str,
    ) -> Sighting:
        attrs = observation.attributes or {}
        category = canonical_category(observation.object_type)
        subtype = canonical_subtype(observation.object_type)
        signature = {
            "subtype": subtype,
            "color": _norm(attrs.get("color")),
            "make": _norm(attrs.get("make")),
            "model": _norm(attrs.get("model")),
        }
        if category == "person":
            # Compare the primary clothing color, not the entire prose phrase.
            colors = re.findall(r"\b(?:orange|red|blue|green|yellow|black|white|gray|grey|brown|purple|pink)\b", signature["color"])
            if colors:
                signature["color"] = colors[0].replace("grey", "gray")
        activity = _norm(attrs.get("activity"))

        entity = self._best_match(category, signature, timestamp, location)
        is_new_entity = entity is None

        if entity is None:
            entity = self._create(category, signature, attrs, timestamp)
        else:
            self._enrich(entity, signature, attrs)

        if entity.temporarily_absent:
            entity.presence_episodes += 1
            entity.temporarily_absent = False
        entity.missed_frames = 0
        self._frame_seen.add(entity.uid)
        previous_location = entity.last_location
        moved = bool(previous_location) and previous_location != location

        # Visit accounting.
        gap = (
            self.visit_gap_person if category == "person" else self.visit_gap_vehicle
        )
        absent_too_long = (
            gap is not None
            and entity.last_seen is not None
            and (timestamp - entity.last_seen) > gap
        )
        arriving = (
            is_arrival(activity)
            and entity.last_seen is not None
            and (timestamp - entity.last_seen) > self.arrival_gap
        )
        is_new_visit = is_new_entity or (entity.departed and not is_departure(activity)) or absent_too_long or arriving
        if is_new_visit:
            entity.visit_count += 1
            entity.departed = False
            entity.visits.append({"at": timestamp, "location": location})

        # Update state *after* the decisions above.
        entity.last_seen = timestamp
        entity.last_location = location
        entity.sightings += 1
        if location not in entity.locations:
            entity.locations.append(location)
        if is_departure(activity):
            entity.departed = True

        return Sighting(
            entity=entity,
            observation=observation,
            is_new_entity=is_new_entity,
            is_new_visit=is_new_visit,
            previous_location=previous_location,
            moved=moved,
        )

    # ----------------------------------------------------------------- private

    def _create(self, category, signature, attrs, timestamp) -> Entity:
        self._counter[category] = self._counter.get(category, 0) + 1
        prefix = {"person": "person", "vehicle": "vehicle", "animal": "animal"}.get(
            category, "object"
        )
        entity = Entity(
            uid=f"{prefix}-{self._counter[category]}",
            category=category,
            subtype=signature["subtype"],
            color=signature["color"],
            make=signature["make"],
            model=signature["model"],
            detail=_norm(attrs.get("other_details")),
            first_seen=timestamp,
        )
        self.entities[entity.uid] = entity
        return entity

    @staticmethod
    def _enrich(entity: Entity, signature: dict, attrs: dict) -> None:
        """Fill gaps (never overwrite) when a later frame sees more detail."""
        for key in ("subtype", "color", "make", "model"):
            if not getattr(entity, key) and signature[key]:
                setattr(entity, key, signature[key])
        if not entity.detail and attrs.get("other_details"):
            entity.detail = _norm(attrs.get("other_details"))

    def _best_match(self, category, signature, timestamp, location) -> Optional[Entity]:
        best: Optional[Entity] = None
        best_key = None
        for entity in self.entities.values():
            if entity.category != category or (self._in_frame and entity.uid in self._frame_seen):
                continue

            agree = 0
            conflict = False
            for key in ("subtype", "color", "make", "model"):
                mine, theirs = getattr(entity, key), signature[key]
                if mine and theirs:
                    if mine == theirs:
                        agree += 1
                    else:
                        conflict = True
                        break
            if conflict:
                continue

            if agree == 0:
                # Nothing in common to compare: only link if clearly the same
                # thing (same place, seen moments ago).
                recent = (
                    entity.last_seen is not None
                    and (timestamp - entity.last_seen) <= timedelta(minutes=2)
                )
                if not (entity.last_location == location and recent):
                    continue

            key = (agree, entity.last_seen or datetime.min)
            if best_key is None or key > best_key:
                best, best_key = entity, key
        return best
