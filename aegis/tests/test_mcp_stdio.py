"""The AEGIS tools served over MCP (stdio), as Claude Code or Claude Desktop would use them."""
import asyncio
import os
import sys

import pytest

mcp = pytest.importorskip("mcp", reason="the mcp package is not installed")
from mcp import StdioServerParameters

from .conftest import FIXTURE, REPO


def test_serve_mcp_over_stdio(tmp_path):
    params = StdioServerParameters(command=sys.executable, args=[
        "-m", "aegis.cli", "--home", str(tmp_path / "h"), "--repo", FIXTURE, "serve-mcp", "--agent", "classification"],
        cwd=REPO, env={**os.environ, "PYTHONPATH": REPO})

    async def go():
        async with mcp.Client(params) as c:
            names = sorted(t.name for t in (await c.list_tools()).tools)
            res = await c.call_tool("classify_rules", {"system": "argus"})
            denied = await c.call_tool("hash_manifest", {"system": "argus"})
            return names, res, denied
    names, res, denied = asyncio.run(go())
    assert names == ["classify_rules", "get_system_profile", "lookup_obligations"]
    assert res.structured_content["tier"] == "transparency"  # live profile declares the STR drafter
    assert denied.is_error
