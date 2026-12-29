# Naming Conventions

This is the standard naming convention for every specmaker change, in any
programming language. It applies to the names the propose phase fixes in the
record, contracts and file boundary, and to all code written in sprints.
Reviewers check against it.

**Precedence, highest first:**

1. The repository's own rules: `project.md` → Conventions, plus linters and
   formatters already configured.
2. The language's idioms (`guide casing`).
3. This guide.

When they conflict, follow the higher one, and say so in the record if it is not
obvious. External contracts win over everything for the names they control: a
JSON API, a database schema or a protocol keeps its own spelling at the
boundary.

Examples use TypeScript first, then the equivalent in other popular languages
where they differ.

## Use English for naming

All variables, functions, classes and other identifiers use English words, for
consistency and readability across the codebase. Domain terms in another
language are allowed only when they are proper nouns or regulated names (such
as a tax form ID). Explain them under Data on the area's page.

```ts
/* Bad */
const primerNombre = 'Gustavo'
const amigos = ['Kate', 'John']

/* Good */
const firstName = 'Gustavo'
const friends = ['Kate', 'John']
```

```python
# Good
first_name = "Gustavo"
friends = ["Kate", "John"]
```

## Use short, intuitive, descriptive names

A name must be:

- **Short:** easy to type and remember.
- **Intuitive:** reads naturally.
- **Descriptive:** states the purpose or value.

```ts
/* Bad */
const a = 5 // "a" could mean anything
const isPaginatable = a > 10 // "Paginatable" sounds extremely unnatural
const shouldPaginatize = a > 10 // made-up verbs are bad

/* Good */
const postCount = 5
const hasPagination = postCount > 10
const shouldPaginate = postCount > 10 // alternatively
```

```python
post_count = 5
has_pagination = post_count > 10
```

```go
postCount := 5
hasPagination := postCount > 10
```

Booleans read as yes-or-no questions: `is`, `has`, `should`, `can`, `was`
(`is_active`, `hasPagination`, `canEdit`). In Go, short names are fine in a
small scope (`i`, `r` for a reader, `ctx`). Longer-lived names stay
descriptive.

## Avoid abbreviations

Do not shorten words when the full name stays clear and practical.

```ts
/* Bad */
const onItmClk = () => {}

/* Good */
const onItemClick = () => {}
```

```python
# Bad
def calc_usr_tot(usr): ...

# Good
def calculate_user_total(user): ...
```

Widely known abbreviations are fine: `id`, `url`, `http`, `json`, `db`,
`config`, `max`, `min`, plus the language's own idioms such as Go's `ctx`,
`err` and `req`. Spell everything else out.

## Avoid context duplication

A name should not repeat the context it is defined in. Remove the context from
a name whenever doing so doesn't make it less readable.

```ts
class MenuItem {
  /* Bad: method name duplicates the context (which is "MenuItem") */
  handleMenuItemClick = (event) => { ... }

  /* Good: reads nicely as `MenuItem.handleClick()` */
  handleClick = (event) => { ... }
}
```

```python
class MenuItem:
    def handle_click(self, event): ...   # not handle_menu_item_click
```

```go
package user

func Get(id string) (*User, error)   // called as user.Get(...), not user.GetUser(...)
type Store struct{}                   // user.Store, not user.UserStore
```

Packages and modules count as context too:

- Go package names prefix every use (`http.Server`, not `http.HTTPServer`).
- Python modules are often imported whole (`session.create`, not
  `session.create_session`).

## Reflect the expected result

A name should state the result its value represents, so code using it reads
without negation.

```ts
/* Bad */
const isEnabled = itemCount > 3
return <Button disabled={!isEnabled} />

/* Good */
const isDisabled = itemCount <= 3
return <Button disabled={isDisabled} />
```

```python
# Good
is_expired = now - session.last_seen >= IDLE_TIMEOUT
if is_expired:
    raise SessionExpired("session_expired")
```

## Match singular and plural names

Use plural names for collections and singular names for single entities.

```ts
/* Bad */
const friends = 'Bob'
const friend = ['Bob', 'Tony', 'Tanya']
const userList = getUser() // "userList" implies multiple users, but the function returns a single user

/* Good */
const friend = 'Bob'
const friends = ['Bob', 'Tony', 'Tanya']
const user = getUser()
const users = getUsers()
```

```python
friend = "Bob"
friends = ["Bob", "Tony", "Tanya"]
user = get_user()
users = get_users()
```

For maps and dictionaries, name both sides: `usersById` or `users_by_id`, and
`priceBySku`.

## How specmaker applies this

| Phase | What to do |
|---|---|
| propose | Fix every new public name in the record: modules, types, functions, fields, config keys, error codes, files. List them under Data and Interfaces in section 8, and in the file boundary of section 7. Any repository rule that departs from this guide goes in `project.md` → Conventions |
| accredit | The readiness reviewer flags names left to the implementer. The critic flags names that break this guide without a reason |
| sprint | Use the names the record fixed, exactly. New private names follow this guide. Renaming a public name the record fixed is a deviation |
| sprint (verify) | A name that differs from the one the record fixed is a departure from the design (Blocker). The verifier reports other naming breaks in changed code as Nit findings, or Major when a public API or contract is affected |

Spec requirement IDs, scenario IDs, change IDs and capability paths follow
`guide rules`, not this file.
