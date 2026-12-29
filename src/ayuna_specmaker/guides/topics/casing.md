# Casing by language

| Language | Variables, functions | Types, classes | Constants | Files and modules | Private or internal |
|---|---|---|---|---|---|
| TypeScript, JavaScript | `camelCase` | `PascalCase` | `UPPER_SNAKE` (module-level, truly constant) or `camelCase` | `kebab-case.ts` (or the repo's rule) | `#field`, or no export |
| Python | `snake_case` | `PascalCase` | `UPPER_SNAKE` | `snake_case.py` | `_leading_underscore` |
| Go | `camelCase` (unexported), `PascalCase` (exported) | `PascalCase` / `camelCase` by export | `PascalCase` / `camelCase` (no `UPPER_SNAKE`) | `lowercase` packages, `snake_case.go` files | lowercase first letter |
| Java | `camelCase` | `PascalCase` | `UPPER_SNAKE` (`static final`) | `PascalCase.java`, `lower.dot.packages` | `private` modifier |
| Kotlin | `camelCase` | `PascalCase` | `UPPER_SNAKE` (`const val`) | `PascalCase.kt` | `private` / `internal` |
| C# | `camelCase` locals and params, `PascalCase` methods and properties | `PascalCase`, interfaces `IPascalCase` | `PascalCase` | `PascalCase.cs` | `_camelCase` fields |
| Rust | `snake_case` | `PascalCase` | `UPPER_SNAKE` | `snake_case.rs` | no `pub` |
| Swift | `camelCase` | `PascalCase` | `camelCase` | `PascalCase.swift` | `private` / `fileprivate` |
| C++ | follow the repo style guide (`snake_case` or `camelCase`) | `PascalCase` | `kPascalCase` or `UPPER_SNAKE` | `snake_case.cpp` / `.h` | trailing `_` members (`count_`) |
| Ruby | `snake_case` | `PascalCase` | `UPPER_SNAKE` | `snake_case.rb` | `private` section |
| PHP | `camelCase` | `PascalCase` | `UPPER_SNAKE` | `PascalCase.php` (PSR-4) | `private` |
| SQL | `snake_case` tables and columns | n/a | n/a | `NNNN_snake_case.sql` migrations | n/a |
| Env vars, CLI flags | `UPPER_SNAKE` env vars; `--kebab-case` flags | n/a | n/a | n/a | n/a |

**Acronyms.** Treat an acronym as a word in camel and Pascal case
(`userId`, `HttpClient`, `parseJson`). There are two exceptions:

- **Go** keeps acronyms in one case: `userID`, `HTTPClient`, `parseJSON`.
- **C#** writes two-letter acronyms in capitals (`IOStream`) and longer ones as
  words (`HttpClient`).

## Use standard casing

Follow the casing table for the language. Use another casing only where an
external schema requires it, and only at that boundary.

```ts
/* Bad in TypeScript */
const page_count = 5

/* Good */
const pageCount = 5
const shouldUpdate = true

/* Good where an external schema requires snake_case */
const page_count = 5
const should_update = true
```

```python
# Bad in Python
pageCount = 5

# Good
page_count = 5
should_update = True
```

```go
// Bad in Go
const PAGE_COUNT = 5
var page_count = 5

// Good
const PageCount = 5 // exported
var pageCount = 5   // unexported
```

Map a schema's names at the boundary instead of letting them leak inward:

```ts
const user = { firstName: row.first_name } // map once, at the edge
```

```go
type User struct {
    FirstName string `json:"first_name"` // struct tag keeps the wire name
}
```

```python
class User(BaseModel):
    first_name: str = Field(alias="firstName")  # wire name is camelCase
```
