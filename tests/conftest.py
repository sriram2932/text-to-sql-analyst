"""Fixtures for the Text to SQL Analyst tests."""

import os

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def db_path():
    return os.path.join(REPO_ROOT, "data", "sample.db")
