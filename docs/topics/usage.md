# Usage

The extension provides an {py:mod}`execution module <saltext.neo4j.modules.neo4j_mod>` to run
queries and manage the schema of a [Neo4j](https://neo4j.com/) database, as well as
{py:mod}`states <saltext.neo4j.states.neo4j_mod>` that keep constraints and indexes in the desired state.

It requires the [`neo4j` Python driver](https://neo4j.com/docs/python-manual/current/) (version 5.5 or later),
which is installed together with the extension.

## Configuration

Connection settings are read from the minion configuration (or the master configuration when
running via a runner or `salt-ssh`) or from pillar:

```yaml
neo4j:
  uri: bolt://localhost:7687
  user: neo4j
  password: sup3rs3cr3t
  database: neo4j
```

| Setting    | Default                  | Description                                                      |
| ---------- | ------------------------ | ---------------------------------------------------------------- |
| `uri`      | `bolt://localhost:7687`  | Where to connect. Use `neo4j+s://` or `bolt+s://` for TLS.        |
| `user`     | `neo4j`                  | The username.                                                    |
| `password` | none                     | The password. Without one, the connection is made unauthenticated. |
| `database` | the server default       | The database to run commands against.                            |

:::{hint}
Keep the password out of plain-text configuration by using a pillar or an SDB reference,
for example `password: sdb://vault/neo4j/password` when using [saltext-vault](https://github.com/salt-extensions/saltext-vault).
:::

### Profiles

To talk to more than one database, define additional top-level keys with the same settings
and select one with the `profile` argument:

```yaml
neo4j_prod:
  uri: neo4j+s://graph.example.com:7687
  user: salt
  password: sdb://vault/neo4j/salt
```

```bash
salt '*' neo4j.ping profile=neo4j_prod
```

### Per-call overrides

Every function and state also accepts `uri`, `user`, `password` and `database`.
Explicit arguments take precedence over the configuration.

## Checking the connection

```bash
salt '*' neo4j.ping
```

returns `True` if the server is reachable and accepts the credentials, otherwise `False`.

## Running queries

`neo4j.query` runs Cypher and returns the records as a list of dictionaries:

```bash
salt '*' neo4j.query 'MATCH (p:Person) RETURN p.name AS name LIMIT 5'
```

Pass values as `params` instead of formatting them into the query. This is both safer and
lets the server reuse query plans:

```bash
salt '*' neo4j.query 'MATCH (p:Person {name: $name}) RETURN p.name AS name' params='{"name": "Alice"}'
```

Use `read_only=True` to route a query to a read replica in a cluster.

Values the server returns that Salt cannot serialize, such as dates, are converted to strings
(`2026-01-02`). Failed queries raise an error that includes the server's error code and message:

```text
Neo4j query failed: Neo.ClientError.Statement.SyntaxError: Invalid input ''
```

## Managing constraints and indexes

The execution module offers `constraint_*` and `index_*` functions:

| Function                                     | Description                                            |
| -------------------------------------------- | ------------------------------------------------------ |
| `constraint_list`, `index_list`              | List all constraints/indexes                           |
| `constraint_get`, `index_get`                | Return one by name, or `None`                          |
| `constraint_exists`, `index_exists`          | Check whether one exists                               |
| `constraint_create`, `index_create`          | Create one unless the name is already taken            |
| `constraint_drop`, `index_drop`              | Drop one if it exists                                  |

```bash
salt '*' neo4j.constraint_create person_email_unique Person email
salt '*' neo4j.index_create person_name Person name
salt '*' neo4j.index_create person_bio Person bio type=text
salt '*' neo4j.constraint_list
```

Constraints support the types `unique` (default), `key` and `not_null`; indexes support `range`
(default), `text` and `point`. Both work on nodes (default) and, with `entity=relationship`,
on relationships. Names, labels and properties are escaped, so unusual characters are safe.

:::{important}
Neo4j Community Edition only supports `unique` constraints. `key` and `not_null` constraints
require Enterprise Edition.
:::

## States

The states make the schema declarative and idempotent:

```yaml
Person emails are unique:
  neo4j.constraint_present:
    - name: person_email_unique
      label: Person
      properties: email

Persons are searchable by name:
  neo4j.index_present:
    - name: person_name
      label: Person
      properties: name

Old index is gone:
  neo4j.index_absent:
    - name: legacy_person_index
```

`constraint_present` and `index_present` never change an existing object: if one with the same
name but a different definition exists, the state fails and tells you what differs. Drop it
first with `constraint_absent` or `index_absent` if the change is intended.

All states support `test=True`.

## Limitations

- User, role and database management are not available yet. Neo4j supports these only in
  Enterprise Edition.
- Only the schema (constraints and indexes) is managed declaratively. Use `neo4j.query` for data.
