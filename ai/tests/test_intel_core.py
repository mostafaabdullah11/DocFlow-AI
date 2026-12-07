"""Unit tests: normalization, similarity, supplier resolution, duplicates (AI-02-E/F)."""

from PIL import Image, ImageDraw

from ai.intelligence import normalize as nz
from ai.intelligence import similarity as sim
from ai.intelligence.duplicates import compare, find_duplicates
from ai.intelligence.suppliers import resolve_supplier, similarity, supplier_key


# --------------------------------------------------------------------------- normalize

def test_arabic_digits_and_separators():
    assert nz.to_ascii_digits("١٢٣٤٥") == "12345"
    assert nz.normalize_text("١٬٢٥٠٫٥٠") == "1,250.50"
    assert nz.normalize_text("فاتـــورة") == "فاتورة"            # tatweel removed
    assert nz.normalize_text("‏رقم‎") == "رقم"          # bidi controls removed
    assert nz.normalize_text("INV–001") == "INV-001"        # dashes unified
    assert nz.normalize_text("") == ""


def test_detect_language():
    assert nz.detect_language("Invoice number 5") == "en"
    assert nz.detect_language("فاتورة ضريبية رقم ٥") == "ar"
    assert nz.detect_language("Invoice فاتورة") == "mixed"
    assert nz.detect_language("12345") == "en"
    assert nz.has_arabic("abc ب")
    assert not nz.has_arabic("abc")


def test_matching_key_folds_alef_and_ta_marbuta():
    assert nz.matching_key("الفاتورة") == nz.matching_key("الفاتوره")
    assert nz.matching_key("أمر  شراء!") == "امر شراء"
    assert nz.matching_key("Nile-Valley CO.") == "nile valley co"


def test_parse_amount_formats():
    assert nz.parse_amount("1,250.50") == "1250.50"
    assert nz.parse_amount("1.250,50") == "1250.50"
    assert nz.parse_amount("١٬٢٥٠٫٥٠") == "1250.50"
    assert nz.parse_amount("1,250") == "1250.00"
    assert nz.parse_amount("12,5") == "12.50"
    assert nz.parse_amount("1.250") == "1250.00"
    assert nz.parse_amount("EGP 300") == "300.00"
    assert nz.parse_amount("(45.00)") == "-45.00"
    assert nz.parse_amount("-7") == "-7.00"
    assert nz.parse_amount("abc") is None
    assert nz.parse_amount("") is None
    assert nz.parse_amount(None) is None


def test_parse_date_variants():
    assert nz.parse_date("2026-03-15") == "2026-03-15"
    assert nz.parse_date("15/03/2026") == "2026-03-15"
    assert nz.parse_date("03/15/2026", day_first=False) == "2026-03-15"
    assert nz.parse_date("13/25/2026") is None
    assert nz.parse_date("15 March 2026") == "2026-03-15"
    assert nz.parse_date("March 15, 2026") == "2026-03-15"
    assert nz.parse_date("١٥ مارس ٢٠٢٦") == "2026-03-15"
    assert nz.parse_date("15 كانون الثاني 2026") == "2026-01-15"
    assert nz.parse_date("15/03/26") == "2026-03-15"
    assert nz.parse_date("no date here") is None
    assert nz.parse_date("") is None


def test_parse_currency():
    assert nz.parse_currency("Total EGP 500") == "EGP"
    assert nz.parse_currency("$ 20") == "USD"
    assert nz.parse_currency("€5") == "EUR"
    assert nz.parse_currency("المبلغ 500 جنيه") == "EGP"
    assert nz.parse_currency("500 ر.س") == "SAR"
    assert nz.parse_currency("ريال سعودي") == "SAR"
    assert nz.parse_currency("nothing") is None
    assert nz.parse_currency("") is None


def test_identifiers_and_visual_order():
    assert nz.normalize_identifier("INV 2026/105") == nz.normalize_identifier("inv-2026-105")
    assert nz.tokens("Hello, World") == ["hello", "world"]
    logical = "رقم الفاتورة 105"
    visual = "105 " + "ةروتافلا مقر"        # characters reversed, digit run kept left-to-right
    assert nz.fix_visual_order(visual) == logical
    assert nz.fix_visual_order(logical) == logical
    assert nz.fix_visual_order("plain english") == "plain english"


# --------------------------------------------------------------------------- similarity

def test_ratio_and_token_set_ratio():
    assert sim.ratio("", "") == 1.0
    assert sim.ratio("a", "") == 0.0
    assert sim.token_set_ratio("nile valley", "valley nile") == 1.0
    assert sim.token_set_ratio("nile valley trading", "nile valley") == 1.0
    assert sim.token_set_ratio("", "x") == 0.0
    assert 0 < sim.token_set_ratio("delta office", "delta offices") < 1
    assert sim.name_similarity("Nile Valley", "NILE  valley") == 1.0


def test_shingles_and_jaccard_are_robust_to_one_ocr_error():
    text = ("INVOICE Nile Valley Trading Invoice No INV-2026-7172 Date 2026-10-28 Bill To Bright Pharma "
            "Electrical wire roll 2 500.00 Cement bag 50kg 2 600.00 A4 paper box 2 700.00 "
            "Subtotal 1800.00 Total 1800.00 Payment within 30 days thank you")
    noisy = text.replace("Trading", "Tradlng")
    assert sim.jaccard(sim.shingles(text), sim.shingles(noisy)) >= 0.90
    assert sim.shingles("abc") == {"abc"}
    assert sim.shingles("") == set()
    assert sim.jaccard(set(), set()) == 1.0
    assert sim.jaccard({"a"}, set()) == 0.0


def test_dhash_and_hamming():
    img = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(img).rectangle([10, 10, 40, 50], fill="black")
    same = img.copy()
    other = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(other).ellipse([30, 0, 63, 30], fill="black")
    assert sim.hamming(sim.dhash(img), sim.dhash(same)) == 0
    assert sim.hamming(sim.dhash(img), sim.dhash(other)) > 6
    assert sim.hamming(0b1010, 0b0110) == 2


# --------------------------------------------------------------------------- suppliers

def test_supplier_key_strips_legal_suffixes():
    assert supplier_key("Nile Valley Trading Co.") == "nile valley"
    assert supplier_key("شركة النيل للتوريدات ش.م.م") == supplier_key("النيل للتوريدات")
    assert supplier_key(None) == ""
    assert supplier_key("Co.") == "co"      # never empties a name made only of a suffix


def test_supplier_similarity_and_resolution():
    assert similarity("ABC Supplies LLC", "abc supplies") == 1.0
    assert similarity(None, "x") == 0.0
    existing = [{"id": 1, "name": "Nile Valley Trading Co.", "aliases": ["NVT"]},
                {"id": 2, "name": "Delta Office Supplies"}]
    hit = resolve_supplier("NILE VALLEY trading company", existing)
    assert (hit.supplier_id, hit.is_new) == (1, False)
    assert resolve_supplier("NVT", existing).supplier_id == 1
    assert resolve_supplier("Completely Different Ltd", existing).is_new
    assert resolve_supplier("Delta Office Supplies", [(2, "Delta Office Supplies")]).supplier_id == 2
    assert resolve_supplier("x", []).is_new


# --------------------------------------------------------------------------- duplicates

BASE = {"id": "a", "sha256": "h1", "supplier_name": "Nile Valley Trading Co.", "number": "INV-2026-105",
        "date": "2026-10-01", "total_amount": "1500.00"}


def test_duplicate_bases():
    assert compare(BASE, dict(BASE, id="b")).basis == "SAME_FILE"
    same_number = dict(BASE, id="b", sha256="h2", number="inv 2026/105", supplier_name="NILE VALLEY TRADING")
    assert compare(BASE, same_number).basis == "SAME_SUPPLIER_AND_NUMBER"
    content = dict(BASE, id="b", sha256="h2", number="X-1", supplier_name="Other", dhash=0b1111, total_amount="9")
    assert compare(dict(BASE, dhash=0b1110), content).basis == "SAME_CONTENT"
    probable = dict(BASE, id="b", sha256="h2", number="INV-2026-999", date="2026-10-20")
    m = compare(BASE, probable)
    assert m.basis == "PROBABLE_DUPLICATE" and m.explanation["days_apart"] == 19


def test_duplicate_hard_negatives():
    far = dict(BASE, id="b", sha256="h2", number="INV-2026-999", date="2027-03-01")
    assert compare(BASE, far) is None
    other_amount = dict(BASE, id="b", sha256="h2", number="INV-2026-999", total_amount="1800.00")
    assert compare(BASE, other_amount) is None
    other_supplier = dict(BASE, id="b", sha256="h2", supplier_name="Delta Office", number="INV-2026-105")
    assert compare(BASE, other_supplier) is None


def test_find_duplicates_orders_by_basis_and_skips_self():
    candidates = [dict(BASE, id="p", sha256="x", number="INV-2026-999", date="2026-10-05"),
                  dict(BASE, id="f"), BASE]
    found = find_duplicates(BASE, candidates)
    assert [f["candidate_id"] for f in found] == ["f", "p"]
    assert found[0]["basis"] == "SAME_FILE"
