from countries.germany.operators import operator_codes


def test_only_exact_code_prefixes_are_kept():
    rows = [{"agency_name": "800158 DB Regio AG Nordost"}, {"agency_name": "Flixtrain"},
            {"agency_name": "NBRB61 NEB Niederbarnimer Eisenbahn"},
            {"agency_name": "800999 One"}, {"agency_name": "800999 Two"}]
    assert operator_codes(rows) == {"800158": "DB Regio AG Nordost", "NBRB61": "NEB Niederbarnimer Eisenbahn"}
