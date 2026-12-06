import platform
import sys
from importlib import import_module

REQUIRED = (
    "parkvision",
    "parkvision_api.main",
    "fastapi",
    "uvicorn",
    "pydantic",
    "pydantic_settings",
    "sqlalchemy",
    "alembic",
)


def main() -> int:
    print(f"Python {platform.python_version()} | {platform.platform()}")
    missing_required = sys.version_info[:2] != (3, 11)
    for name in REQUIRED:
        try:
            import_module(name)
            print(f"{name}: available")
        except (ImportError, OSError) as exc:
            print(f"{name}: {exc}")
            missing_required = True

    for name in ("cv2", "torch"):
        try:
            module = import_module(name)
            print(f"{name}: {module.__version__}")
            if name == "torch":
                available = module.cuda.is_available()
                print(f"CUDA: {available} (PyTorch build: {module.version.cuda})")
                if available:
                    print(f"GPU: {module.cuda.get_device_name()}")
        except (ImportError, OSError, RuntimeError) as exc:
            print(f"{name} (optional): {exc}")

    return int(missing_required)


if __name__ == "__main__":
    raise SystemExit(main())
