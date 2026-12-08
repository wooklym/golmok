"""QA19: import the soundscape recordings and put the sound spots in the open level.

    import golmok.soundscape as s; s.run()

Config/Golmok/soundscape.json is the source (golmok.soundscape_pure).  The spots are AGolmokSoundSpot actors
tagged GolmokSoundSpot; run() removes the old ones first, so it can be run again after the street was rebuilt.
"""

import os

import unreal

from . import soundscape_pure as pure

TAG = "GolmokSoundSpot"
FOLDER = "Sound/Spots"
WHERE = {"both": "BOTH", "outdoor": "OUTDOOR", "interior": "INTERIOR"}


def import_sounds(data):
    """Imports every recording that is not an asset yet (all looping).  Returns {asset id: SoundWave}."""
    out = {}
    tasks = []
    for item in data["assets"].values():
        path = item["asset"].split(".")[0]
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            continue
        source = os.path.join(pure.ROOT, *item["source"].split("/"))
        if not os.path.isfile(source):
            unreal.log_warning(f"soundscape: {source} missing")
            continue
        task = unreal.AssetImportTask()
        task.set_editor_property("filename", source)
        task.set_editor_property("destination_path", path.rsplit("/", 1)[0])
        task.set_editor_property("destination_name", path.rsplit("/", 1)[1])
        task.set_editor_property("automated", True)
        task.set_editor_property("replace_existing", True)
        task.set_editor_property("save", False)
        tasks.append(task)
    if tasks:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    for key, item in data["assets"].items():
        path = item["asset"].split(".")[0]
        sound = (
            unreal.EditorAssetLibrary.load_asset(path)
            if unreal.EditorAssetLibrary.does_asset_exist(path)
            else None
        )
        if not isinstance(sound, unreal.SoundWave):
            unreal.log_warning(f"soundscape: no SoundWave for {key}")
            continue
        if not sound.get_editor_property("looping"):
            sound.set_editor_property("looping", True)
            unreal.EditorAssetLibrary.save_loaded_asset(sound, only_if_is_dirty=False)
        out[key] = sound
    return out


def run():
    """Returns the number of sound spots in the level."""
    data = pure.load()
    sounds = import_sounds(data)
    with open(os.path.join(pure.ROOT, "ATTRIBUTION.md"), "w", encoding="utf-8") as f:
        f.write(pure.attribution(data))
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    labels = []
    for actor in eas.get_all_level_actors():
        if any(str(t) == TAG for t in actor.get_editor_property("tags")):
            eas.destroy_actor(actor)
            continue
        p = actor.get_actor_location()
        labels.append((actor.get_actor_label(), p.x, p.y, p.z))
    cls = unreal.load_class(None, "/Script/Golmok.GolmokSoundSpot")
    if cls is None:
        unreal.log_warning("soundscape: AGolmokSoundSpot missing (build the game module first)")
        return 0
    count = 0
    for kind, x, y, z in pure.plan(data, labels):
        spot = data["spots"][kind]
        if spot["asset"] not in sounds:
            continue
        actor = eas.spawn_actor_from_class(cls, unreal.Vector(x, y, z), unreal.Rotator(0.0, 0.0, 0.0))
        actor.set_actor_label(f"SoundSpot_{kind}_{count:02d}")
        actor.set_folder_path(FOLDER)
        actor.set_editor_property("tags", [unreal.Name(TAG)])
        actor.set_editor_property("kind", unreal.Name(kind))
        actor.set_editor_property("sound", sounds[spot["asset"]])
        actor.set_editor_property("gain", spot["gain"])
        actor.set_editor_property("inner_cm", spot["inner_cm"])
        actor.set_editor_property("outer_cm", spot["outer_cm"])
        actor.set_editor_property("where", getattr(unreal.GolmokSpotWhere, WHERE[spot["where"]]))
        actor.set_editor_property("presets", [unreal.Name(p) for p in spot["presets"]])
        count += 1
    unreal.log(f"soundscape: {len(sounds)} recordings, {count} sound spots")
    return count
