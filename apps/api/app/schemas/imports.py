from pydantic import BaseModel


class ImportRowError(BaseModel):
    row: int  # line number in the CSV file, where line 1 is the header
    message: str


class ImportResult(BaseModel):
    total_rows: int
    created: int
    skipped_duplicates: int
    customers_created: int
    error_count: int
    errors: list[ImportRowError]  # only the first 100 are returned