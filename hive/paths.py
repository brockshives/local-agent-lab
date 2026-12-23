"""Where things are on this PC.

Nothing in the lab has a fixed location. The lab folder is wherever this repository was cloned (the folder
that holds hive\\, noca\\, llama.cpp\\ ...). Model files are in <lab>\\models unless <lab>\\local.json says
otherwise:

    {"models_dir": "E:\\\\models", "blender": "C:\\\\Program Files\\\\Blender Foundation\\\\Blender 5.3\\\\blender.exe"}

setup\\install.ps1 writes local.json. lineups.json holds paths relative to those folders, and resolve() turns
them into full paths for the code that starts servers.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)


def local():
    """<lab>\\local.json as a dict; empty when the file is missing or unreadable."""
    try:
        with open(os.path.join(LAB, "local.json"), encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def models_dir():
    value = local().get("models_dir")
    return os.path.abspath(value) if value else os.path.join(LAB, "models")


def lab_path(value):
    """A path from a config file: kept if it is already a full path, otherwise taken from the lab folder."""
    if not value:
        return ""
    return value if os.path.isabs(value) else os.path.join(LAB, value)


def model_path(value):
    if not value:
        return ""
    return value if os.path.isabs(value) else os.path.join(models_dir(), value)


def resolve(config):
    """lineups.json as loaded -> the same dict with every path made full."""
    config["llama_server"] = lab_path(config.get("llama_server") or os.path.join("llama.cpp", "llama-server.exe"))
    config["blender"] = lab_path(local().get("blender") or config.get("blender") or "")
    for model in config.get("models", {}).values():
        model["file"] = model_path(model.get("file"))
        if model.get("mmproj"):
            model["mmproj"] = model_path(model["mmproj"])
    return config
