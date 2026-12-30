"""File and author classification utilities."""


def is_generated_file(file_path: str) -> bool:
    """Detect lockfiles, build outputs, minified bundles, and other generated files."""
    path_lower = file_path.replace("\\", "/").lower()
    basename = path_lower.rsplit("/", 1)[-1]

    generated_filenames = {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "composer.lock",
        "poetry.lock",
        "pipfile.lock",
        "cargo.lock",
        "gemfile.lock",
        "go.sum",
        "bun.lockb",
        "bun.lock",
    }
    if basename in generated_filenames:
        return True

    generated_dirs = (
        "/dist/", "/build/", "/node_modules/", "/vendor/", "/.next/",
        "/__pycache__/", "/coverage/", "/out/", "/.nuxt/", "/target/",
    )
    if any(d in f"/{path_lower}" for d in generated_dirs):
        return True

    generated_suffixes = (
        ".min.js", ".min.css", ".map", ".pb.go", ".g.dart",
        ".pyc", ".pyo", ".lock", ".snap", ".generated.ts", ".generated.js",
    )
    if any(path_lower.endswith(s) for s in generated_suffixes):
        return True

    return False


def classify_file(file_path: str) -> str:
    """Classify file into category: generated, code, test, doc, config, or other."""
    path_lower = file_path.replace("\\", "/").lower()

    # Generated / lockfiles / build artifacts (checked first so package-lock.json != config)
    if is_generated_file(path_lower):
        return "generated"

    # Test files (supports directories, suffixes, and standalone tests.py / test_*.py)
    basename = path_lower.rsplit("/", 1)[-1]
    if (
        any(x in path_lower for x in ["/test/", "/tests/", "_test.", ".test.",
                                      "/spec/", "/__tests__/", "_spec."])
        or basename in {"test.py", "tests.py", "conftest.py"}
        or (basename.startswith("test_") and basename.endswith(".py"))
    ):
        return "test"
    
    # Documentation
    if any(path_lower.endswith(x) for x in [".md", ".rst", ".txt", ".adoc"]):
        return "doc"
    if any(x in path_lower for x in ["/docs/", "/doc/", "/documentation/"]):
        return "doc"
    
    # Config
    if any(path_lower.endswith(x) for x in [
        ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
        ".gradle", ".maven", ".xml", "dockerfile", ".dockerignore",
        ".gitignore", ".gitattributes", ".env", "makefile"
    ]):
        return "config"
    if any(x in path_lower for x in ["/config/", "/.github/", "/k8s/"]):
        return "config"
    
    # Code
    code_extensions = [
        ".py", ".js", ".ts", ".java", ".cpp", ".c", ".cs", ".go", ".rs",
        ".rb", ".php", ".swift", ".kt", ".scala", ".lua", ".r", ".sh",
        ".vue", ".tsx", ".jsx", ".html", ".css", ".scss", ".less"
    ]
    if any(path_lower.endswith(x) for x in code_extensions):
        return "code"
    
    return "other"


def is_bot_author(name: str, email: str) -> bool:
    """Detect bot/automated commits without falsely flagging human GitHub noreply emails."""
    import re

    name_lower = (name or "").strip().lower()
    email_lower = (email or "").strip().lower()
    combined = f"{name_lower} {email_lower}"

    # Explicit known bot accounts/services
    exact_bot_substrings = (
        "dependabot",
        "github-actions",
        "renovate",
        "snyk",
        "codecov",
        "travis",
        "circleci",
        "[bot]",
        "gitlab-ci",
        "ci/cd",
        "jenkins",
        "drone-ci",
    )
    if any(pattern in combined for pattern in exact_bot_substrings):
        return True

    # GitHub's own web/app bot email, NOT human <id+user@users.noreply.github.com>
    if email_lower == "noreply@github.com":
        return True

    # Word-boundary checks so names like Abbott/Talbot or @users.noreply.github.com aren't flagged
    if re.search(r"\b(bot|automation|autobuild|release-bot)\b", combined):
        return True

    return False
