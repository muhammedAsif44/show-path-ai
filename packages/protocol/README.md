# packages/protocol

One definition of every Showpath data-channel message, used by Python and TypeScript.

```
schema/            SOURCE OF TRUTH (edit only here)
  common.json        shared pieces: version, id, timestamp, Box, targets, elements
  messages/*.json    one file per message (type = file name)
  message.json       "any message", chosen by "type"
  page_card.json     PageCard data format
  workflow.json      Workflow data format
examples/
  valid/             must be accepted by Python and TS
  invalid/           must be rejected (file name says what is wrong)
scripts/gen.mjs    regenerates the code below
generated/         bundle of all schemas (generated, used by the generators)
ts/generated/      Zod schemas + TS types (generated)
ts/index.ts        TS entry: parseMessage, safeParseMessage, envelope
python/            Python package "showpath-protocol"
  src/showpath_protocol/models.py   Pydantic models (generated)
  src/showpath_protocol/__init__.py parse_message, dump_message
```

## Use it

TypeScript (apps/meet, apps/admin, later apps/helper):

```ts
import { envelope, safeParseMessage, type Message } from '@showpath/protocol';

const result = safeParseMessage(JSON.parse(text));
if (result.success && result.data.type === 'arrow.show') {
  console.log(result.data.target);
}
const status: Message = { ...envelope(), type: 'status', state: 'thinking' };
```

Python (services/api, services/agent):

```python
from showpath_protocol import parse_message, dump_message, ArrowShowMessage

message = parse_message(raw_json)          # raises pydantic.ValidationError if bad
if isinstance(message, ArrowShowMessage):
    print(message.target)
```

Note: in Python each number of a `box` is a `Fraction` object; read the number with `.root`.

## Change a message

1. Edit the JSON file in `schema/` (or add a new one and list it in `schema/message.json`).
2. Add or update examples in `examples/valid` and `examples/invalid`.
3. Run `pnpm protocol:gen` from the repo root.
4. Run `pnpm run check`.
5. Update `docs/PROTOCOL.md`. If the change breaks old clients, bump `v`.

Never edit generated files by hand: CI regenerates them and fails if anything differs.

## Tools

- [datamodel-code-generator](https://github.com/koxudaxi/datamodel-code-generator): JSON Schema to Pydantic v2.
- [json-schema-to-zod](https://github.com/StefanTerdell/json-schema-to-zod): JSON Schema to Zod (v4).
