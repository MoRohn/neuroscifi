"""One request through the product gateway: does the owner's server (vLLM) take a json_schema response_format whose
items are an anyOf of objects with a const name, and does it hold the answer to it? The prompt asks for a shape the
schema forbids; an answer in the schema's shape means the server enforces the schema."""
import json
import sys

from neuroscifi.inference.gateway import Gateway
from neuroscifi.instance import store

db_path = sys.argv[1]
schema = {"type": "object", "additionalProperties": False, "required": ["goal"], "properties": {
    "goal": {"type": "array", "maxItems": 3, "items": {"anyOf": [
        {"type": "object", "additionalProperties": False, "required": ["p", "path"],
         "properties": {"p": {"const": "file_exists"}, "path": {"type": "string", "minLength": 1, "maxLength": 400}}},
        {"type": "object", "additionalProperties": False, "required": ["p", "equals"],
         "properties": {"p": {"const": "exit_status"}, "equals": {"type": "integer", "minimum": -255,
                                                                   "maximum": 255}}}]}}}}
messages = [{"role": "user", "content": 'Answer with exactly this JSON and nothing else: '
             '{"goal": [{"check": "file_is_there", "target": "a.txt"}, {"status": "zero"}]}'}]
db = store.open_existing(db_path)
try:
    g = Gateway.from_db(db, db_path, task_id=None)
    r = g.chat(messages, purpose="n24_probe", max_tokens=120, temperature=0,
               response_format={"type": "json_schema", "json_schema": {"name": "probe", "schema": schema,
                                                                       "strict": True}})
finally:
    db.close()
print(json.dumps({"text": r.text, "finish": r.finish_reason, "prompt_tokens": r.prompt_tokens,
                  "completion_tokens": r.completion_tokens, "model": r.model}, indent=1))
