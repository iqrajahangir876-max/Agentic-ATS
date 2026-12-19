import json

import pytest

from conftest import SEED


def _manifest():
    return json.loads((SEED / "manifest.json").read_text())


def _file(pred):
    m = next(x for x in _manifest() if pred(x))
    return SEED / "resumes" / m["file"], m


def test_pdf_fields_have_valid_source_spans(seeded):
    from app.parsing.extractor import parse_and_extract

    path, m = _file(lambda x: x["format"] == "pdf" and not x["scanned"])
    r = parse_and_extract(str(path))
    text = r.doc.full_text
    assert r.name == m["name"]
    assert r.email and r.email.endswith("@example-mail.com")
    for f in r.fields:
        assert 0 <= f.confidence <= 1
        assert f.source_page >= 1
        if f.field in ("email", "skill", "name", "phone"):
            assert text[f.char_start:f.char_end].strip() != ""
    # every line carries a page number and a bounding box
    assert all(ln.page == 1 and ln.bbox and len(ln.bbox) == 4 for ln in r.doc.lines)


def test_sections_detected(seeded):
    from app.parsing.extractor import parse_and_extract

    path, _ = _file(lambda x: x["format"] == "pdf" and not x["scanned"] and not x["tricky"])
    secs = parse_and_extract(str(path)).doc.section_spans()
    for s in ("summary", "experience", "education", "skills"):
        assert s in secs


def test_docx_parsing(seeded):
    from app.parsing.extractor import parse_and_extract

    path, m = _file(lambda x: x["format"] == "docx")
    r = parse_and_extract(str(path))
    assert r.name == m["name"]
    assert len(r.skills) >= 5
    assert r.years_experience > 0


def test_ocr_fallback_on_scanned_pdf(seeded):
    from app.parsing.extractor import parse_and_extract
    from app.parsing.ocr import tesseract_available

    path, m = _file(lambda x: x["scanned"])
    r = parse_and_extract(str(path))
    if not tesseract_available():
        assert any("Tesseract" in w for w in r.doc.warnings)  # graceful skip
        pytest.skip("tesseract not installed")
    assert r.doc.used_ocr
    assert r.name.lower() == m["name"].lower()
    assert len(r.skills) >= 4


def test_skill_synonyms_map_size_and_normalisation():
    from app.parsing.skills import find_skills, normalize_skill, synonyms

    assert len(synonyms()) >= 150
    assert normalize_skill("JS") == "JavaScript"
    assert normalize_skill("ReactJS") == "React"
    assert normalize_skill("React.js") == "React"
    assert normalize_skill("k8s") == "Kubernetes"
    assert normalize_skill("ML") == "Machine Learning"
    found = {c for c, *_ in find_skills("Deployed golang services on k8s with Postgres", skills_context=True)}
    assert {"Go", "Kubernetes", "PostgreSQL"} <= found


def test_paraphrased_resume_skills_recovered(seeded):
    from app.parsing.extractor import parse_and_extract

    path, m = _file(lambda x: x["tricky"])
    r = parse_and_extract(str(path))
    overlap = set(r.skills) & set(m["skills"])
    assert len(overlap) >= 0.6 * len(m["skills"]), (r.skills, m["skills"])
