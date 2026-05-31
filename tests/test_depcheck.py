import builtins

from agentbridge.depcheck import missing_deps


def test_missing_deps_detects(monkeypatch):
    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "httpx":
            raise ImportError("no httpx")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    import importlib
    monkeypatch.setattr(importlib, "import_module",
                        lambda n: (_ for _ in ()).throw(ImportError()) if n == "httpx" else real(n))
    assert "httpx" in missing_deps(["httpx", "json"])
