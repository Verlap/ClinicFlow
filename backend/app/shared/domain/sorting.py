"""Sort direction shared by the list queries of every bounded context."""

from enum import StrEnum


class SortDirection(StrEnum):
    ASC = "asc"
    DESC = "desc"
