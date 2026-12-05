"""Re-Anthem - strumento per le patch (mod pack server-side).

  python tools/patch.py nuova  <cartella> --nome "Nome" [--versione 0.1.0]
  python tools/patch.py crea   <cartella>        -> dist/<cartella>-<versione>.zip
  python tools/patch.py verifica <file.zip>
  python tools/patch.py installa <file.zip> [--attiva]

Uno zip di patch contiene:
  <cartella>/mod.json      nome, versione, descrizione, re_anthem_min
  <cartella>/...           file JSON del mod
  MANIFEST.json            elenco file con SHA-256 + hash complessivo

Regole di sicurezza (verificate sia in creazione sia in installazione):
  - solo file .json (niente eseguibili, script o file del gioco)
  - ogni JSON deve essere valido
  - nessun percorso assoluto o con ".."
  - dimensione massima per file e totale
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reanthem import __version__ as REANTHEM_VERSION  # noqa: E402

MODS = ROOT / "data" / "mods"
DIST = ROOT / "dist"
MAX_FILE = 20 * 1024 * 1024
MAX_TOTAL = 200 * 1024 * 1024
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


class PatchError(Exception):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_rel(rel: str) -> None:
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or rel.startswith(("/", "\\")):
        raise PatchError(f"percorso non ammesso: {rel}")
    if p.suffix.lower() != ".json":
        raise PatchError(f"solo file .json ammessi: {rel}")


def _validate_meta(meta: dict, folder: str) -> None:
    for key in ("name", "version"):
        if key not in meta:
            raise PatchError(f"mod.json di {folder}: manca '{key}'")
    if not VERSION_RE.match(str(meta["version"])):
        raise PatchError(f"versione non valida '{meta['version']}' (formato: 1.2.3)")


# --------------------------------------------------------------------------- #
def cmd_new(folder: str, name: str, version: str, mods_dir: Path = MODS) -> Path:
    if not NAME_RE.match(folder):
        raise PatchError("nome cartella: solo minuscole, cifre, . _ - (max 64)")
    d = mods_dir / folder
    if d.exists():
        raise PatchError(f"esiste gia': {d}")
    d.mkdir(parents=True)
    (d / "mod.json").write_text(json.dumps({
        "name": name, "version": version, "description": "",
        "re_anthem_min": REANTHEM_VERSION,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    (d / "gameconfig").mkdir()
    return d


def build(folder: str, mods_dir: Path = MODS, dist: Path = DIST) -> Path:
    src = mods_dir / folder
    if not (src / "mod.json").exists():
        raise PatchError(f"{src} non e' un mod (manca mod.json)")
    meta = json.loads((src / "mod.json").read_text(encoding="utf-8"))
    _validate_meta(meta, folder)

    files, total = {}, 0
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = f.relative_to(src).as_posix()
        _check_rel(rel)
        data = f.read_bytes()
        if len(data) > MAX_FILE:
            raise PatchError(f"file troppo grande: {rel}")
        try:
            json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise PatchError(f"JSON non valido in {rel}: {e}") from None
        total += len(data)
        files[rel] = (data, _sha256(data))
    if total > MAX_TOTAL:
        raise PatchError("patch troppo grande")

    manifest = {
        "format": 1,
        "folder": folder,
        "name": meta["name"],
        "version": meta["version"],
        "re_anthem_min": meta.get("re_anthem_min", "0.0.0"),
        "files": {rel: sha for rel, (_, sha) in files.items()},
    }
    manifest["digest"] = _sha256(json.dumps(manifest["files"], sort_keys=True).encode())

    dist.mkdir(parents=True, exist_ok=True)
    out = dist / f"{folder}-{meta['version']}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("MANIFEST.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        for rel, (data, _) in files.items():
            z.writestr(f"{folder}/{rel}", data)
    return out


def verify(zip_path: Path) -> dict:
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        if "MANIFEST.json" not in names:
            raise PatchError("MANIFEST.json mancante")
        manifest = json.loads(z.read("MANIFEST.json"))
        folder = manifest.get("folder", "")
        if not NAME_RE.match(folder):
            raise PatchError("nome cartella non valido nel manifest")
        expected = manifest.get("files", {})
        if _sha256(json.dumps(expected, sort_keys=True).encode()) != manifest.get("digest"):
            raise PatchError("digest del manifest non corrisponde")
        listed = {f"{folder}/{rel}" for rel in expected} | {"MANIFEST.json"}
        extra = set(names) - listed - {n for n in names if n.endswith("/")}
        if extra:
            raise PatchError(f"file non dichiarati nel manifest: {sorted(extra)}")
        total = 0
        for rel, sha in expected.items():
            _check_rel(rel)
            info = z.getinfo(f"{folder}/{rel}")
            if info.file_size > MAX_FILE:
                raise PatchError(f"file troppo grande: {rel}")
            total += info.file_size
            data = z.read(info)
            if _sha256(data) != sha:
                raise PatchError(f"checksum errato: {rel}")
            json.loads(data.decode("utf-8"))
        if total > MAX_TOTAL:
            raise PatchError("patch troppo grande")
        if "mod.json" not in expected:
            raise PatchError("mod.json mancante")
        _validate_meta(json.loads(z.read(f"{folder}/mod.json")), folder)
    return manifest


def install(zip_path: Path, activate: bool = False, mods_dir: Path = MODS,
            config_path: Path = ROOT / "config.json") -> Path:
    manifest = verify(zip_path)
    folder = manifest["folder"]
    dest = mods_dir / folder
    tmp = mods_dir / f".{folder}.tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        for rel in manifest["files"]:
            target = tmp / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(f"{folder}/{rel}"))
    if dest.exists():
        shutil.rmtree(dest)            # aggiornamento: sostituisce la versione precedente
    tmp.rename(dest)

    if activate:
        cfg = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        mods = cfg.get("mods", [])
        if folder not in mods:
            mods.append(folder)
        cfg["mods"] = mods
        config_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description="Re-Anthem - patch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("nuova"); n.add_argument("cartella"); n.add_argument("--nome", required=True)
    n.add_argument("--versione", default="0.1.0")
    c = sub.add_parser("crea"); c.add_argument("cartella")
    v = sub.add_parser("verifica"); v.add_argument("zip")
    i = sub.add_parser("installa"); i.add_argument("zip"); i.add_argument("--attiva", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "nuova":
            print(f"Creato {cmd_new(a.cartella, a.nome, a.versione)}")
        elif a.cmd == "crea":
            print(f"Patch creata: {build(a.cartella)}")
        elif a.cmd == "verifica":
            m = verify(Path(a.zip))
            print(f"OK: {m['name']} {m['version']} ({len(m['files'])} file)")
        else:
            print(f"Installata in {install(Path(a.zip), a.attiva)}"
                  + (" e attivata (riavvia il server o attivala dal pannello)" if a.attiva else ""))
    except (PatchError, zipfile.BadZipFile, OSError) as e:
        sys.exit(f"ERRORE: {e}")


if __name__ == "__main__":
    main()
