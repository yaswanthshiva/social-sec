import os
from unittest.mock import MagicMock
import google.auth

# Mock google.auth.default before any other modules load
def mock_default(*args, **kwargs):
    mock_creds = MagicMock()
    return mock_creds, "mock-project-id"

google.auth.default = mock_default

# Set default env variables for Vertex AI SDK testing
os.environ["GOOGLE_CLOUD_PROJECT"] = "mock-project-id"
os.environ["GOOGLE_CLOUD_LOCATION"] = "us-east1"
