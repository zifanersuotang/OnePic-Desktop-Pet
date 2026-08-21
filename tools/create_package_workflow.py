"""Create the minimal approval state needed by a packaged desktop pet.

The shareable build does not need source paths, source hashes, review files, or
customer originals.  This tool preserves only the approval fields consumed by
the runtime gate.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from onepic_desktop_pet.workflow import (
    character_is_approved,
    interaction_is_approved,
    load_workflow,
    walk_is_approved,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    state = load_workflow(args.source.resolve())
    if not character_is_approved(state):
        raise RuntimeError("Character approval gate has not passed")
    if not (walk_is_approved(state) or interaction_is_approved(state)):
        raise RuntimeError("Motion or interaction approval gate has not passed")

    character = state["character"]
    packaged = {
        "version": 2,
        "pet_id": state.get("pet_id"),
        "character": {
            "status": "approved",
            "user_confirmed": True,
            "candidate_sha256": character["candidate_sha256"],
            "approved_candidate_sha256": character[
                "approved_candidate_sha256"
            ],
        },
    }
    if interaction_is_approved(state):
        interaction = state["interaction"]
        packaged["interaction"] = {
            "status": "approved",
            "user_confirmed": True,
            "mode": interaction["mode"],
            "preview_sha256": interaction["preview_sha256"],
            "approved_asset_sha256": interaction["approved_asset_sha256"],
        }
    elif walk_is_approved(state):
        walk = state["walk"]
        asset_hash = walk.get("asset_sha256") or walk["preview_sha256"]
        packaged["walk"] = {
            "status": "approved",
            "user_confirmed": True,
            "asset_sha256": asset_hash,
            "approved_asset_sha256": asset_hash,
        }

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(packaged, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
