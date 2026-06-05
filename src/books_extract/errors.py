"""Typed exceptions for books-extract."""

from __future__ import annotations


class BooksExtractError(Exception):
    """Base class for all books-extract errors."""


class ConfigError(BooksExtractError):
    """Invalid or incomplete configuration."""


class ScannedPdfError(BooksExtractError):
    """The PDF appears to be image-only/scanned (OCR is not supported)."""


class ProviderNotFound(BooksExtractError):
    """The configured provider CLI is not installed/on PATH."""


class ExtractionFailed(BooksExtractError):
    """PDF extraction failed for all available engines."""
