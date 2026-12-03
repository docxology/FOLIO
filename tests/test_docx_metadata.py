"""Metadata amplification limits before XML trees and locators are retained."""

import pytest

from folio.contracts import FolioError
from folio.docx_reader import extract_docx
from folio.docx_xml import parse_xml
from folio.extraction_models import DEFAULT_INGEST_LIMITS, IngestLimits
from tests.source_fixtures import document_xml, docx_bytes, docx_package


def test_namespace_expansion_is_refused_before_locator_amplification() -> None:
    # Given
    namespace = "urn:" + "x" * 8192
    main = document_xml("<x:item/>" * 1000 + "<w:p/>").replace(
        b"<w:body>", f'<w:body xmlns:x="{namespace}">'.encode()
    )
    data = docx_package(main)
    # When / Then
    with pytest.raises(FolioError, match="budget"):
        _ = extract_docx(data, DEFAULT_INGEST_LIMITS)


@pytest.mark.parametrize("kind", ["element", "attribute", "namespace"])
def test_individual_xml_names_are_bounded(kind: str) -> None:
    # Given
    name = "x" * 4097
    documents = {
        "element": f"<{name}/>",
        "attribute": f'<x {name}="v"/>',
        "namespace": f'<x xmlns="urn:{name}"/>',
    }
    # When / Then
    with pytest.raises(FolioError, match="budget"):
        _ = parse_xml(documents[kind].encode(), DEFAULT_INGEST_LIMITS)


def test_repeated_expanded_names_have_an_aggregate_budget() -> None:
    # Given
    namespace = "urn:" + "x" * 1024
    data = (f'<x:root xmlns:x="{namespace}">' + "<x:item/>" * 5000 + "</x:root>").encode()
    # When / Then
    with pytest.raises(FolioError, match="metadata budget"):
        _ = parse_xml(data, DEFAULT_INGEST_LIMITS)


@pytest.mark.parametrize("value", ["x" * 129, "é" * 65])
def test_attribute_values_consume_the_utf8_metadata_budget(value: str) -> None:
    # Given
    data = f'<x a="{value}"/>'.encode()
    # When / Then
    with pytest.raises(FolioError, match="metadata budget"):
        _ = parse_xml(data, IngestLimits(max_xml_metadata_bytes=128))


def test_xml_metadata_budget_is_shared_across_package_parts() -> None:
    # Given
    data = docx_bytes(
        "<w:p/>",
        extra_members=(
            ("one.xml", b'<x a="' + b"v" * 2000 + b'"/>'),
            ("two.xml", b'<x a="' + b"v" * 2000 + b'"/>'),
        ),
    )
    # When / Then
    with pytest.raises(FolioError, match="metadata budget"):
        _ = extract_docx(data, IngestLimits(max_xml_metadata_bytes=4096))


def test_locator_and_reason_bytes_have_an_independent_aggregate_budget() -> None:
    # Given
    data = docx_bytes("<w:unknown/>" * 100)
    # When / Then
    with pytest.raises(FolioError, match="structural metadata budget"):
        _ = extract_docx(data, IngestLimits(max_structure_metadata_bytes=128))


def test_nested_unavailable_regions_cannot_exceed_the_region_budget() -> None:
    # Given
    data = docx_bytes("<w:p><w:ins/></w:p>")
    # When / Then
    with pytest.raises(FolioError, match="structural region budget"):
        _ = extract_docx(data, IngestLimits(max_regions=1))
