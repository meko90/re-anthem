"""Sistema di mod / patch server-side di Re-Anthem.

Tutti i dati che il server invia al client (configurazione del gioco, tabelle
di loot, bilanciamento, meteo, ricompense, testi live, config Blaze...) sono
file JSON a strati:

    data/<percorso>.json                    <- base
    data/mods/<mod1>/<percorso>.json        <- sovrascrive la base
    data/mods/<mod2>/<percorso>.json        <- sovrascrive mod1
    ...

L'ordine dei mod e' `mods` in config.json. Gli oggetti JSON vengono fusi in
profondita'; liste e valori semplici vengono sostituiti. Una "patch" di
Re-Anthem e' quindi una cartella di mod con un `mod.json` (nome, versione):
si distribuisce senza alcun file di EA. Vedi docs/MODDING.md.
"""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

log = logging.getLogger("mods")

DATA_DIR = Path("data")
MODS_DIR = DATA_DIR / "mods"


def deep_merge(base, overlay):
    if isinstance(base, dict) and isinstance(overlay, dict):
        out = dict(base)
        for k, v in overlay.items():
            out[k] = deep_merge(base[k], v) if k in base else copy.deepcopy(v)
        return out
    return copy.deepcopy(overlay)


def _safe_rel(relpath: str) -> Path:
    p = Path(relpath)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError(f"percorso non valido: {relpath}")
    return p


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        log.error("file JSON non leggibile %s: %s", path, e)
        return None


def mod_overlay(cfg, relpath: str, mods_dir: Path | None = None) -> dict:
    """Fonde solo i contributi dei mod attivi (senza la base)."""
    rel = _safe_rel(relpath)
    result: dict = {}
    for name in getattr(cfg, "mods", []) or []:
        f = (mods_dir or MODS_DIR) / name / rel
        if f.exists():
            data = _read(f)
            if isinstance(data, dict):
                result = deep_merge(result, data)
    return result


def load_layered(cfg, relpath: str, default=None, data_dir: Path | None = None,
                 mods_dir: Path | None = None):
    """Base data/<relpath> + tutti i mod attivi, in ordine."""
    rel = _safe_rel(relpath)
    base_file = (data_dir or DATA_DIR) / rel
    value = _read(base_file) if base_file.exists() else None
    if value is None:
        value = copy.deepcopy(default) if default is not None else {}
    for name in getattr(cfg, "mods", []) or []:
        f = (mods_dir or MODS_DIR) / name / rel
        if f.exists():
            data = _read(f)
            if data is not None:
                value = deep_merge(value, data)
    return value


def list_mods(cfg, mods_dir: Path | None = None) -> list[dict]:
    d = mods_dir or MODS_DIR
    active = list(getattr(cfg, "mods", []) or [])
    out = []
    if d.exists():
        for m in sorted(p for p in d.iterdir() if p.is_dir()):
            meta = _read(m / "mod.json") if (m / "mod.json").exists() else {}
            out.append({
                "folder": m.name,
                "name": (meta or {}).get("name", m.name),
                "version": (meta or {}).get("version", "0.0.0"),
                "description": (meta or {}).get("description", ""),
                "active": m.name in active,
                "order": active.index(m.name) if m.name in active else None,
            })
    return out
