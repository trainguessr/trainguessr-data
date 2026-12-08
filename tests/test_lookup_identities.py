"""Foreign IDs are kept from exact source rows, never from names or positions."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gen"))
from countries.belgium.generate import published_uic
from countries.germany.nodes import apply_station_identifiers
from countries.lookup.generate import build_lookup
from common.trainline import unique_station_rows


def row(**changes):
    values = dict(id="7604", country="DE", is_city="f", same_as="", name="Frankfurt (Main) Hbf",
                  latitude="50.1", longitude="8.6", uic="8011068", db_id="8000105", obb_id="8000105",
                  trenitalia_rtvt_id="")
    values.update(changes)
    return values


def test_irail_uic_needs_matching_uri_and_id():
    assert published_uic({"id": "BE.NMBS.008011068",
                          "@id": "http://irail.be/stations/NMBS/008011068"}) == "8011068"
    assert published_uic({"id": "BE.NMBS.008011068",
                          "@id": "http://irail.be/stations/NMBS/008011069"}) is None
    assert published_uic({"id": "BE.NMBS.8814217", "@id": ""}) is None


def test_db_station_gets_uic_only_from_a_unique_trainline_row():
    index = unique_station_rows([row()], country="DE", key="db_id", id_fields=("uic", "obb_id"))
    nodes = [{"id": 8000105, "tags": {"name": "Other label"}}, {"id": 8000207, "tags": {}}]
    assert apply_station_identifiers(nodes, index, "rev") == 1
    assert nodes[0]["tags"]["uic_ref"] == "8011068"
    assert nodes[1]["tags"] == {}
    duplicate = [row(), row(id="9999", db_id="8000999")]  # same UIC on two rows
    assert unique_station_rows(duplicate, country="DE", key="db_id", id_fields=("uic", "obb_id")) == {}


def test_lookup_keeps_foreign_rows_that_link_a_known_station():
    rows = [row(id="1", country="AT", name="Salzburg Hbf", uic="8100002", db_id="8100002", obb_id="8100002"),
            row(id="2", country="AT", name="Nowhere", uic="8199999", db_id="8199998", obb_id="8199998")]
    out = build_lookup(rows, "rev", "db_id", known=({"8100002"}, set(), {"db_station_id": set()}))
    assert [(item["id"], item["tags"]["oebb_station_id"]) for item in out] == [("8100002", "8100002")]
    assert build_lookup(rows, "rev", "db_id", owned_ids={"8100002"}, known=({"8100002"}, set(), {"db_station_id": set()})) == []
    assert build_lookup(rows, "rev", "db_id", known=({"8100002"}, set(), {"db_station_id": {"8100002"}})) == []


def test_renfe_and_crs_ids_use_their_own_formats():
    renfe = row(id="1", country="ES", name="Marchena", uic="7101005", renfe_id="01005")
    crs = row(id="2", country="GB", name="London St Pancras", uic="7015400", atoc_id="STP")
    bad = row(id="3", country="ES", name="Bad", uic="7100001", renfe_id="1")
    assert set(unique_station_rows([renfe, bad], country="ES", key="renfe_id", id_fields=("uic",))) == {"01005"}
    assert set(unique_station_rows([crs], country="GB", key="atoc_id", id_fields=("uic",))) == {"STP"}
    # Two rows naming one UIC are ambiguous: neither is linked.
    twin = row(id="4", country="ES", name="Twin", uic="7101005", renfe_id="01006")
    assert unique_station_rows([renfe, twin], country="ES", key="renfe_id", id_fields=("uic",)) == {}


def test_lookup_support_includes_native_foreign_points_but_not_derived_outputs(tmp_path):
    import json
    from countries.lookup.generate import known_ids
    nodes = tmp_path / 'nodes'
    lookups = tmp_path / 'lookup'
    nodes.mkdir()
    lookups.mkdir()
    native = {'id': 'BE.NMBS.008200100', 'category': 'belgium_all',
              'tags': {'uic_ref': '8200100'}}
    derived = {'id': 'orphan', 'category': 'germany_all',
               'tags': {'uic_ref': '9999999'}}
    (lookups / 'lookup-belgium.json').write_text(json.dumps(native) + '\n')
    for name in ('lookup-germany.json', 'lookup-austria-oebb.json'):
        (lookups / name).write_text(json.dumps(derived) + '\n')
    known = known_ids(nodes)
    assert '8200100' in known[0]
    assert '9999999' not in known[0]
    assert 'orphan' not in known[1]
    candidate = row(country='LU', uic='8200100', db_id='8200100', obb_id='8200100')
    assert [item['id'] for item in build_lookup([candidate], 'rev', 'db_id', known=known)] == ['8200100']


def test_lookup_admits_a_city_row_that_is_the_railway_station():
    # Trainline 2026: Brig is one city row (UIC = DB ID 8501609) above two bus stops;
    # Mulhouse's city row carries a city UIC that is not its DB ID.
    brig = row(id="17537", country="CH", name="Brig", is_city="t", uic="8501609", db_id="8501609",
               obb_id="8501609")
    bus = row(id="28991", country="CH", name="Brig Bahnhofplatz", uic="", db_id="8515296",
              obb_id="8515296", parent_station_id="17537")
    mulhouse = row(id="5", country="FR", name="Mulhouse", is_city="t", uic="8718206", db_id="8700031",
                   obb_id="")
    known = ({"8501609", "8718206"}, set(), {"db_station_id": set()})
    out = build_lookup([brig, bus, mulhouse], "rev", "db_id", known=known)
    assert [item["id"] for item in out] == ["8501609"]
    # A city whose child is a railway station (has a UIC) is a city, not a station.
    child = row(id="6", country="CH", name="Brig Rail", uic="8501610", db_id="8501610",
                obb_id="8501610", parent_station_id="17537")
    assert [item["id"] for item in build_lookup([brig, child], "rev", "db_id", known=known)] == []
    assert unique_station_rows([brig], country="DE", key="db_id", id_fields=("uic",), foreign=True) == {}


def test_db_board_places_support_the_oebb_lookup_of_a_station_part(tmp_path):
    # ECE 194 München Hbf Gl.27-36, 2026-12-08: DB lists 8098261 among München Hbf's
    # provider_place_ids; Trainline publishes it with ÖBB 8098261 and UIC 8020348.
    import json
    from countries.lookup.generate import known_ids
    nodes = tmp_path / 'nodes'
    nodes.mkdir()
    (tmp_path / 'lookup').mkdir()
    hbf = {'id': 8000261, 'category': 'germany_all',
           'tags': {'uic_ref': '8020347', 'provider_place_ids': ['8000261', '8098261']}}
    (nodes / 'nodes-germany.json').write_text(json.dumps(hbf) + '\n')
    known = known_ids(nodes)
    part = row(id='16777', name='München Hbf Gleis 27-36', uic='8020348', db_id='8098261', obb_id='8098261')
    out = build_lookup([part], 'rev', 'obb_id', known=known)
    assert [(item['id'], item['tags']['uic_ref'], item['tags']['db_station_id']) for item in out] == [
        ('8098261', '8020348', '8098261')]
    stranger = row(id='1', name='Elsewhere', uic='8099999', db_id='8099998', obb_id='8099998')
    assert build_lookup([stranger], 'rev', 'obb_id', known=known) == []
