# This test checks that HPB-style source data is mapped correctly into the
# Application reference item schema.
from scripts.import_hpb_healthier_dining import source_row_to_reference_item


def test_hpb_source_row_maps_to_reference_schema():
    """A representative HPB row should become a valid application item."""
    row = {
        "_id": "101",
        "Company_Name": "Abaavo Group Private Limited",
        "Brand_Name": "Wingstop",
        "FnB_Setting": "Quick Service Restaurant/Fast Food",
        "Dining_Concept": "Halal",
        "Category": "Fast Food",
        "Name_of_Outlet": "Wingstop - Hougang Rivercourt",
        "Outlet_Address": "377 Hougang Street 32 #01-33 Hougang Rivercourt Singapore 530377",
        "Regions": "North-East",
        "Menu_Item_Endorsement_Criteria": "Lower in calories",
    }
    item = source_row_to_reference_item(row, 2)
    assert item["id"] == "HPB0002"
    assert item["name"] == "Wingstop - Hougang Rivercourt"
    assert item["address"].startswith("377 Hougang Street 32")
    assert "Fast Food" in item["category"]
    assert item["external_id"] == "HPB-FNB-101"
