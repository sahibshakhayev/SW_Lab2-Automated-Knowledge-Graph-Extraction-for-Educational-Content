import io
from unittest.mock import patch
import fitz
import pytest

# Prevent live Neo4j TCP connections when test modules import `main`
_patcher = patch("app.services.graph_service.GraphService._ensure_constraints", return_value=None)
_patcher.start()


@pytest.fixture
def sample_pdf_stream() -> io.BytesIO:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Lecture 1: State Space Search and Breadth-First Search.")
    pdf_bytes = doc.tobytes()
    doc.close()
    return io.BytesIO(pdf_bytes)