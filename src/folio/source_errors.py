"""Typed failures for unavailable source material or recognized parser backends."""

from folio.contracts import FolioError


class SourceUnavailableError(FolioError):
    """Source verification cannot proceed because required material is unavailable."""
