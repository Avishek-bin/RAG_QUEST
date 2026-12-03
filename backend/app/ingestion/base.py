"""Shared ingestion data structures, entity extraction, and file hashing helpers."""

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from app.models.schemas import SourceType