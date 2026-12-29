# Naming functions: action and context

Use this pattern:

`prefix? + action (A) + high context (HC) + low context? (LC)`

The prefix and the low context are optional.

- **Action:** the verb that states what the function does (`get`, `set`,
  `create`, `remove`, `handle`, `validate`, `parse`, `compute`).
- **Context:** the subject or data type. The high context is the most specific
  part.
- **Prefix:** use one only to disambiguate or add meaning (`should`, `is`,
  `has`, `can`, `try`, `must`).

| Name | Prefix | Action | High context | Low context |
|---|---|---|---|---|
| `getUser` | | get | User | |
| `getUserMessages` | | get | User | Messages |
| `handleClickOutside` | | handle | Click | Outside |
| `shouldDisplayMessage` | should | Display | Message | |

```ts
/* Bad */
const click = (event) => { ... } // action is not clear, high context is missing

/* Good */
// prefix: should, action: Display, high context: Message
const shouldDisplayMessage = (event) => { ... }

// action: get, high context: User, low context: Messages
const getUserMessages = () => { ... }
```

```python
def should_display_message(event): ...
def get_user_messages(): ...
```

```go
func shouldDisplayMessage(e Event) bool { ... }
func (s *Store) UserMessages(userID string) []Message { ... } // Go drops "get" for getters
```

Language notes:

- **Go** getters drop `get` (`Owner()`, not `GetOwner()`; setters stay
  `SetOwner`).
- **Rust** getters also drop `get` (`len()`, `name()`). `into_` and `as_`
  follow the standard conversion conventions.
- **Python** properties are nouns (`user.full_name`, not
  `user.get_full_name()`).
- **Constructors and factories** follow the language: `NewServer` in Go,
  `Server::new` in Rust, `create_server` or a class method in Python.
