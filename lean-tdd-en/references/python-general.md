# Python General TDD & Clean Code Reference

> Stack supplement for `lean-tdd`. Load when `pyproject.toml` / `requirements.txt` / `setup.py` / `pytest.ini` is detected.
> If quant packages (vectorbt / pypfopt / akshare / baostock, etc.) are also present, **additionally read** `python-quant.md`.
> The project's `AGENTS.md` / `CLAUDE.md` always overrides this file. For multi-step pure refactor mechanics, read `~/.workbuddy/skills/_shared/code-craft/refactor-micro-steps.md` (step skeletons) together with `~/.workbuddy/skills/_shared/code-craft/python-notes.md` (Python equivalence red lines).

## 1. Interpreter and test command (top pitfall — verify before running)

`python3` on `PATH` may be a **managed Python without pytest** (e.g. the WorkBuddy-managed runtime). Bare `pytest` or `python3 -m pytest` often ends in `No module named pytest` or tempts you to `pip install` into the wrong environment.

Pick the interpreter in this order, until `<candidate> -m pytest --version` succeeds:

1. **Command specified by project `AGENTS.md`** (e.g. `PYTHONPATH=. ./venv/bin/python -m pytest` — honor its `PYTHONPATH`, DB isolation, and dev-DB ban exactly).
2. **Project virtualenv**: `./.venv/bin/python -m pytest ...` or `./venv/bin/python -m pytest ...` (both names are common).
3. **`uv`-managed project**: `uv run --no-sync python -m pytest ...` (`--no-sync` prevents surprise dependency reinstallation during testing).
4. **Fallback**: probe candidates with `<candidate> -m pytest --version`. If none works, report missing test environment to the user — **never `pip install` into a WorkBuddy-managed Python or conda base on your own**.

Other details:
- **Coverage**: default to `python -m coverage run --source=<pkg> -m pytest ...` then `python -m coverage json -o <tmp_path>`. **Do not assume `pytest-cov` exists** (use `pytest --cov` only after confirming `pytest-cov` is installed).
- **Targeted runs**: `pytest path/to/test_x.py -q -x` for fast RED feedback; drop `-x` on final regression runs. Use `path/to/test_x.py::test_name` to run a single case. Honor required env vars such as `PYTHONPATH=.`.

## 2. Writing RED and avoiding fake-green mocks (Python traps)

- **Patch where the name is looked up, not where it is defined**: if `service.py` does `from sources import fetch_price`, patch `app.service.fetch_price` (`monkeypatch.setattr("app.service.fetch_price", fake)`), **not** `app.sources.fetch_price` — patching the source module leaves the local reference untouched, so tests pass while calling the real external service. Prefer `monkeypatch` (automatically reverted after each test).
- **Mock boundaries only**: mock external HTTP/RPC, vendor SDKs, clocks, filesystem edges. Do not mock internal pure functions; assert **real return values** rather than only `mock.assert_called_once()` (call-count assertions alone do not prove the calculation is right).
- **Exception assertions**: `with pytest.raises(ValueError, match="limit"):` — assert type and key message. Never bare `pytest.raises(Exception)` (passes for any bug).
- **Floats & arrays**: `pytest.approx(expected, rel=1e-6, abs=1e-9)` or `np.testing.assert_allclose` for floats; Decimal for money; `pd.testing.assert_frame_equal` / `assert_series_equal` for pandas.
- **Parametrize**: use `@pytest.mark.parametrize` for input variations, still one behavior per case. Do not write meaningless parameter matrices to pad coverage.
- **Isolation**: default fixtures to `function` scope; fresh copies of mutable lists/dicts/DataFrames per test (`tmp_path` for files). DB tests use temporary DBs (`tmp_path` sqlite), **never the dev database**.

## 3. Pure structural refactor: characterization test loop (exempt from red-first)

Only when **business behavior is unchanged** (exempted in `SKILL.md`):
1. Write characterization tests asserting **current real outputs** and run them green across happy paths, boundaries (`[]`, `0`, negative, optional `None`, limits) and exception branches.
   - Assert observable outputs: return values, dataclass fields, `.model_dump()`, HTTP JSON, DB rows, `pd.testing.assert_frame_equal`.
   - **Golden Master** for large outputs: normalize deterministically (`json.dumps(obj, sort_keys=True, ensure_ascii=False)`, strip timestamps/random IDs, sort lists by a stable key) and compare against a checked-in fixture. **Do not install unrequested snapshot plugins like `syrupy`.**
   - Assert **behavioral outputs, not private method names or call order** — implementation-coupled tests freeze refactoring.
2. To verify test strength, run 3–5 guard mutants via `mutator`'s `manual_mutate.py --test-cmd` (isolated `/tmp` copy) — never mutate source in the real working tree and revert by hand.
3. Once baseline is green, apply **one micro-refactoring per step** (rename / extract / inline / split variable / guard clause) and keep tests green after each. If tempted to change behavior (`>` → `>=`), stop, switch hats explicitly, and tell the user.

## 4. Clean Code translated to Python (follow in GREEN)

- **Names & organization**: follow project `snake_case` / `PascalCase` style; no vague names (`data`, `info`, `tmp1`, `obj`); encode units in names (`timeout_seconds`).
  - **Modules are namespaces**: no `StringUtils` classes holding only `@staticmethod` — use module-level functions.
  - **Plain attributes over accessors**: no `get_name()`/`set_name()` boilerplate — use `obj.name`; `@property` only for cheap derived values (**never put DB/RPC or heavy computation inside `@property`** — callers assume attribute access is cheap).
- **Types & interfaces (Python DIP)**:
  - Use **duck typing + `typing.Protocol`** for caller-needed contracts (`Protocol` owned by caller/domain); **no ABC for a single implementation**.
  - No `Any` or bare `dict` for fixed-shape results: return `dataclass` / `TypedDict` / Pydantic model matching project conventions.
  - Avoid `*args, **kwargs` pass-through wrappers that obscure signatures when explicit parameters suffice.
- **Parameters & returns**:
  - **No new boolean flag parameters** (`def render(data, as_html=False)` → `render_text` / `render_html` or strategy; for public API compatibility, add new function and keep old one delegating, noting it in summary).
  - Data clumps of >4 co-occurring params → `@dataclass` / `TypedDict`; if params already come from one object, pass the object (preserve whole object) — across layers prefer plain data over ORM entities with lazy loads.
  - Return `[]` / `()` / `{}` instead of `None` for empty collections; validate at boundaries rather than repeating `is None` checks on trusted internal paths.
- **Exceptions & CQS**:
  - EAFP (`try` then catch) is idiomatic, but **catch specific exceptions only** (`except KeyError:`, `except httpx.HTTPError:`). **Never bare `except:` or `except Exception: return None` swallowing errors.**
  - Command-Query Separation: mutators return `None`/new state; queries do not mutate observable state (idiomatic `dict.pop` or explicit `get_or_create` contracts need not be force-split).
- **Three Python-specific red lines**:
  1. **`or` default trap**: `qty = qty or 100` silently replaces valid `0`, `False`, `""` (0 shares → 100 shares). Write `if qty is None: qty = 100` or `qty if qty is not None else 100`.
  2. **Mutable default args**: never `def f(items=[])` or `cfg={}` — use `items: list[str] | None = None` and initialize inside.
  3. **Comprehensions & generator laziness**: single-level comprehensions (`[f(x) for x in xs if ok(x)]`) are great; **>1 nesting level or complex branching → plain `for` loop**. Replacing `[...]` with a generator `(...)` in refactoring makes evaluation lazy (changes when/whether side effects happen) — only do it when consumption is single-pass and side-effect-free.

For multi-step REFACTOR micro-steps, read `~/.workbuddy/skills/_shared/code-craft/python-notes.md` for Python stopping conditions on decorators/caches, ORM session boundaries, kwargs parameter names, and collection encapsulation.
