"""Guards the engine's independence. Runs without the API or a database."""

import ast
from pathlib import Path

import engine

ENGINE_DIR = Path(engine.__file__).parent
FORBIDDEN = {
    "backend", "server", "fastapi", "starlette", "uvicorn", "pydantic",
    "motor", "pymongo", "sqlalchemy", "openai", "anthropic",
    "emergentintegrations", "langchain", "api",
}


def test_engine_imports():
    assert engine.__version__


def test_engine_has_no_forbidden_imports():
    offenders = []
    for path in ENGINE_DIR.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            offenders += [f"{path.name}: {n}" for n in names if n.split(".")[0] in FORBIDDEN]
    assert not offenders, offenders
