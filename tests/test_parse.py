"""Unit tests for ddcutil output parsers and profile I/O. No monitor needed."""

from __future__ import annotations

from pathlib import Path

import pytest

from big_ddcgui.ddc import (
    assemble_features,
    parse_capabilities,
    parse_detect,
    parse_getvcp_verbose,
    parse_vcpinfo,
    parse_vcpinfo_all,
)
from big_ddcgui.models import (
    Access,
    Display,
    Feature,
    FeatureCaps,
    FeatureMeta,
    FeatureValue,
    ValueType,
)
from big_ddcgui.profile import (
    ImportEntry,
    Profile,
    build_profile,
    export_profile,
    load_profile,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# --------------------------------------------------------------------- detect
def test_parse_detect_two_displays() -> None:
    displays = parse_detect(_read("detect.txt"))
    assert len(displays) == 2
    first = displays[0]
    assert first.number == 1
    assert first.bus == 14
    assert first.drm_connector == "card2-DP-2"
    assert first.mfg == "SUE"
    assert first.model == "SFPCB27180QHD"
    assert first.serial == "0000000000000"
    assert first.monitor_id == "SUE:SFPCB27180QHD:0000000000000"
    assert displays[1].number == 2
    assert displays[1].bus == 7


def test_parse_detect_empty() -> None:
    assert parse_detect("") == []


# --------------------------------------------------------------- capabilities
def test_parse_capabilities() -> None:
    caps, mccs = parse_capabilities(_read("capabilities.txt"))
    assert mccs == "2.1"
    assert caps[0x10].name == "Brightness"
    assert not caps[0x10].values
    assert caps[0x60].name == "Input Source"
    assert caps[0x60].values == {
        0x11: "HDMI-1",
        0x12: "HDMI-2",
        0x0F: "DisplayPort-1",
        0x10: "DisplayPort-2",
    }
    assert caps[0x14].values[0x05] == "6500 K"
    # Power-mode label keeps internal punctuation/spaces.
    assert caps[0xD6].values[0x01] == "DPM: On,  DPMS: Off"


# -------------------------------------------------------------------- vcpinfo
def test_parse_vcpinfo_continuous_rw() -> None:
    meta = parse_vcpinfo(_read("vcpinfo_10.txt"), 0x10, "2.1")
    assert meta.access is Access.READ_WRITE
    assert meta.vtype is ValueType.CONTINUOUS
    assert meta.name == "Brightness"


def test_parse_vcpinfo_readonly() -> None:
    meta = parse_vcpinfo(_read("vcpinfo_ac.txt"), 0xAC, "2.1")
    assert meta.access is Access.READ_ONLY
    assert meta.vtype is ValueType.CONTINUOUS  # "Continuous (complex)" is still continuous


def test_parse_vcpinfo_version_specific_attributes() -> None:
    # v3.0 says Table; for MCCS 2.1 we must pick the simple-NC attribute line.
    meta = parse_vcpinfo(_read("vcpinfo_60.txt"), 0x60, "2.1")
    assert meta.access is Access.READ_WRITE
    assert meta.vtype is ValueType.SIMPLE_NC
    assert meta.values[0x11] == "HDMI-1"


# --------------------------------------------------------------- getvcp verbose
def test_parse_getvcp_verbose() -> None:
    values = parse_getvcp_verbose(_read("getvcp_verbose.txt"))
    # Every responding feature gets current + maximum; manufacturer codes too.
    assert set(values) == {0x10, 0x60, 0xCA, 0xE1, 0xFC}
    assert (values[0x10].current, values[0x10].maximum) == (24, 100)
    assert (values[0x60].current, values[0x60].maximum) == (16, 18)
    assert (values[0xCA].current, values[0xCA].maximum) == (2, 2)  # OSD, no labels
    assert (values[0xE1].current, values[0xE1].maximum) == (0, 3)  # manufacturer
    assert (values[0xFC].current, values[0xFC].maximum) == (50, 100)
    assert 0xE5 not in values  # "Unsupported feature code" skipped


def test_parse_getvcp_verbose_garbage() -> None:
    assert parse_getvcp_verbose("nothing here\nno raw value") == {}


# ----------------------------------------------------------------- ALL parsers
def test_parse_vcpinfo_all() -> None:
    metas = parse_vcpinfo_all(_read("vcpinfo_all.txt"), "2.1")
    assert metas[0x10].access is Access.READ_WRITE
    assert metas[0x10].vtype is ValueType.CONTINUOUS
    # v2.1 line is simple NC even though v3.0 says Table.
    assert metas[0x60].vtype is ValueType.SIMPLE_NC
    assert metas[0x62].access is Access.READ_WRITE
    assert metas[0xAC].access is Access.READ_ONLY
    # E1 has no Attributes line (manufacturer reserved) -> unknown.
    assert metas[0xE1].access is Access.UNKNOWN


def test_assemble_features_merges_all_and_caps() -> None:
    caps = {
        0x60: FeatureCaps(code=0x60, name="Input Source", values={0x10: "DisplayPort-2"}),
        0x04: FeatureCaps(code=0x04, name="Restore factory defaults"),
    }
    metas = parse_vcpinfo_all(_read("vcpinfo_all.txt"), "2.1")
    metas[0x04] = FeatureMeta(
        code=0x04,
        name="Restore factory defaults",
        access=Access.WRITE_ONLY,
        vtype=ValueType.NON_CONT,
    )
    values = parse_getvcp_verbose(_read("getvcp_verbose.txt"))

    features = assemble_features(caps, metas, values, "2.1")
    by_code = {f.code: f for f in features}

    # Union: readable (verbose sweep) + advertised write-only (caps) code 0x04.
    assert 0xCA in by_code  # discovered, absent from caps
    assert 0x04 in by_code  # write-only, only in caps
    assert by_code[0x04].access is Access.WRITE_ONLY
    assert by_code[0x04].value is None
    # caps NC label preferred for input source.
    assert by_code[0x60].values[0x10] == "DisplayPort-2"
    # vtype taken from MCCS metadata; value carries the live range.
    assert by_code[0x10].vtype is ValueType.CONTINUOUS
    assert by_code[0x10].value is not None and by_code[0x10].value.current == 24
    # Manufacturer code with no MCCS access flag becomes editable (RW).
    assert by_code[0xE1].access is Access.READ_WRITE
    assert by_code[0xE1].value is not None and by_code[0xE1].value.maximum == 3


# --------------------------------------------------------------------- profile
def _display() -> Display:
    return Display(
        number=1,
        bus=14,
        drm_connector="card2-DP-2",
        mfg="SUE",
        model="SFPCB27180QHD",
        serial="0000000000000",
        vcp_version="2.1",
    )


def _features() -> list[Feature]:
    return [
        Feature(
            code=0x10,
            name="Brightness",
            access=Access.READ_WRITE,
            vtype=ValueType.CONTINUOUS,
            values={},
            value=FeatureValue(code=0x10, vtype=ValueType.CONTINUOUS, current=37, maximum=100),
        ),
        Feature(
            code=0x60,
            name="Input Source",
            access=Access.READ_WRITE,
            vtype=ValueType.SIMPLE_NC,
            values={0x10: "DisplayPort-2"},
            value=FeatureValue(code=0x60, vtype=ValueType.SIMPLE_NC, current=0x10),
        ),
        Feature(
            code=0xAC,
            name="Horizontal frequency",
            access=Access.READ_ONLY,
            vtype=ValueType.COMPLEX_NC,
            values={},
            value=FeatureValue(code=0xAC, vtype=ValueType.COMPLEX_NC, current=0x1234),
        ),
    ]


def test_build_profile_excludes_readonly() -> None:
    profile = build_profile(_display(), _features(), exported_at="2026-06-05T12:00:00")
    assert set(profile["values"]) == {"10", "60"}
    assert profile["values"]["10"]["value"] == 37
    assert profile["monitor"] == "SUE:SFPCB27180QHD:0000000000000"


def test_export_import_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "profile.json"
    profile = build_profile(_display(), _features(), exported_at="2026-06-05T12:00:00")
    export_profile(path, profile)
    assert path.exists()

    loaded = load_profile(path)
    assert isinstance(loaded, Profile)
    assert loaded.monitor_id == "SUE:SFPCB27180QHD:0000000000000"
    by_code = {e.code: e for e in loaded.entries}
    assert by_code[0x10] == ImportEntry(code=0x10, value=37, continuous=True)
    assert by_code[0x60] == ImportEntry(code=0x60, value=0x10, continuous=False)
    assert 0xAC not in by_code  # read-only never exported


def test_export_is_atomic_no_temp_left(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    export_profile(path, build_profile(_display(), _features(), exported_at="x"))
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".big-ddcgui-")]
    assert leftovers == []


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        "[]",
        '{"values": 5}',
        '{"values": {"ZZ": {"value": 1}}}',
        '{"values": {"10": {"value": "x"}}}',
        '{"values": {"10": {"value": 99999}}}',
        '{"values": {"10": {"value": true}}}',
    ],
)
def test_load_profile_rejects_malformed(tmp_path: Path, bad: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(ValueError):
        load_profile(path)
