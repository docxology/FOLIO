"""Immutable archive manifests and portable-workspace operation receipts."""

import json
from pathlib import Path
from typing import ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from folio.contracts import FolioError, Hash


class BundleModel(BaseModel):
    """Closed control data, separate from persisted inquiry records."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, strict=True, extra="forbid", allow_inf_nan=False
    )


class BundleEntry(BundleModel):
    """Bind one allowed object name to its exact bytes."""

    name: str = Field(pattern=r"^(sources|texts|records)/[0-9a-f]{64}$")
    sha256: Hash
    size: int = Field(ge=0)

    @model_validator(mode="after")
    def bound_name(self) -> Self:
        """Require the digest in the member path to identify its payload."""
        if self.name.rsplit("/", 1)[1] != self.sha256:
            message = "Bundle entry name and SHA-256 disagree"
            raise FolioError(message)
        return self


class BundleManifest(BundleModel):
    """Describe every retained workspace object, including unreferenced blobs."""

    kind: Literal["workspace_bundle"] = "workspace_bundle"
    format_version: Literal["0.2"] = "0.2"
    scope: Literal["all_workspace_objects"] = "all_workspace_objects"
    entries: tuple[BundleEntry, ...]

    @model_validator(mode="after")
    def unique_names(self) -> Self:
        """Require an unambiguous, stable manifest ordering."""
        names = tuple(entry.name for entry in self.entries)
        if names != tuple(sorted(set(names))):
            message = "Bundle manifest names must be unique and sorted"
            raise FolioError(message)
        return self


class BundleInspection(BundleModel):
    """Report byte and graph verification, without scientific certification."""

    bundle_path: Path
    bundle_sha256: Hash
    archive_bytes: int = Field(ge=0)
    manifest: BundleManifest
    valid: Literal[True] = True


class BundleExportReceipt(BundleInspection):
    """Identify a newly published deterministic archive."""

    workspace: Path


class BundleImportReceipt(BundleInspection):
    """Identify the fresh workspace published from a verified archive."""

    workspace: Path


class BundleImportError(FolioError):
    """Retain the owned staging workspace for diagnosis after a failed import."""

    staging_path: Path

    def __init__(self, message: str, staging_path: Path) -> None:
        """Expose the retained path to both typed callers and CLI diagnostics."""
        self.staging_path = staging_path
        super().__init__(f"{message}; retained failed staging: {staging_path}")


class BundlePublicationError(FolioError):
    """Publication succeeded, but synchronizing its parent directory failed."""

    published: Literal[True] = True
    durability_verified: Literal[False] = False
    workspace: Path

    def __init__(self, workspace: Path) -> None:
        """Identify the retained published workspace without claiming durability."""
        self.workspace = workspace
        super().__init__(f"Workspace published at {workspace}; directory durability unverified")


class BundleExportPublicationError(FolioError):
    """The exported archive exists with directory durability unverified."""

    published: Literal[True] = True
    durability_verified: Literal[False] = False
    bundle_path: Path

    def __init__(self, bundle_path: Path) -> None:
        """Identify the retained archive without claiming durability."""
        self.bundle_path = bundle_path
        super().__init__(f"Bundle published at {bundle_path}; directory durability unverified")


def canonical_bundle_bytes(model: BundleModel) -> bytes:
    """Encode archive control data with deterministic UTF-8 JSON."""
    return (
        json.dumps(
            model.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
