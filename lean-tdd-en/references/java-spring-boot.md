# Java / Spring Boot test reference

> lean-tdd stack supplement. Load only when a Java/Spring project is detected.

## Detection markers

`pom.xml` / `build.gradle(.kts)` / `src/main/java` present → this reference applies.

## Test layering and naming (project AGENTS.md wins)

- One test file per module: `*ServiceTest` (unit, external services mocked), `*IntegrationTest` (integration)
- Unit tests run without the Spring context (plain JUnit 5 + Mockito); when context is needed, use **slices**, not full `@SpringBootTest`: `@WebMvcTest` / `@DataJpaTest` / `@JsonTest`

## Writing the RED test

```java
@Test
void rejectsDuplicateNamespace() {
    var repo = mock(ConfigNamespaceRepository.class);
    when(repo.existsByName("payments")).thenReturn(true);
    var service = new NamespaceService(repo);

    assertThatThrownBy(() -> service.create("payments"))
        .isInstanceOf(DuplicateNamespaceException.class);
}
```

- AssertJ for assertions, not chained JUnit assertEquals
- Constructor injection — `new` directly; never introduce field injection for testability

## Common traps (prime suspects when watching red/green)

| Symptom | Likely root cause |
|---------|-------------------|
| Test green on first write | Testing existing behavior; or the slice brought in the real bean you meant to test (expected for characterization tests in a pure refactor — see SKILL.md exemption) |
| Context takes 30s+ to boot | Full `@SpringBootTest`; switch to a slice |
| Flaky integration tests | No DB isolation: one Testcontainers container per class + per-method cleanup; never shared dirty state |
| Mock not applying | `@MockBean` (inside context) vs `Mockito.mock()` (plain unit) mixed up |
| JPA assertion failures | `equals/hashCode` not on the business key; lazy loading triggered outside a transaction |

## Database and migrations

- Repository layer: `@DataJpaTest` + Testcontainers PostgreSQL (not H2 — dialect differences lie)
- Flyway migrations need an integration test: migrate an empty DB → assert key tables/constraints exist
- Transaction boundaries: tests roll back by default; for "visible after commit" behavior use explicit `@Commit` and clean up

## Numbers and precision

- Money/quotas in `BigDecimal`; assert with `isEqualByComparingTo` (ignores scale)
- Inject a `Clock` for time-dependent tests; no scattered `LocalDateTime.now()`

## Clean Code coding rules (apply during GREEN minimal implementation and REFACTOR)

> Project AGENTS.md and surrounding package conventions win. These constrain **code you write/change now** — never rename untouched legacy code as a drive-by.

- **Naming**: reveal intent, pronounceable and searchable; no `temp`/`data`/`info`/`obj` formal names, no misleading suffixes (`xxxList` for non-Lists). Pick one verb per concept (`get`/`find`/`create` by distinct semantics) and use it consistently; class names as nouns, method names as verbs. Follow package-local `I` prefix / `Manager` conventions if already consistent.
- **Parameters**: no new `boolean flag` switches on internal methods (split into two clearly named methods); wrap parameter clumps (>4 params that always travel together) in an immutable `record` parameter object only when truly cohesive; prefer preserving whole objects over extracting 3–4 fields (without exposing sensitive fields or JPA associations).
- **CQS and side effects**: separate commands from queries — state mutators don't return business status values, queries don't mutate visible state (including hidden DB writes). Use guard clauses for edge/invalid inputs so the main flow doesn't nest 3+ levels deep.
- **Return values and null**: return empty collections (`List.of()`) rather than `null` for collection queries (framework mapper contracts excepted); don't `return this.internalList` raw; check callers before switching to immutable `Stream.toList()` when downstream mutates results. Prefer explicit `Optional` or single boundary validation over repeated internal null chains.
- **Exceptions**: never swallow exceptions silently or rewrap as information-free `new RuntimeException(e)`; include operation context and key identifiers (order ID, namespace) in messages. Checked vs unchecked follows project convention.
