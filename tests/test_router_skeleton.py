from tool_router.router import ToolRouter
from tool_router.settings import RouterConfig

def test_router_lists_tools():
    r = ToolRouter(RouterConfig(repo_root='.', read_only=True))
    tools = r.list_tools()
    assert any(t.startswith('fs.') for t in tools)
    assert any(t.startswith('git.') for t in tools)
    assert any(t.startswith('github.') for t in tools)

def test_router_routes_fs_read(tmp_path):
    p = tmp_path / "hello.txt"
    p.write_text("hi")
    r = ToolRouter(RouterConfig(repo_root=str(tmp_path)))
    res = r.route_name("fs.read_file", path="hello.txt")
    assert res.ok
    assert res.content["text"] == "hi"
