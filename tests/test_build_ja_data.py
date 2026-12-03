from scripts.build_ja_data import copy_tree


def test_copy_tree_keeps_existing_files_readable_during_refresh(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "place.yaml").write_text("country: 英國\n", encoding="utf-8")
    target = tmp_path / "target"
    target.mkdir()
    existing = target / "place.yaml"
    existing.write_text("country: previous\n", encoding="utf-8")
    stale = target / "removed.yaml"
    stale.touch()

    def localize(document, relative):
        assert existing.read_text(encoding="utf-8") == "country: previous\n"
        document["country"] = "イギリス"
        return 1

    assert copy_tree(source, target, localize) == (1, 1)
    assert existing.read_text(encoding="utf-8") == "country: イギリス\n"
    assert not stale.exists()
