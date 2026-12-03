"""Generate the Japanese subsite's data from the main data files.

The works database is translated by pelican-tabular itself (see
TABULAR_TRANSLATED below). What is left here are the data files whose `title`
is sometimes a `{text, href}` link, which the plugin refuses to translate:
they still carry the Japanese title in `title_native`, and the Japanese
subsite wants it first, so this writes a parallel tree where `title` is that
title when there is one and the Taiwanese Mandarin title otherwise.

The place tree is here for the same reason. Its note fields carry their own
`translations.ja` block, which pelican-osm projects per component language
(`OSM_TRANSLATIONS`), but country / city / district / venue names are
`place_list` grouping keys and the plugin refuses to translate those, so they
are still swapped here along with numbered screen labels.

`pelicanconf.py` points the subsite at these trees with `TABULAR_DATA_ROOT`
and `OSM_PLACES_ROOT`, so the `.md` pages keep the same
`{% table data/... %}` and `{% place_list ... %}` calls in both languages.

The output is generated at build time and is not committed — run it through
any `inv` task that runs Pelican (build/rebuild/regenerate/preview/build_publish/
livereload/reserve), which call it automatically.
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

SOURCE = Path("content/data")
TARGET = Path(".ja-data/data")
PLACES_SOURCE = Path("content/places")
PLACES_TARGET = Path(".ja-data/places")

# Place names as they appear in content/places/**, mapped to how they are
# written in Japanese. Only the values that actually differ are listed; every
# other value in the data (東京, 京都, London, …) is already correct.
PLACE_NAMES = {
    # country
    "臺灣": "台湾",
    "英國": "イギリス",
    "德國": "ドイツ",
    "美國": "アメリカ",
    "菲律賓": "フィリピン",
    # city
    "臺北市": "台北市",
    "臺北": "台北",
    "臺南市": "台南市",
    "臺中市": "台中市",
    "苗栗縣": "苗栗県",
    "廣島": "広島",
    "橫濱": "横浜",
    "靜岡": "静岡",
    "達沃": "ダバオ",
    # district
    "松山區": "松山区",
    "大安區": "大安区",
    "中正區": "中正区",
    "大同區": "大同区",
    "信義區": "信義区",
    "中山區": "中山区",
    "中西區": "中西区",
    "南港區": "南港区",
    "仁愛區": "仁愛区",
    "南區": "南区",
    "北區": "北区",
    "東區": "東区",
    "歸仁區": "帰仁区",
    "新莊區": "新荘区",
    "新莊": "新荘",
    "林口區": "林口区",
    "士林區": "士林区",
    "萬華區": "万華区",
    "萬華": "万華",
    "三義鄉": "三義郷",
}

# Venue names. The first three are the names those places go by in Japanese;
# the rest are the same name in Japanese character forms.
VENUE_NAMES = {
    "橫濱國際平和會議場 國立大廳": "横浜国際平和会議場 国立大ホール",
    "福岡太陽宮": "福岡サンパレス",
    "台北小巨蛋": "台北アリーナ",
    "臺北流行音樂中心 表演廳": "台北流行音楽中心 表演ホール",
    "國家音樂廳": "国家音楽庁",
    "臺灣戲曲中心": "台湾戯曲中心",
    "林口體育館": "林口体育館",
    "大佳河濱公園": "大佳河浜公園",
    "台北南港展覽館一館四樓": "台北南港展覧館 1館4階",
    "台北欣欣秀泰影城": "台北欣欣秀泰シネマ",
    "鴻金寶麻吉影城": "鴻金宝麻吉シネマ",
    "台北西門 in89 豪華影城": "台北西門 in89 豪華シネマ",
}
PLACE_FIELDS = ("country", "city", "district", "state", "region")

# pelican-tabular translates these itself, from the `works` view's
# `translations` setting in scripts/build_story_database.py, which reads each
# record's own `translations:` block. Promoting their titles here as well
# would consume that block before the plugin ever sees it, so they are copied
# verbatim.
TABULAR_TRANSLATED = {Path("story-database.yaml"), "story-ranking"}


def localize(rows: Any) -> tuple[Any, int]:
    """Promote `title_native` into `title`; return the rows and how many moved."""
    if not isinstance(rows, list):
        return rows, 0
    swapped = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        native = row.pop("title_native", None)
        if not native:
            continue
        title = row.get("title")
        if isinstance(title, dict):
            # {text, href}: swap the label, keep the link
            title["text"] = native
        else:
            row["title"] = native
        swapped += 1
    return rows, swapped


def localize_places(node: Any) -> int:
    """Rewrite place names and numbered screen labels in place.

    Return how many values changed. Note fields carry a per-record `translations.ja`
    block that pelican-osm projects itself (`OSM_TRANSLATIONS` in
    `pelicanconf.py`).
    """
    changed = 0
    if isinstance(node, dict):
        for field in PLACE_FIELDS:
            value = node.get(field)
            if isinstance(value, str) and value.strip() in PLACE_NAMES:
                node[field] = PLACE_NAMES[value.strip()]
                changed += 1
        name = node.get("name")
        if isinstance(name, str) and name.strip() in VENUE_NAMES:
            node["name"] = VENUE_NAMES[name.strip()]
            changed += 1
        hall = node.get("hall")
        if isinstance(hall, str) and (match := re.fullmatch(r"([0-9]+) 廳", hall)):
            node["hall"] = f"スクリーン{match[1]}"
            changed += 1
        for value in list(node.values()):
            changed += localize_places(value)
    elif isinstance(node, list):
        for value in node:
            changed += localize_places(value)
    return changed


def remove_leftovers(target: Path, keep: set[Path]) -> None:
    """Delete everything under `target` that is not in `keep`, then empty dirs."""
    for path in sorted(target.rglob("*"), reverse=True):
        if path.is_dir():
            if not any(path.iterdir()):
                path.rmdir()
        elif path not in keep:
            path.unlink()


def copy_tree(source: Path, target: Path, transform) -> tuple[int, int]:
    """Render `source`, then sync the generated files into `target`.

    `transform(document, relative_path)` runs over each YAML document and
    returns how many values it changed. Existing files remain readable during
    rendering and each changed file is published atomically.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    files = touched = 0
    with tempfile.TemporaryDirectory(dir=target.parent) as staging_dir:
        staging = Path(staging_dir)
        written: set[Path] = set()
        for source_path in sorted(source.rglob("*")):
            if source_path.is_dir():
                continue
            relative = source_path.relative_to(source)
            staged_path = staging / relative
            staged_path.parent.mkdir(parents=True, exist_ok=True)
            written.add(target / relative)
            if source_path.suffix.lower() not in (".yaml", ".yml"):
                staged_path.write_bytes(source_path.read_bytes())
                continue
            document = yaml.safe_load(source_path.read_text(encoding="utf-8"))
            touched += transform(document, relative)
            staged_path.write_text(
                yaml.safe_dump(
                    document, allow_unicode=True, sort_keys=False, width=10**6
                ),
                encoding="utf-8",
            )
            files += 1

        # Clear obsolete paths before publishing so files can become directories
        # and vice versa.
        remove_leftovers(target, written)
        target.mkdir(exist_ok=True)
        for target_path in sorted(written):
            staged_path = staging / target_path.relative_to(target)
            if (
                target_path.is_file()
                and target_path.read_bytes() == staged_path.read_bytes()
            ):
                continue
            target_path.parent.mkdir(parents=True, exist_ok=True)
            staged_path.replace(target_path)

    return files, touched


def main() -> int:
    if not SOURCE.is_dir() or not PLACES_SOURCE.is_dir():
        print(f"{SOURCE} or {PLACES_SOURCE} not found", file=sys.stderr)
        return 1

    def promote_titles(document: Any, relative: Path) -> int:
        if relative in TABULAR_TRANSLATED or relative.parts[0] in TABULAR_TRANSLATED:
            return 0
        _, swapped = localize(document)
        return swapped

    def rename_places(document: Any, relative: Path) -> int:
        return localize_places(document)

    data_files, swapped = copy_tree(SOURCE, TARGET, promote_titles)
    place_files, localized = copy_tree(PLACES_SOURCE, PLACES_TARGET, rename_places)

    print(
        f"ja data: {data_files} data files ({swapped} native titles promoted), "
        f"{place_files} place files ({localized} place values localized)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
