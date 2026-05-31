import importlib

REQUIRED = ["fastapi", "uvicorn", "httpx"]


def missing_deps(names=None) -> list[str]:
    names = names or REQUIRED
    missing = []
    for n in names:
        try:
            importlib.import_module(n)
        except ImportError:
            missing.append(n)
    return missing


def advise() -> str:
    m = missing_deps()
    if not m:
        return ""
    return ("AgentBridge 缺少依赖: " + ", ".join(m) +
            "\n请运行: python -m venv ~/.agentbridge/venv && "
            "~/.agentbridge/venv/bin/pip install fastapi uvicorn httpx\n"
            "或: pip install fastapi uvicorn httpx")


if __name__ == "__main__":
    msg = advise()
    print(msg if msg else "AgentBridge: 依赖齐全。")
