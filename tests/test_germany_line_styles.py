"""db.info line style table: exact copy of colours and patterns, nothing inferred."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gen"))
from countries.germany.line_styles import extract_line_styles, js_literal_to_json

CHUNK = (
    'let i={HIGH_SPEED_TRAIN:{colors:{fill:"#444d60",text:"#fff"},fillStyle:"filled",delimiter:"\\xa0"},'
    'REGIONAL_TRAIN:{colors:{fill:"#028485",text:"#fff"},fillStyle:"filled"},'
    'WALK:{colors:{fill:"transparent",text:"currentcolor"}}},'
    'a=[{name:"S-Bahn M\\xfcnchen",postalCodes:"DE-8[0125]",administrationIDs:"800725",'
    'transportTypes:[{transportType:"CITY_TRAIN"}],lines:[{lines:"S4",colors:{fill:"#fc0",text:"#000",stroke:"#000"}},'
    '{lines:"S8",colors:{fill:"#000",text:"#f0aa00"}}]}],r=1;'
)


def test_extracts_defaults_and_operator_lines_exactly():
    styles = extract_line_styles(CHUNK)
    assert styles["defaults"]["REGIONAL_TRAIN"] == {"fill": "#028485", "text": "#fff"}
    operator = styles["operators"][0]
    assert operator["name"] == "S-Bahn München"
    assert operator["postal_codes"] == "DE-8[0125]"
    assert operator["transport_types"] == ["CITY_TRAIN"]
    assert operator["lines"][0] == {"lines": "S4", "fill": "#fc0", "text": "#000", "stroke": "#000"}
    assert operator["lines"][1] == {"lines": "S8", "fill": "#000", "text": "#f0aa00"}


def test_unexpected_expression_fails_closed():
    with pytest.raises(ValueError):
        js_literal_to_json('{a:someVariable}')
    with pytest.raises(ValueError):
        extract_line_styles('let x=1;')
