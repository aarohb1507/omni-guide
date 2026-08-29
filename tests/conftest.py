"""Pytest configuration and fixtures for OmniGuide tests."""

import pytest
import sys
from pathlib import Path

# Add the project root to sys.path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


@pytest.fixture(scope="session")
def setup_test_environment():
    """Set up test environment variables."""
    import os
    os.environ["ENVIRONMENT"] = "testing"
    os.environ["LOG_LEVEL"] = "DEBUG"
    yield
