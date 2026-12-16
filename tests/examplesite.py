"""The made-up vichan/lainchan site that the tests and screenshot scripts use.

Its data comes from tests/make_fixtures.py, under boards.example.test (.test is a
name reserved for tests, so it never reaches a real server)."""

EXAMPLECHAN = {
    "type": "lainchan", "name": "examplechan", "baseUrl": "boards.example.test",
    "maxUploadSizeBytes": 8000000, "filesPerPost": 3,
}
