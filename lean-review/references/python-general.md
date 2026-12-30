# Python General Review Checklist

> Stack supplement for `lean-review`. Load when `pyproject.toml` / `requirements.txt` / `setup.py` / `pytest.ini` is detected.
> If quant dependencies (vectorbt / pypfopt / akshare / baostock, etc.) are present, **also read** `python-quant.md`.
> Pre-graded severity: ⚠️ = usually Critical, ◆ = usually Major, · = Minor. Project `AGENTS.md` conventions take precedence (e.g., if `.get()` config defaults are project convention, do not flag mechanically).
> **Only review lines newly introduced or touched in this diff; never pad Minor counts with legacy code.** Grade by trigger conditions (e.g. reachable by untrusted input), not keyword presence alone.

## Security & data corruption (⚠️ candidates)

- ⚠️ **Untrusted input into dynamic exec / deserialization**: external input reaching `eval` / `exec` / `pickle.loads` / `marshal.loads`.
- ⚠️ **Command / SQL / template injection**: `subprocess` with `shell=True` and interpolated strings; SQL built with f-strings / `%` / `+` instead of parameter binding; unescaped input concatenated into Jinja2 templates.
- ⚠️ **Unsafe YAML loading**: `yaml.load(...)` without `Loader=yaml.SafeLoader` on untrusted data.
- ⚠️ **Mutable default arguments / class attributes**: `def f(items=[])` / `cfg={}` / mutable class attribute shared across instances accumulating state across requests (money/ledger/cache cases → ⚠️).

## Correctness, concurrency & resources (⚠️/◆)

- ⚠️ **Blocking sync IO inside `async def`**: `time.sleep()`, `requests.get()`, heavy sync file IO or sync DB drivers called directly inside async handlers/tasks — blocks the event loop. Use `asyncio.sleep` / `httpx.AsyncClient` / async drivers or threadpool offload (`run_in_threadpool`). Heavy CPU-bound work in async handlers has the same effect.
- ⚠️ **`or` default swallowing valid falsy values in money/quantity math**: `qty = qty or default`, `rate = rate or DEFAULT_RATE` silently turning valid `0` quantity, `0` rate, `False` flag, or `0.0` into defaults (should be `if x is None`). Non-financial code where `0` legitimately means unset may be graded `◆`.
- ◆ **Exception swallowing**: `except Exception: pass` / `except Exception: return None` / logging without surfacing failure so callers treat errors as success; bare `except:` catching `KeyboardInterrupt`/`SystemExit`.
- ◆ **Missing `await`**: calling an `async def` without awaiting it (returns a coroutine object; work never runs or warns at GC); tests not catching unawaited-coroutine RuntimeWarnings.
- ◆ **Unclosed resources**: files, DB sessions/connections, `httpx.Client` leaked on error paths instead of `with` / `contextlib.closing`.
- ◆ **Time & timezone mix-ups**: deprecated `datetime.utcnow()` (naive) mixed with `datetime.now(timezone.utc)` or local naive time; floats for money accumulation (Decimal or integer minor units unless float is explicitly the domain model).

## Types, contracts & Clean Code structure (◆/·)

- ◆ **Pydantic / dataclass contract drift**: diff changes model field names, `alias`, or default-value semantics without updating JSON schema / API / DB consumers.
- ◆ **Breaking public parameter names or return shape**: function called with keywords (`f(user_id=...)`) has parameter renamed without updating all call sites; return keys or `None` convention changed without caller updates.
- ◆ **`None` for empty collections / leaking mutable internals**: query returns `None` instead of `[]` forcing null checks everywhere (except explicit framework contracts like ORM `.first()`); `return self._cache` hands internal mutable `dict`/`list` to callers to mutate (report when it creates real coupling or bugs).
- ◆ **Decorator / cache semantics broken**: methods with `@lru_cache`, transaction or auth decorators bypassed by internal direct calls to unwrapped functions; pure refactor moves public entry so decorator no longer wraps it.
- ◆ **Hidden side effects in queries / CQS**: `get_xxx` / `is_xxx` mutating caches, writing DB, or advancing state unexpectedly.
- · **Parameter bloat & flag arguments**: diff adds 5th+ parameter or a new `boolean` behavior flag (only newly introduced in this diff, not legacy signatures).
- · **Type-system escape & boilerplate**: unexplained `# type: ignore`, `cast(Any, ...)`, `*args, **kwargs` pass-throughs obscuring signature; one-line `get_x`/`set_x` wrappers or `@staticmethod`-only utility classes; docstrings merely repeating parameter types.

## Tests & refactoring discipline (◆/·)

- ⚠️ **Tests hitting real dev DB or live paid APIs**: tests connect to project dev database (violating AGENTS.md DB isolation, writing to real business sqlite/DB) or call paid/rate-limited external APIs without mocks/fixtures.
- ◆ **Mock patched at definition site instead of lookup site**: `from pkg.source import fn` in code under test, but test patches `pkg.source.fn` — mock never intercepts, test passes fake-green while calling real external service (check import style first: `import pkg.source` + `pkg.source.fn()` requires patching `pkg.source.fn`).
- ◆ **Behavior change smuggled into a "pure refactor" diff (Two Hats violation)**: `>` → `>=`, short-circuit order changes, `x is None` → `if not x` (flips branches for `0`/`""`), list → generator breaking multiple iteration, rounding/precision changes. Require separate commits or behavior-equivalence proof.
- ◆ **New behavior without red-first evidence**: new feature tests only shown passing (no red-green loop), or pure refactor lacks pre-refactor characterization tests / mutation evidence.
- ◆ **Mock-call-count assertions substituting for behavior**: tests only assert `mock.assert_called_once_with(...)` without asserting return values, state changes, or exceptions.
- · **Bare `pytest.raises(Exception)` / float `==` assertions without tolerance / leftover `breakpoint()` or debug `print` (non-CLI)**; unfixed random seed causing flaky tests.
