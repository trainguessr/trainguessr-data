from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import pytest


GEN = Path(__file__).parents[1] / "gen"
sys.path.insert(0, str(GEN))
MODULE = GEN / "countries" / "italy" / "sta.py"
SPEC = importlib.util.spec_from_file_location("italy_sta_generator", MODULE)
sta = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(sta)


def test_station_code_page_extracts_both_pairs():
    raw = b"""
    <table>
      <tr><th>Station</th><th>Code</th><th>Station</th><th>Code</th></tr>
      <tr><td>Malles/Mals</td><td>54</td><td>Naturno/Naturns</td><td>43</td></tr>
    </table>
    """
    assert sta.parse_station_code_page(raw) == [
        {"name": "Malles/Mals", "ticket_code": "54"},
        {"name": "Naturno/Naturns", "ticket_code": "43"},
    ]


def test_stopfinder_preserves_provider_owned_id_and_coordinates():
    raw = b"""<?xml version="1.0"?>
    <itdRequest>
      <odvNameElem stateless="100123" objectName="Malles/Mals"
                   x="10.54123" y="46.68876"/>
    </itdRequest>"""
    assert sta.parse_stopfinder(raw) == [{
        "id": "100123",
        "name": "Malles/Mals",
        "x": "10.54123",
        "y": "46.68876",
    }]


def test_catalogue_aliases_strip_country_and_split_bilingual_names():
    assert sta._aliases("Naturno/Naturns") == ["Naturno", "Naturns"]
    assert sta._aliases("Abfaltersbach (Austria)") == ["Abfaltersbach"]


def test_resolver_accepts_exact_sta_railway_label_not_generic_station_text():
    candidates = [
        {"id": "bus", "name": "Naturno, Via Stazione"},
        {"id": "rail", "name": "Stazione di Naturno"},
    ]
    match, reason = sta._resolve_candidates("Naturno/Naturns", candidates)
    assert match["id"] == "rail"
    assert reason == "exact_railway_label"


def test_resolver_rejects_fuzzy_and_ambiguous_railway_candidates():
    assert sta._resolve_candidates(
        "Malles/Mals",
        [{"id": "1", "name": "Malles, centro"}],
    )[0] is None
    assert sta._resolve_candidates(
        "Trento/Trient",
        [
            {"id": "1", "name": "Trento, Stazione di Trento"},
            {"id": "2", "name": "Stazione di Trento"},
        ],
    )[0] is None


def test_resolver_accepts_exact_alias_without_station_word():
    match, reason = sta._resolve_candidates(
        "Ponte Adige/Sigmundskron",
        [{"id": "66003067", "name": "Ponte Adige"}],
    )
    assert match["id"] == "66003067"
    assert reason == "exact_alias"


def test_resolver_prefers_railway_label_over_same_named_town_stop():
    # Real 2026-11 StopFinder results: the bare names are other stops.
    match, reason = sta._resolve_candidates(
        "Campo di Trens/Freienfeld",
        [{"id": "66002612", "name": "Freienfeld"},
         {"id": "66001492", "name": "Campo di Trens, Stazione di Campo di Trens"}],
    )
    assert (match["id"], reason) == ("66001492", "exact_railway_label")
    match, reason = sta._resolve_candidates(
        "Chiusa/Klausen",
        [{"id": "66000455", "name": "Chiusa"}, {"id": "66001051", "name": "Stazione di Chiusa"}],
    )
    assert (match["id"], reason) == ("66001051", "exact_railway_label")


def test_resolver_accepts_sta_compound_railway_label_with_exact_first_component():
    match, reason = sta._resolve_candidates(
        "Spondigna/Spondinig",
        [{"id": "66000075", "name": "Stazione di Spondigna - Prato"}],
    )
    assert match["id"] == "66000075"
    assert reason == "exact_railway_label"

    match, reason = sta._resolve_candidates(
        "Sluderno/Schluderns",
        [{"id": "66000047", "name": "Sluderno, Stazione di Sluderno - Glorenza"}],
    )
    assert match["id"] == "66000047"


def test_resolver_does_not_accept_alias_as_arbitrary_station_label_prefix():
    match, _ = sta._resolve_candidates(
        "Plaus",
        [{"id": "x", "name": "Stazione di Plaus Centro"}],
    )
    assert match is None


def test_write_nodes_fails_closed_when_vinschgau_identity_is_incomplete(monkeypatch):
    import pytest
    monkeypatch.setattr(sta, "_read_nodes", lambda path: [])
    with pytest.raises(ValueError, match="The station ID is missing"):
        sta.write_nodes([{
            "id": "66000171", "name": "Naturno, Stazione di Naturno",
            "lat": "46", "lon": "11", "ticket_code": "43",
            "source_name": "Naturno/Naturns",
        }])


def test_write_nodes_fails_closed_when_complete_vinschgau_has_missing_coordinates(monkeypatch):
    import pytest
    monkeypatch.setattr(sta, "_read_nodes", lambda path: [])
    rows = [{
        "id": f"sta-{code}", "name": f"Station {code}",
        "lat": "" if code == "43" else "46", "lon": "11",
        "ticket_code": code, "source_name": f"Station {code}",
    } for code in sorted(sta.VINSCHGAU_STA_TICKET_CODES, key=int)]
    with pytest.raises(ValueError, match="Coordinates are missing"):
        sta.write_nodes(rows)


@pytest.fixture(autouse=True)
def _no_reviewed_extras(monkeypatch):
    # Synthetic node sets lack the real reviewed RFI nodes; tests pass extras explicitly.
    monkeypatch.setattr(sta, "REVIEWED_RFI_NODE_EXTRAS", {})


def _node(node_id, name):
    return {"type": "node", "id": node_id, "lat": 1.0, "lon": 2.0,
            "tags": {"name": name}, "category": "test"}


def test_classification_keeps_only_vinschgau_block_as_sta_nodes():
    rows = [
        {"id":"v","name":"Naturno, Stazione di Naturno","lat":"1","lon":"2","ticket_code":"43","source_name":"Naturno/Naturns"},
        {"id":"r","name":"Trento, Stazione di Trento","lat":"","lon":"","ticket_code":"32","source_name":"Trento/Trient"},
        {"id":"a","name":"Sillian, Stazione di Sillian","lat":"","lon":"","ticket_code":"66","source_name":"Sillian (Austria)"},
    ]
    native, mapped, unmapped = sta.classify_rows(
        rows, [_node(2912, "Trient - Trento")], [_node(8100142, "Sillian")])
    assert [x["id"] for x in native] == ["v"]
    assert [(x["id"], p, n["id"]) for x,p,n in mapped] == [
        ("r","rfi",2912), ("a","oebb",8100142)]
    assert unmapped == []


def test_reviewed_spelling_variant_maps_by_exact_rfi_id_only():
    row = {"id":"66000679","name":"Stazione di Magrè - Cortaccia","lat":"","lon":"","ticket_code":"02",
           "source_name":"Magrè-Cortaccia/Magreid-Kurtatsch"}
    node = _node(1764381717, "Margreid-Kurtatsch - Magrè-Cortaccia")
    node["tags"]["viaggiatreno_station_id"] = "S02033"
    _, mapped, unmapped = sta.classify_rows([row], [node], [])
    assert [(x["id"], p, n["id"]) for x, p, n in mapped] == [("66000679", "rfi", 1764381717)]
    assert unmapped == []
    with pytest.raises(ValueError):
        sta.classify_rows([row], [_node(1, "Margreid-Kurtatsch - Magrè-Cortaccia")], [])


def test_reviewed_extra_sta_ids_need_one_exact_rfi_node_and_must_be_unlisted():
    node = _node(687, "Bolzano Sud - Bozen Süd")
    node["tags"]["viaggiatreno_station_id"] = "S02226"
    others = [_node(n, "x") for n in (2212, 1694)]
    others[0]["tags"]["viaggiatreno_station_id"] = "S02225"
    others[1]["tags"]["viaggiatreno_station_id"] = "S02217"
    extras = {"66002210": ("S02226", "Bolzano Sud - Fiera")}
    mapped = sta.reviewed_extra_mappings([], [node, *others], extras)
    assert ("66002210", 687) in [(row["id"], target["id"]) for row, _, target in mapped]
    with pytest.raises(ValueError, match="now listed"):
        sta.reviewed_extra_mappings([{"id": "66002210"}], [node, *others], extras)


def test_crosswalk_requires_unique_exact_complete_alias_set():
    row = {"source_name":"Bolzano/Bozen"}
    assert sta._unique_existing_node(row, [_node(685,"Bozen - Bolzano")])["id"] == 685
    assert sta._unique_existing_node(row, [_node(687,"Bolzano Sud - Bozen Süd")]) is None
    assert sta._unique_existing_node(row, [_node(1,"Bozen - Bolzano"),_node(2,"Bolzano - Bozen")]) is None


def test_augmentation_adds_sta_identity_without_replacing_native_id():
    nodes=[_node(2912,"Trient - Trento")]
    row={"id":"66000662","name":"Trento, Stazione di Trento"}
    out=sta._augment_nodes(nodes,[(row,"rfi",nodes[0])],"rfi")
    assert out[0]["id"] == 2912
    assert out[0]["tags"]["sta_station_id"] == "66000662"
    assert out[0]["tags"]["sta_station_name"] == "Trento, Stazione di Trento"


def test_resolver_accepts_exact_compound_catalogue_components_from_live_sta():
    cases = [
        ("Monguelfo-Casies/Welsberg-Gsies", "66001922", "Stazione di Monguelfo - Casies"),
        ("Perca-Plan de Corones/Percha-Kronplatz", "66001891", "Stazione di Perca - Plan de Corones"),
        ("Egna-Termeno/Neumarkt-Tramin", "66000696", "Stazione di Egna - Termeno"),
        ("Terlano-Andriano/Terlan-Andrian", "66000454", "Stazione di Terlano - Andriano"),
        ("Lana-Postal/Burgstall", "66002294", "Stazione di Lana - Postal"),
        ("Valdaora-Anterselva/Olang-Antholz", "66001899", "Stazione di Valdaora - Anterselva"),
        ("Magrè-Cortaccia/Magreid-Kurtatsch", "66000679", "Stazione di Magrè - Cortaccia"),
        ("Versciaco-Elmo/Vierschach-Helm", "66002765", "Stazione di Versciaco - Elmo"),
        ("Vipiteno-Val di Vizze /Sterzing-Pfitsch", "66001393", "Stazione di Vipiteno - Val di Vizze"),
    ]
    for source, provider_id, provider_name in cases:
        match, reason = sta._resolve_candidates(
            source, [{"id": provider_id, "name": provider_name, "x": "1", "y": "2"}])
        assert match["id"] == provider_id, source
        assert reason == "exact_railway_label"


def test_resolver_selects_exact_railway_candidate_among_same_place_results():
    match, reason = sta._resolve_candidates(
        "Villa Bassa-Braies/Niederdorf-Prags",
        [
            {"id": "bus", "name": "Villabassa, Piazza Von Kurz"},
            {"id": "rail", "name": "Villabassa, Stazione di Villabassa - Braies"},
        ],
    )
    assert match["id"] == "rail"
    assert reason == "exact_railway_label"


def test_reviewed_sta_exceptions_require_exact_provider_id_and_name():
    cases = [
        ("Mittewald an der Drau (Austria)", "66002976", "Stazione di Mittewald"),
        ("Gries (Austria)", "66007139", "Gries am Brenner, Stazione di Gries a. Br."),
        ("St. Jodok (Austria)", "66007138", "St. Jodok a. Br. Bahnhaltestelle"),
        ("Steinach in Tirol (Austria)", "66000659", "Stazione di Steinach a. Br."),
        ("Matrei (Austria)", "66001375", "Stazione di Matrei a. Br."),
    ]
    for source, provider_id, provider_name in cases:
        match, reason = sta._resolve_candidates(
            source, [{"id": provider_id, "name": provider_name, "x": "1", "y": "2"}])
        assert match["id"] == provider_id
        assert reason == "reviewed_exact_provider_exception"

        match, _ = sta._resolve_candidates(
            source, [{"id": provider_id, "name": provider_name + " changed", "x": "1", "y": "2"}])
        assert match is None


def test_reviewed_exceptions_do_not_guess_bad_or_missing_live_candidates():
    for source, candidates in [
        ("Patsch (Austria)", [{"id":"66000019","name":"Patscheid"}]),
        ("Innsbruck HBF (Austria)", [{"id":"66007175","name":"Hauptbahnhof S+U"}]),
        ("Unterberg-Stefansbrücke (Austria)", []),
        ("Merano-Maia Bassa/Meran-Untermais",
         [{"id":"66000301","name":"Fermata autobus a lunga percorrenza Merano Maia Bassa"}]),
    ]:
        match, _ = sta._resolve_candidates(source, candidates)
        assert match is None


def test_query_aliases_add_railway_search_terms_without_changing_identity_aliases():
    assert sta._aliases("Bolzano/Bozen") == ["Bolzano", "Bozen"]
    queries = sta._query_aliases("Bolzano/Bozen")
    assert queries == ["Bolzano", "Bozen", "Bolzano Stazione", "Bozen Bahnhof"]
    assert sta._catalogue_aliases("Bolzano/Bozen") == {"bolzano", "bozen"}


def test_query_aliases_cover_all_six_bad_live_stopfinder_searches():
    expected = {
        "Bolzano Sud/Bozen Süd": "Bolzano Sud Stazione",
        "Patsch (Austria)": "Patsch Bahnhof",
        "Innsbruck HBF (Austria)": "Innsbruck Hauptbahnhof",
        "Unterberg-Stefansbrücke (Austria)": "Stefansbrücke Bahnhof",
        "Merano-Maia Bassa/Meran-Untermais": "Merano Maia Bassa Stazione",
    }
    for source, query in expected.items():
        assert query in sta._query_aliases(source)


def test_exact_id_coordinate_lookup_uses_native_stop_id(monkeypatch):
    seen = {}
    def fake_download(url, params, **_kwargs):
        seen.update(params)
        return b"<itdRequest/>"
    monkeypatch.setattr(sta, "_download", fake_download)
    monkeypatch.setattr(sta, "parse_stopfinder", lambda raw: [])
    _, rows = sta.stopfinder_by_id("66000171")
    assert seen["type_sf"] == "stopID"
    assert seen["name_sf"] == "66000171"
    assert rows == []


def test_write_nodes_allows_partial_non_vinschgau_augmentation(monkeypatch, tmp_path):
    rfi = [_node(2912, "Trient - Trento")]
    oebb = []
    monkeypatch.setattr(sta, "RFI_NODES", tmp_path / "rfi.json")
    monkeypatch.setattr(sta, "OEBB_NODES", tmp_path / "oebb.json")
    monkeypatch.setattr(sta, "ROOT", tmp_path)
    monkeypatch.setattr(sta, "_read_nodes",
                        lambda path: rfi if path.name == "rfi.json" else oebb)
    written = {}
    monkeypatch.setattr(sta, "publish_nodes",
                        lambda path, rows: written.__setitem__(path.name, rows))

    rows = [{
        "id": f"sta-{code}", "name": f"Station {code}",
        "lat": "46", "lon": "11", "ticket_code": code,
        "source_name": f"Station {code}",
    } for code in sorted(sta.VINSCHGAU_STA_TICKET_CODES, key=int)]
    rows += [
        {"id":"66000662","name":"Trento, Stazione di Trento","lat":"46","lon":"11",
         "ticket_code":"32","source_name":"Trento/Trient"},
        {"id":"unmapped","name":"Some exact STA station","lat":"46","lon":"11",
         "ticket_code":"35","source_name":"No matching RFI/OEBB node"},
    ]
    _, _, _, stats = sta.write_nodes(rows)
    assert stats == {
        "sta_nodes": 17, "rfi_augmented": 1, "oebb_augmented": 0,
        "resolved_but_unmapped": 1,
    }
    assert written["rfi.json"][0]["id"] == 2912
    assert written["rfi.json"][0]["tags"]["sta_station_id"] == "66000662"
    assert len(written["nodes-italy-sta.json"]) == 17


def test_native_sta_nodes_use_official_bilingual_catalogue_name(monkeypatch, tmp_path):
    monkeypatch.setattr(sta, "RFI_NODES", tmp_path / "rfi.json")
    monkeypatch.setattr(sta, "OEBB_NODES", tmp_path / "oebb.json")
    monkeypatch.setattr(sta, "ROOT", tmp_path)
    monkeypatch.setattr(sta, "_read_nodes", lambda path: [])
    written = {}
    monkeypatch.setattr(sta, "publish_nodes",
                        lambda path, rows: written.__setitem__(path.name, rows))
    rows = [{
        "id": f"sta-{code}", "name": f"Localized provider label {code}",
        "lat": "46", "lon": "11", "ticket_code": code,
        "source_name": f"Italiano {code}/Deutsch {code}",
    } for code in sorted(sta.VINSCHGAU_STA_TICKET_CODES, key=int)]
    sta.write_nodes(rows)
    node = written["nodes-italy-sta.json"][0]
    assert "/" in node["tags"]["name"]
    assert node["tags"]["sta_station_name"].startswith("Localized provider label")


def test_sta_default_output_does_not_report_optional_crosswalk_gaps_as_work(monkeypatch, capsys):
    rows = [{"id": "native", "name": "Native", "ticket_code": "43", "source_name": "Naturno/Naturns"}]
    review = [{"reason": "no_unique_exact_stopfinder_match", "source_name": "Innsbruck HBF (Austria)",
               "ticket_code": "33"}]
    modes = []
    monkeypatch.setattr(sta, "crawl", lambda *, verbose=False, use_cache=False: (modes.append((verbose, use_cache)) or (rows, review)))
    monkeypatch.setattr(sta, "write_nodes", lambda rows: (
        sta.ROOT / "nodes/nodes-italy-sta.json", sta.RFI_NODES, sta.OEBB_NODES,
        {"sta_nodes": 17, "rfi_augmented": 29, "oebb_augmented": 10, "resolved_but_unmapped": 12},
    ))
    assert sta.main([]) == 0
    out = capsys.readouterr().out
    assert modes == [(False, False)]
    assert "17 Vinschgau stations with STA IDs" in out
    assert "Innsbruck HBF" not in out
    monkeypatch.setattr(sta, "classify_rows", lambda *args: ([], [], []))
    assert sta.main(["--verbose"]) == 0
    assert modes == [(False, False), (True, False)]
    detail = capsys.readouterr().out
    assert "DETAILS | italy/sta" in detail
    assert "Stations were kept when extra IDs were missing." in detail
    assert "Innsbruck HBF" in detail


def test_sta_augmentation_never_truncates_austrian_nodes(monkeypatch, tmp_path):
    import json
    source_austria = [_node(f"81{i:05d}", f"Austrian {i}") for i in range(30)]
    source_austria.append(_node("8100108", "Innsbruck Hbf"))
    source_rfi = [_node(687, "Bolzano Sud - Bozen Süd")]
    monkeypatch.setattr(sta, "RFI_NODES", tmp_path / "rfi.json")
    monkeypatch.setattr(sta, "OEBB_NODES", tmp_path / "austria.json")
    monkeypatch.setattr(sta, "ROOT", tmp_path)
    monkeypatch.setattr(sta, "_read_nodes", lambda path: (
        json.loads(json.dumps(source_austria if path.name == "austria.json" else source_rfi))))
    written = {}
    monkeypatch.setattr(sta, "publish_nodes",
                        lambda path, rows: written.__setitem__(path.name, json.loads(json.dumps(rows))))
    rows = [{"id": f"sta-{code}", "name": f"Station {code}",
             "lat": "46", "lon": "11", "ticket_code": code,
             "source_name": f"Station {code}"}
            for code in sorted(sta.VINSCHGAU_STA_TICKET_CODES, key=int)]
    rows.append({"id": "66009999", "name": "Innsbruck", "lat": "47", "lon": "11",
                 "ticket_code": "33", "source_name": "Innsbruck HBF (Austria)"})
    _, _, _, stats = sta.write_nodes(rows)
    assert stats["oebb_augmented"] == 1
    assert [n["id"] for n in written["austria.json"]] == [n["id"] for n in source_austria]
    assert written["austria.json"][-1]["tags"]["sta_station_id"] == "66009999"
